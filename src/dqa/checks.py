"""The checks themselves.

Design rules followed by every check in this module:

1. Never mutate the input. Findings are reported, not repaired.
2. Attach the row index and the offending value to anything row-level.
3. Collapse findings that would otherwise flood the report (one issue per
   column, with counts and sample rows in ``evidence``).
"""

from __future__ import annotations

import re
from collections import Counter, defaultdict
from datetime import datetime

from . import geo, stats, units
from .config import Context
from .loader import Table
from .model import CheckResult, Issue, Severity

NULL_TOKENS = {"", "na", "n/a", "null", "none", "nan", "-", "?", "unknown", "not available"}
DATE_HINTS = re.compile(r"(date|time|timestamp|_at$|^at$)", re.IGNORECASE)

_DATE_FORMATS = (
    "%Y-%m-%d",
    "%Y/%m/%d",
    "%d/%m/%Y",
    "%m/%d/%Y",
    "%d-%m-%Y",
    "%d.%m.%Y",
    "%Y-%m-%dT%H:%M:%S",
)


def _blank_row(row: list[str]) -> bool:
    return all(cell.strip() == "" for cell in row)


def _plural(count: int, singular: str, plural: str | None = None) -> str:
    if count == 1:
        return singular
    return plural or singular + "s"


def _format_number(value: float) -> str:
    if abs(value) >= 1000:
        return f"{value:,.2f}".rstrip("0").rstrip(".")
    return f"{value:.6g}"


def check_schema(table: Table, ctx: Context) -> CheckResult:
    """Headers, required columns, ragged input, and constant columns."""
    result = CheckResult(name="schema", title="Schema and structure")

    for warning in table.load_warnings:
        result.issues.append(
            Issue(check="schema", severity=Severity.WARNING, message=f"ragged row: {warning}")
        )

    if not table.headers:
        result.issues.append(
            Issue(check="schema", severity=Severity.ERROR, message="no header row found")
        )
        return result

    if table.n_rows == 0:
        result.issues.append(
            Issue(check="schema", severity=Severity.ERROR, message="header only, no data rows")
        )

    for position, header in enumerate(table.headers):
        if header.strip() == "":
            result.issues.append(
                Issue(
                    check="schema",
                    severity=Severity.ERROR,
                    message=f"column {position + 1} has an empty header",
                )
            )
        if header != header.strip():
            result.issues.append(
                Issue(
                    check="schema",
                    severity=Severity.WARNING,
                    message="header has leading or trailing whitespace",
                    column=header,
                    value=header,
                )
            )

    duplicates = [name for name, count in Counter(table.headers).items() if count > 1]
    for name in duplicates:
        result.issues.append(
            Issue(
                check="schema",
                severity=Severity.ERROR,
                message="header appears more than once",
                column=name,
            )
        )

    for name in ctx.required:
        if name not in table.headers:
            result.issues.append(
                Issue(
                    check="schema",
                    severity=Severity.ERROR,
                    message="required column is missing from the file",
                    column=name,
                )
            )

    if table.n_rows > 1:
        for name in table.headers:
            distinct = {value.strip() for value in table.column(name)}
            if len(distinct) == 1 and "" not in distinct:
                only = distinct.pop()
                result.issues.append(
                    Issue(
                        check="schema",
                        severity=Severity.INFO,
                        message="column carries a single distinct value",
                        column=name,
                        value=only[:80],
                    )
                )

    return result


def check_duplicates(table: Table, ctx: Context) -> CheckResult:
    """Exact row duplicates, plus duplicates on the declared key."""
    result = CheckResult(name="duplicates", title="Duplicate records")

    seen: dict[tuple[str, ...], int] = {}
    exact_rows: set[int] = set()
    for index, row in enumerate(table.rows):
        if _blank_row(row):
            continue
        key = tuple(cell.strip() for cell in row)
        first = seen.get(key)
        if first is None:
            seen[key] = index
            continue
        exact_rows.add(index)
        result.issues.append(
            Issue(
                check="duplicates",
                severity=Severity.ERROR,
                message="exact duplicate of an earlier row",
                row=index,
                evidence={"first_seen_line": str(first + 2)},
            )
        )

    usable_keys = [name for name in ctx.key_columns if name in table.headers]
    if usable_keys != ctx.key_columns:
        missing = [name for name in ctx.key_columns if name not in table.headers]
        for name in missing:
            result.issues.append(
                Issue(
                    check="duplicates",
                    severity=Severity.WARNING,
                    message="key column declared but absent, key check skipped",
                    column=name,
                )
            )

    if usable_keys:
        first_seen: dict[tuple[str, ...], int] = {}
        for index in range(table.n_rows):
            if index in exact_rows:
                continue
            key = tuple(table.value_at(index, name).strip() for name in usable_keys)
            if all(part == "" for part in key):
                continue
            first = first_seen.get(key)
            if first is None:
                first_seen[key] = index
                continue
            result.issues.append(
                Issue(
                    check="duplicates",
                    severity=Severity.ERROR,
                    message=f"key {usable_keys} repeats an earlier row",
                    row=index,
                    column=",".join(usable_keys),
                    value=" | ".join(key),
                    evidence={"first_seen_line": str(first + 2)},
                )
            )
        if not any(issue.row is not None for issue in result.issues):
            result.note = f"key {usable_keys} is unique across {table.n_rows} rows"

    return result


def check_missing(table: Table, ctx: Context) -> CheckResult:
    """Null tokens and empty cells, per column, with rates."""
    result = CheckResult(name="missing", title="Missing values")

    for name in table.headers:
        values = table.column(name)
        if not values:
            continue
        missing_rows = [
            index
            for index, value in enumerate(values)
            if value.strip().lower() in NULL_TOKENS
        ]
        if not missing_rows:
            continue
        rate = len(missing_rows) / len(values)
        severity = Severity.WARNING
        if name in ctx.required or rate >= ctx.missing_rate_error:
            severity = Severity.ERROR
        result.issues.append(
            Issue(
                check="missing",
                severity=severity,
                message=f"{len(missing_rows)} of {len(values)} cells empty ({rate:.1%})",
                column=name,
                evidence={
                    "sample_lines": ", ".join(str(index + 2) for index in missing_rows[:5]),
                },
            )
        )

    return result


def check_whitespace(table: Table, ctx: Context) -> CheckResult:
    """Invisible characters and case variants that break joins."""
    result = CheckResult(name="whitespace", title="Text hygiene")

    for name in table.headers:
        values = table.column(name)
        padded = [i for i, value in enumerate(values) if value != value.strip() and value.strip()]
        doubled = [i for i, value in enumerate(values) if "  " in value.strip()]
        nonbreaking = [i for i, value in enumerate(values) if "\u00a0" in value]
        if padded or doubled or nonbreaking:
            result.issues.append(
                Issue(
                    check="whitespace",
                    severity=Severity.WARNING,
                    message=(
                        f"{len(padded)} padded, {len(doubled)} with double spaces, "
                        f"{len(nonbreaking)} with non-breaking spaces"
                    ),
                    column=name,
                    evidence={
                        "sample_lines": ", ".join(
                            str(i + 2) for i in sorted(set(padded + doubled + nonbreaking))[:5]
                        )
                    },
                )
            )

        present = [value.strip() for value in values if value.strip()]
        variants: dict[str, set[str]] = defaultdict(set)
        for value in present:
            variants[value.lower()].add(value)
        mixed = {key: seen for key, seen in variants.items() if len(seen) > 1}
        if mixed and len(mixed) <= 10 and len(present) > 0:
            example_key = next(iter(mixed))
            example = sorted(mixed[example_key])
            result.issues.append(
                Issue(
                    check="whitespace",
                    severity=Severity.INFO,
                    message=(
                        f"{len(mixed)} values differ only by letter case, "
                        "which splits group-by results"
                    ),
                    column=name,
                    value=" vs ".join(example),
                )
            )

    return result


def check_units(table: Table, ctx: Context) -> CheckResult:
    """Mixed measurement units inside one column."""
    result = CheckResult(name="units", title="Measurement units")

    found_any = False
    for name in table.headers:
        values = table.column(name)
        parsed: list[tuple[int, units.Quantity]] = []
        for index, value in enumerate(values):
            quantity = units.parse_quantity(value)
            if quantity is not None:
                parsed.append((index, quantity))
        if not parsed:
            continue
        found_any = True

        families = Counter(quantity.family for _index, quantity in parsed)
        if len(families) > 1:
            result.issues.append(
                Issue(
                    check="units",
                    severity=Severity.ERROR,
                    message=(
                        "column mixes unit families: "
                        + ", ".join(f"{family} ({count})" for family, count in families.items())
                    ),
                    column=name,
                )
            )
            continue

        family = next(iter(families))
        distinct = Counter(quantity.unit for _index, quantity in parsed)
        if len(distinct) > 1:
            base = next(iter(parsed))[1].base_unit
            result.issues.append(
                Issue(
                    check="units",
                    severity=Severity.WARNING,
                    message=(
                        "mixed units inside one family: "
                        + ", ".join(f"{unit} ({count})" for unit, count in distinct.items())
                        + f"; convert to {base} before aggregating"
                    ),
                    column=name,
                    evidence={
                        "sample_lines": ", ".join(str(index + 2) for index, _q in parsed[:5])
                    },
                )
            )

        declared = units.declared_unit(name)
        if declared is not None:
            declared_family = next(
                (family_name for family_name, table_units in units.FAMILIES.items() if declared in table_units),
                None,
            )
            if declared_family is not None and declared_family != family:
                result.issues.append(
                    Issue(
                        check="units",
                        severity=Severity.ERROR,
                        message=f"header declares {declared_family} but values are {family}",
                        column=name,
                    )
                )
        elif len(distinct) == 1:
            unit = next(iter(distinct))
            result.issues.append(
                Issue(
                    check="units",
                    severity=Severity.INFO,
                    message=f"unit is only written in the cells ({unit}); declare it in the header",
                    column=name,
                )
            )

    if not found_any:
        result.note = "no cells carried a unit suffix"

    return result


def check_numeric(table: Table, ctx: Context) -> CheckResult:
    """Cells that break a column which is otherwise numeric."""
    result = CheckResult(name="numeric", title="Numeric parsing")

    # Unit columns are checked by check_units; treating "43.2 kg" as a failed
    # number would report the same column twice for two different reasons.
    candidates = set(ctx.outlier_columns) - set(ctx.unit_columns)
    for name in table.headers:
        if name in ctx.unit_columns:
            continue
        values = table.column(name)
        present = [value for value in values if value.strip().lower() not in NULL_TOKENS]
        if not present:
            continue
        parseable = [value for value in present if stats.parse_number(value) is not None]
        ratio = len(parseable) / len(present)
        looks_numeric = ratio >= 0.9 or name in candidates
        if not looks_numeric:
            continue
        if len(parseable) == len(present):
            continue
        broken = [
            index
            for index, value in enumerate(values)
            if value.strip().lower() not in NULL_TOKENS and stats.parse_number(value) is None
        ]
        result.issues.append(
            Issue(
                check="numeric",
                severity=Severity.WARNING,
                message=(
                    f"{len(broken)} {_plural(len(broken), 'cell')} "
                    f"{'does not parse as a number' if len(broken) == 1 else 'do not parse as numbers'} "
                    f"({ratio:.1%} parse fine)"
                ),
                column=name,
                evidence={
                    "sample_lines": ", ".join(str(index + 2) for index in broken[:5]),
                    "sample_values": ", ".join(
                        repr(values[index][:40]) for index in broken[:3]
                    ),
                },
            )
        )

    return result


def check_outliers(table: Table, ctx: Context) -> CheckResult:
    """IQR fences on numeric columns, with a MAD cross-check."""
    result = CheckResult(name="outliers", title="Outliers")

    columns = ctx.outlier_columns or [
        name
        for name in table.headers
        if stats.is_numeric_column(table.column(name))
    ]
    tested = 0
    for name in columns:
        if name not in table.headers:
            result.issues.append(
                Issue(
                    check="outliers",
                    severity=Severity.WARNING,
                    message="column declared for outlier checks but absent",
                    column=name,
                )
            )
            continue
        values = stats.numeric_values(table.column(name))
        if len(values) < 20:
            continue
        tested += 1
        rows = [
            index
            for index, value in enumerate(table.column(name))
            if stats.parse_number(value) is not None
        ]
        found = stats.iqr_outliers(values, k=ctx.outlier_iqr_k)
        mad = stats.mad_outliers(values)
        for position, value, low, high in found:
            result.issues.append(
                Issue(
                    check="outliers",
                    severity=Severity.WARNING,
                    message=(
                        f"outside IQR fences [{_format_number(low)}, {_format_number(high)}]; "
                        f"{len(mad)} column {_plural(len(mad), 'value')} flagged by MAD"
                    ),
                    row=rows[position],
                    column=name,
                    value=_format_number(value),
                )
            )

    if tested == 0:
        result.note = "no numeric column had at least 20 values to test"

    return result


def check_coordinates(table: Table, ctx: Context) -> CheckResult:
    """Latitude and longitude validity, including swapped axes."""
    result = CheckResult(name="coordinates", title="Coordinates")

    latitude, longitude = ctx.latitude, ctx.longitude
    if latitude is None or longitude is None or latitude not in table.headers or longitude not in table.headers:
        result.note = "no coordinate columns configured or detected, check skipped"
        return result

    result.note = f"reading {latitude} / {longitude}"

    for index in range(table.n_rows):
        raw_lat = table.value_at(index, latitude)
        raw_lon = table.value_at(index, longitude)
        if raw_lat.strip().lower() in NULL_TOKENS and raw_lon.strip().lower() in NULL_TOKENS:
            result.issues.append(
                Issue(
                    check="coordinates",
                    severity=Severity.WARNING,
                    message="both coordinates are empty",
                    row=index,
                )
            )
            continue
        try:
            coordinate = geo.parse_coordinate(raw_lat, raw_lon)
        except geo.CoordinateError as error:
            result.issues.append(
                Issue(
                    check="coordinates",
                    severity=Severity.ERROR,
                    message=str(error),
                    row=index,
                    value=f"{raw_lat}, {raw_lon}",
                )
            )
            continue

        for axis, problem in (
            ("latitude", geo.latitude_problem(coordinate.latitude)),
            ("longitude", geo.longitude_problem(coordinate.longitude)),
        ):
            if problem is not None:
                result.issues.append(
                    Issue(
                        check="coordinates",
                        severity=Severity.ERROR,
                        message=problem,
                        row=index,
                        column=latitude if axis == "latitude" else longitude,
                        value=f"{coordinate.latitude:.6g}, {coordinate.longitude:.6g}",
                    )
                )

        if geo.looks_swapped(coordinate.latitude, coordinate.longitude):
            result.issues.append(
                Issue(
                    check="coordinates",
                    severity=Severity.ERROR,
                    message="latitude exceeds 90 and longitude fits it: axes look swapped",
                    row=index,
                    value=f"{coordinate.latitude:.6g}, {coordinate.longitude:.6g}",
                )
            )
        if geo.is_null_island(coordinate.latitude, coordinate.longitude):
            result.issues.append(
                Issue(
                    check="coordinates",
                    severity=Severity.WARNING,
                    message="(0, 0) is usually a default, not a real location",
                    row=index,
                )
            )

    return result


def check_dates(table: Table, ctx: Context) -> CheckResult:
    """Date columns: unparseable values and ambiguous day/month order."""
    result = CheckResult(name="dates", title="Dates")

    candidates = list(ctx.date_columns) or [name for name in table.headers if DATE_HINTS.search(name)]
    if not candidates:
        result.note = "no date-like columns found"
        return result

    for name in candidates:
        if name not in table.headers:
            result.issues.append(
                Issue(
                    check="dates",
                    severity=Severity.WARNING,
                    message="date column declared but absent",
                    column=name,
                )
            )
            continue
        values = table.column(name)
        present = [
            (index, value.strip())
            for index, value in enumerate(values)
            if value.strip().lower() not in NULL_TOKENS
        ]
        if not present:
            continue

        bad: list[int] = []
        ambiguous: list[int] = []
        for index, value in present:
            parsed_iso = _try_iso(value)
            if parsed_iso:
                continue
            day_first = _try_format(value, "%d/%m/%Y")
            month_first = _try_format(value, "%m/%d/%Y")
            if day_first and month_first:
                ambiguous.append(index)
            elif day_first or month_first:
                continue
            elif _try_any(value):
                continue
            else:
                bad.append(index)

        if bad:
            result.issues.append(
                Issue(
                    check="dates",
                    severity=Severity.WARNING,
                    message=f"{len(bad)} {_plural(len(bad), 'value')} "
                    f"{'is' if len(bad) == 1 else 'are'} not recognisable dates",
                    column=name,
                    evidence={
                        "sample_lines": ", ".join(str(index + 2) for index in bad[:5]),
                        "sample_values": ", ".join(values[index][:30] for index in bad[:3]),
                    },
                )
            )
        if ambiguous:
            result.issues.append(
                Issue(
                    check="dates",
                    severity=Severity.WARNING,
                    message=(
                        f"{len(ambiguous)} {_plural(len(ambiguous), 'value')} "
                        f"{'parses' if len(ambiguous) == 1 else 'parse'} as both day-first "
                        "and month-first; pin the format explicitly"
                    ),
                    column=name,
                    evidence={
                        "sample_lines": ", ".join(str(index + 2) for index in ambiguous[:5])
                    },
                )
            )

    return result


def _try_iso(value: str) -> bool:
    candidate = value.replace("Z", "+00:00")
    try:
        datetime.fromisoformat(candidate)
        return True
    except ValueError:
        return False


def _try_format(value: str, fmt: str) -> bool:
    try:
        datetime.strptime(value, fmt)
        return True
    except ValueError:
        return False


def _try_any(value: str) -> bool:
    return any(_try_format(value, fmt) for fmt in _DATE_FORMATS)


CHECKS = (
    check_schema,
    check_duplicates,
    check_missing,
    check_whitespace,
    check_units,
    check_numeric,
    check_outliers,
    check_coordinates,
    check_dates,
)


def run_all(table: Table, ctx: Context) -> list[CheckResult]:
    ctx.resolve_coordinates(table.headers)
    return [check(table, ctx) for check in CHECKS]
