"""Self-contained HTML report.

No JavaScript, no external assets: the file can be emailed or committed and still
opens the same way in five years. Every finding keeps its line number so a
reviewer can jump straight to the row in the source file.
"""

from __future__ import annotations

from datetime import datetime, timezone
from html import escape

from .model import CheckResult, RunReport, Severity

_CSS = """
:root {
  --ink: #17202a;
  --muted: #5d6d7e;
  --line: #e3e8ee;
  --bg: #ffffff;
  --panel: #f7f9fb;
  --error: #b42318;
  --error-bg: #fef3f2;
  --warning: #b54708;
  --warning-bg: #fffaeb;
  --info: #175cd3;
  --info-bg: #eff8ff;
  --ok: #067647;
}
* { box-sizing: border-box; }
body {
  margin: 0; padding: 40px 24px 80px;
  font: 15px/1.6 -apple-system, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
  color: var(--ink); background: var(--bg);
}
main { max-width: 1000px; margin: 0 auto; }
h1 { font-size: 26px; margin: 0 0 4px; letter-spacing: -0.01em; }
h2 { font-size: 17px; margin: 40px 0 12px; }
.sub { color: var(--muted); margin: 0 0 24px; font-size: 14px; }
.sub code { background: var(--panel); padding: 2px 6px; border-radius: 4px; }
.cards { display: flex; flex-wrap: wrap; gap: 12px; margin: 24px 0 8px; }
.card {
  flex: 1 1 150px; padding: 14px 16px; border: 1px solid var(--line);
  border-radius: 10px; background: var(--panel);
}
.card .label { font-size: 12px; text-transform: uppercase; letter-spacing: 0.06em; color: var(--muted); }
.card .value { font-size: 24px; font-weight: 650; margin-top: 2px; }
.card.error .value { color: var(--error); }
.card.warning .value { color: var(--warning); }
.card.info .value { color: var(--info); }
.card.ok .value { color: var(--ok); }
table { width: 100%; border-collapse: collapse; font-size: 14px; }
th, td { text-align: left; padding: 9px 10px; border-bottom: 1px solid var(--line); vertical-align: top; }
th { font-size: 12px; text-transform: uppercase; letter-spacing: 0.05em; color: var(--muted); font-weight: 600; }
td.num { text-align: right; font-variant-numeric: tabular-nums; }
tr.total td { font-weight: 650; border-top: 2px solid var(--line); }
.badge {
  display: inline-block; padding: 1px 8px; border-radius: 99px;
  font-size: 11px; font-weight: 650; text-transform: uppercase; letter-spacing: 0.04em;
}
.badge.error { color: var(--error); background: var(--error-bg); }
.badge.warning { color: var(--warning); background: var(--warning-bg); }
.badge.info { color: var(--info); background: var(--info-bg); }
.badge.ok { color: var(--ok); background: #ecfdf3; }
.bar { height: 8px; border-radius: 4px; background: var(--line); overflow: hidden; min-width: 40px; }
.bar span { display: block; height: 100%; background: var(--warning); }
.check { border: 1px solid var(--line); border-radius: 10px; margin: 0 0 14px; overflow: hidden; }
.check > header {
  display: flex; justify-content: space-between; gap: 12px; align-items: center;
  padding: 12px 16px; background: var(--panel); border-bottom: 1px solid var(--line);
}
.check > header strong { font-size: 15px; }
.check > header .meta { font-size: 12px; color: var(--muted); }
.check table { font-size: 13px; }
.check td.msg { width: 45%; }
.evidence { color: var(--muted); font-size: 12px; }
.note { padding: 12px 16px; color: var(--muted); font-size: 13px; }
.more { padding: 10px 16px; color: var(--muted); font-size: 12px; background: var(--panel); }
footer { margin-top: 48px; color: var(--muted); font-size: 12px; border-top: 1px solid var(--line); padding-top: 16px; }
code { font-family: ui-monospace, "Cascadia Code", Consolas, monospace; font-size: 12.5px; }
@media print { body { padding: 0; } .check { break-inside: avoid; } }
"""

_SEVERITY_CLASS = {
    Severity.ERROR: "error",
    Severity.WARNING: "warning",
    Severity.INFO: "info",
}


def render_html(report: RunReport, sample_rows: int = 25) -> str:
    generated = datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    counts = report.counts
    largest = max((len(result.issues) for result in report.results), default=0) or 1

    rows: list[str] = []
    for result in report.results:
        per_check = result.counts
        width = round(100 * len(result.issues) / largest)
        status = "ok" if result.passed and not result.issues else (result.worst or Severity.INFO).value
        rows.append(
            "<tr>"
            f"<td><strong>{escape(result.title)}</strong><br><span class='evidence'>{escape(result.name)}</span></td>"
            f"<td class='num'>{per_check[Severity.ERROR]}</td>"
            f"<td class='num'>{per_check[Severity.WARNING]}</td>"
            f"<td class='num'>{per_check[Severity.INFO]}</td>"
            f"<td><div class='bar'><span style='width:{width}%'></span></div></td>"
            f"<td><span class='badge {escape(status)}'>{escape(status)}</span></td>"
            "</tr>"
        )

    sections = "\n".join(_render_check(result, sample_rows) for result in report.results)

    return f"""<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Data quality report: {escape(report.source)}</title>
<style>{_CSS}</style>
</head>
<body>
<main>
  <h1>Data quality report</h1>
  <p class="sub"><code>{escape(report.source)}</code> &middot; {report.rows} rows &middot; {len(report.columns)} columns &middot; generated {generated}</p>

  <div class="cards">
    <div class="card {'ok' if report.verdict == 'clean' else ''}">
      <div class="label">Verdict</div>
      <div class="value" style="font-size:19px">{escape(report.verdict)}</div>
    </div>
    <div class="card error"><div class="label">Errors</div><div class="value">{counts[Severity.ERROR]}</div></div>
    <div class="card warning"><div class="label">Warnings</div><div class="value">{counts[Severity.WARNING]}</div></div>
    <div class="card info"><div class="label">Info</div><div class="value">{counts[Severity.INFO]}</div></div>
  </div>

  <h2>Checks</h2>
  <table>
    <thead><tr><th>Check</th><th class="num">Err</th><th class="num">Warn</th><th class="num">Info</th><th>Volume</th><th>Status</th></tr></thead>
    <tbody>
{chr(10).join(rows)}
    </tbody>
  </table>

  <h2>Findings</h2>
{sections}

  <footer>
    Line numbers are 1-based and include the header row, so they match a spreadsheet.
    No value in the source file was modified: this report observes, it does not repair.
  </footer>
</main>
</body>
</html>
"""


def _render_check(result: CheckResult, sample_rows: int) -> str:
    per_check = result.counts
    header = (
        "<header>"
        f"<strong>{escape(result.title)}</strong>"
        f"<span class='meta'>{per_check[Severity.ERROR]} error / "
        f"{per_check[Severity.WARNING]} warning / {per_check[Severity.INFO]} info</span>"
        "</header>"
    )

    if not result.issues:
        return f"<section class='check'>{header}<div class='note'>No findings. {escape(result.note)}</div></section>"

    ordered = sorted(result.issues, key=lambda issue: (issue.severity.rank, issue.row or 0))
    shown = ordered[:sample_rows]

    body: list[str] = [
        "<table><thead><tr>"
        "<th>Severity</th><th>Column</th><th>Line</th><th>Value</th><th class='msg'>Finding</th>"
        "</tr></thead><tbody>"
    ]
    for issue in shown:
        evidence = ""
        if issue.evidence:
            evidence = " <span class='evidence'>(" + ", ".join(
                f"{escape(key)}: {escape(value)}" for key, value in issue.evidence.items()
            ) + ")</span>"
        body.append(
            "<tr>"
            f"<td><span class='badge {_SEVERITY_CLASS[issue.severity]}'>{issue.severity.value}</span></td>"
            f"<td>{escape(issue.column or '')}</td>"
            f"<td class='num'>{'' if issue.row is None else issue.row + 2}</td>"
            f"<td><code>{escape(issue.value or '')}</code></td>"
            f"<td class='msg'>{escape(issue.message)}{evidence}</td>"
            "</tr>"
        )
    body.append("</tbody></table>")

    if len(ordered) > len(shown):
        body.append(f"<div class='more'>{len(ordered) - len(shown)} more findings not shown</div>")
    if result.note:
        body.append(f"<div class='note'>{escape(result.note)}</div>")

    return f"<section class='check'>{header}{''.join(body)}</section>"
