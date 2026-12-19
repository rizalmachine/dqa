"""dqa: dataset quality audit with row-level evidence.

    from dqa import audit
    run = audit("data.csv")
    print(run.verdict)

Zero runtime dependencies. Checks report, never repair.
"""

from __future__ import annotations

from pathlib import Path

from . import checks
from .config import Context, load_config
from .loader import load_csv
from .model import CheckResult, Issue, RunReport, Severity

__all__ = [
    "audit",
    "CheckResult",
    "Context",
    "Issue",
    "RunReport",
    "Severity",
    "__version__",
]

__version__ = "0.1.0"


def audit(source: str | Path, config: str | Path | None = None, context: Context | None = None) -> RunReport:
    """Run every check against a CSV file and return the report."""
    table = load_csv(source)
    ctx = context or load_config(config)
    results = checks.run_all(table, ctx)
    return RunReport(
        source=str(source),
        rows=table.n_rows,
        columns=list(table.headers),
        results=results,
    )
