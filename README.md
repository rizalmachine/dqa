# dqa — dataset quality audit

[![tests](https://github.com/rizalmachine/dqa/actions/workflows/tests.yml/badge.svg)](https://github.com/rizalmachine/dqa/actions/workflows/tests.yml)

A small command-line tool that audits a CSV dataset and writes a readable HTML report where every finding points back to the exact row that caused it.

No runtime dependencies. Python 3.11+. It reports problems, it never silently repairs them.

```console
$ dqa examples/sample_events.csv -c examples/dqa.toml
dqa: examples\sample_events.csv
  33 rows, 9 columns
  verdict: blocked
  - schema         0 error   1 warn   1 info
  - duplicates     2 error   0 warn   0 info
  - missing        2 error   2 warn   0 info
  - whitespace     0 error   1 warn   1 info
  - units          0 error   1 warn   0 info
  - numeric        0 error   1 warn   0 info
  - outliers       0 error   8 warn   0 info
  - coordinates    3 error   2 warn   0 info
  - dates          0 error   2 warn   0 info
  total: 7 error, 18 warning, 2 info
  report: examples\sample_events.dqa.html
```

## Why this exists

Most data cleaning happens as a chain of quiet edits: drop the rows that fail, fill the blanks, cast the column. The dataset turns green and nobody can say what was removed or why.

That is how these survive into production:

- a depth column holding `12 km`, `4.2 mi` and `8000 m` side by side, so every average is wrong;
- a latitude of `106.42`, which is a swapped longitude that passes a naive range test until something maps it;
- `(0, 0)` standing in for "coordinates unknown";
- one event listed twice because a re-export appended instead of replaced;
- `03/04/2026`, which is March or April depending on who reads it.

`dqa` makes each of those a visible, line-numbered finding with a severity. The decision about what to do stays with a human, which is where it belongs.

## What it checks

| Check | Finds | Typical cause |
|---|---|---|
| `schema` | empty or duplicate headers, missing required columns, ragged rows, constant columns | bad export, hand-edited file |
| `duplicates` | exact row duplicates and duplicates on a declared key | append instead of replace |
| `missing` | empty cells and null tokens (`NA`, `null`, `-`, `?`) with per-column rate | incomplete source, dropped join |
| `whitespace` | padding, double spaces, non-breaking spaces, values differing only by letter case | copy-paste, mixed systems |
| `units` | mixed unit families, mixed units within a family, header/cell unit mismatch | merged sources, imperial vs metric |
| `numeric` | cells that break an otherwise numeric column | placeholder text, stray notes |
| `outliers` | IQR fences, cross-checked with median absolute deviation | real extremes or entry errors |
| `coordinates` | range violations, swapped axes, numeric sentinels such as `-999`, null island | wrong column order, default fill |
| `dates` | unparseable dates, day-first vs month-first ambiguity | locale mixing |

Severity is `error` (blocks use), `warning` (usable but suspect), or `info` (worth knowing). The verdict rolls up to `clean`, `usable with warnings`, or `blocked`.

## Install and run

```console
$ python -m venv .venv
$ .venv\Scripts\activate          # Windows
$ pip install -e ".[dev]"

$ dqa data.csv --key id --lat latitude --lon longitude
$ dqa data.csv -c dqa.toml -o report.html --json summary.json
```

Exit codes: `0` clean, `1` findings at or above the threshold, `2` usage error. That makes it usable as a gate in a pipeline:

```yaml
- run: dqa data/events.csv -c dqa.toml --fail-on error
```

## Configuration

Everything is optional. Without a config file, coordinate columns are detected from their headers (`lat`, `latitude`, `lon`, `lng`, `longitude`).

```toml
[columns]
key = ["event_id"]              # uniqueness is enforced on these
latitude = "latitude"
longitude = "longitude"
required = ["event_id", "event_time"]
units = ["depth_km"]            # always parsed as a measurement
dates = ["event_time"]
numeric_outliers = []           # empty: every numeric column is tested

[thresholds]
missing_rate_error = 0.2        # above this share of empty cells -> error
outlier_iqr_k = 1.5             # Tukey fence multiplier

[output]
sample_rows = 25                # findings shown per check
fail_on = "error"               # error | warning | info | never
```

## The report

`examples/sample_events.dqa.html` is the output for the shipped sample. It is one self-contained file: inline CSS, no JavaScript, no network requests, so it survives being emailed, printed, or opened in five years. Each row shows severity, column, line number (1-based, header included, so it matches a spreadsheet), the offending value, and the evidence needed to reproduce the finding.

Aggregate findings collapse on purpose. A column with 4,000 empty cells produces one finding with the count, the rate, and the first five line numbers, not 4,000 findings nobody reads.

## Design decisions

1. **Report, do not repair.** A tool that fixes data silently removes the evidence of the problem. Fixes belong in a reviewed script, not in a linter.
2. **Line numbers, always.** Row indices are kept as `row_index + 2`, so the number in the report is the number in the spreadsheet.
3. **Zero runtime dependencies.** `csv`, `statistics`, `tomllib` and `dataclasses` cover the whole job. A reviewer can run it in ten seconds, and it will still run in a decade.
4. **Warnings that a human can argue with.** Outliers are warnings, not errors: a magnitude 9.4 event is not a data-entry bug. Range violations and duplicates are errors, because those are never legitimate.
5. **No hidden state.** Each check is a pure function `(Table, Context) -> CheckResult`, which is why the whole suite tests in under a second.

## Layout

```
src/dqa/
  model.py     Severity, Issue, CheckResult, RunReport
  loader.py    CSV loading; ragged rows become findings, not fixes
  units.py     measurement parsing and unit families
  geo.py       coordinate validation, swapped axes, sentinels
  stats.py     tolerant number parsing, IQR and MAD outliers
  config.py    dataclass context plus a TOML reader
  checks.py    the nine checks and the registry
  report.py    self-contained HTML rendering
  cli.py       argument parsing, exit codes, JSON summary
tests/         62 tests, no network, no fixtures on disk
examples/      synthetic event catalogue with planted defects
```

The sample data is synthetic. It is a catalogue-shaped file with defects planted on purpose: a duplicated event, mixed depth units, a swapped coordinate pair, a null island, an impossible date, and one magnitude value far outside the rest.

## Python API

```python
from dqa import audit

run = audit("events.csv", config="dqa.toml")
print(run.verdict)                      # 'blocked'
for result in run.failed_checks:
    print(result.name, len(result.issues))
```

## Limitations

- CSV only. Excel and Parquet are a conversion away, but not in scope yet.
- Outlier detection assumes roughly bell-shaped numeric data; skew distributions will over-flag, which is why the result is a warning.
- Unit parsing covers length, mass and temperature. Currencies and rates are deliberately excluded: they need exchange-rate context, not a factor table.
- No schema versioning or comparison between two files yet.

## Roadmap

- `dqa diff before.csv after.csv` to prove a cleaning step changed only what it claimed.
- Parquet and Excel readers behind an optional extra.
- Rule packs per domain (earth observation, finance, CRM exports).
- GitHub Action that comments the summary on a pull request.

## License

MIT.
