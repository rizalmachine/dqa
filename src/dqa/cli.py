"""Command line entry point.

Exit codes: 0 clean, 1 findings at or above the configured threshold, 2 usage error.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import checks, report
from .config import Context, load_config
from .loader import load_csv
from .model import RunReport, Severity

_THRESHOLD = {"error": Severity.ERROR, "warning": Severity.WARNING, "info": Severity.INFO}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="dqa",
        description="Audit a CSV dataset for quality problems and write an HTML report.",
    )
    parser.add_argument("source", help="path to the CSV file")
    parser.add_argument("-o", "--out", default=None, help="HTML report path (default: <source>-dqa.html)")
    parser.add_argument("-c", "--config", default=None, help="TOML config with columns and thresholds")
    parser.add_argument("--key", action="append", default=[], help="key column, repeatable")
    parser.add_argument("--lat", default=None, help="latitude column")
    parser.add_argument("--lon", default=None, help="longitude column")
    parser.add_argument("--required", action="append", default=[], help="required column, repeatable")
    parser.add_argument("--sample-rows", type=int, default=None, help="findings shown per check")
    parser.add_argument(
        "--fail-on",
        choices=("error", "warning", "info", "never"),
        default=None,
        help="severity that makes the command exit non-zero (default: error)",
    )
    parser.add_argument("--json", default=None, help="also write a machine-readable JSON summary")
    parser.add_argument("--quiet", action="store_true", help="only print the verdict line")
    return parser


def _apply_cli(context: Context, args: argparse.Namespace) -> Context:
    if args.key:
        context.key_columns = list(args.key)
    if args.lat:
        context.latitude = args.lat
    if args.lon:
        context.longitude = args.lon
    if args.required:
        context.required = list(args.required)
    if args.sample_rows:
        context.sample_rows = args.sample_rows
    if args.fail_on:
        context.fail_on = args.fail_on
    return context


def summarise(run: RunReport) -> str:
    counts = run.counts
    lines = [
        f"dqa: {run.source}",
        f"  {run.rows} rows, {len(run.columns)} columns",
        f"  verdict: {run.verdict}",
    ]
    for result in run.results:
        per_check = result.counts
        if not result.issues:
            continue
        lines.append(
            f"  - {result.name:<12} {per_check[Severity.ERROR]:>3} error "
            f"{per_check[Severity.WARNING]:>3} warn {per_check[Severity.INFO]:>3} info"
        )
    lines.append(
        f"  total: {counts[Severity.ERROR]} error, "
        f"{counts[Severity.WARNING]} warning, {counts[Severity.INFO]} info"
    )
    return "\n".join(lines)


def to_json(run: RunReport) -> dict:
    return {
        "source": run.source,
        "rows": run.rows,
        "columns": len(run.columns),
        "verdict": run.verdict,
        "totals": {severity.value: count for severity, count in run.counts.items()},
        "checks": [
            {
                "name": result.name,
                "title": result.title,
                "passed": result.passed,
                "counts": {severity.value: count for severity, count in result.counts.items()},
                "issues": [
                    {
                        "severity": issue.severity.value,
                        "column": issue.column,
                        "line": None if issue.row is None else issue.row + 2,
                        "value": issue.value,
                        "message": issue.message,
                        "evidence": issue.evidence,
                    }
                    for issue in result.issues
                ],
            }
            for result in run.results
        ],
    }


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    source = Path(args.source)
    if not source.is_file():
        parser.error(f"file not found: {source}")

    try:
        context = _apply_cli(load_config(args.config), args)
    except FileNotFoundError:
        parser.error(f"config not found: {args.config}")

    table = load_csv(source)
    results = checks.run_all(table, context)
    run = RunReport(
        source=str(source),
        rows=table.n_rows,
        columns=list(table.headers),
        results=results,
    )

    out = Path(args.out) if args.out else source.with_suffix(".dqa.html")
    out.write_text(report.render_html(run, sample_rows=context.sample_rows), encoding="utf-8")

    if args.json:
        Path(args.json).write_text(json.dumps(to_json(run), indent=2), encoding="utf-8")

    if not args.quiet:
        print(summarise(run))
    print(f"  report: {out}")

    if context.fail_on == "never":
        return 0
    threshold = _THRESHOLD.get(context.fail_on, Severity.ERROR)
    blocked = any(
        issue.severity.rank <= threshold.rank
        for result in run.results
        for issue in result.issues
    )
    return 1 if blocked else 0


if __name__ == "__main__":  # pragma: no cover
    sys.exit(main())
