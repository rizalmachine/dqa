from dqa import checks
from dqa.config import Context
from dqa.loader import Table
from dqa.model import Severity


def make_table(headers, rows):
    return Table(headers=list(headers), rows=[list(row) for row in rows], source="memory")


def issues_named(result, column=None):
    return [issue for issue in result.issues if column is None or issue.column == column]


def test_exact_duplicate_reports_first_occurrence():
    table = make_table(["id", "v"], [["1", "a"], ["2", "b"], ["1", "a"]])
    result = checks.check_duplicates(table, Context())
    assert len(result.issues) == 1
    assert result.issues[0].row == 2
    assert result.issues[0].severity is Severity.ERROR
    assert result.issues[0].evidence["first_seen_line"] == "2"


def test_exact_duplicate_not_also_reported_as_key_duplicate():
    table = make_table(["id", "v"], [["1", "a"], ["2", "b"], ["1", "a"]])
    result = checks.check_duplicates(table, Context(key_columns=["id"]))
    assert len(result.issues) == 1
    assert "exact duplicate" in result.issues[0].message


def test_key_duplicate_reports_second_row():
    table = make_table(
        ["id", "v"], [["1", "a"], ["2", "b"], ["1", "c"]]
    )
    result = checks.check_duplicates(table, Context(key_columns=["id"]))
    key_issues = [issue for issue in result.issues if issue.column == "id"]
    assert len(key_issues) == 1
    assert key_issues[0].row == 2


def test_unique_key_is_noted_not_flagged():
    table = make_table(["id"], [["1"], ["2"], ["3"]])
    result = checks.check_duplicates(table, Context(key_columns=["id"]))
    assert result.issues == []
    assert "unique" in result.note


def test_missing_in_required_column_is_error():
    table = make_table(["id", "lat"], [["1", "-6.1"], ["2", ""], ["3", "NA"]])
    result = checks.check_missing(table, Context(required=["lat"]))
    lat_issue = issues_named(result, "lat")[0]
    assert lat_issue.severity is Severity.ERROR
    assert "2 of 3" in lat_issue.message


def test_missing_rate_escalates_to_error():
    rows = [["1", ""], ["2", ""], ["3", "x"]]
    result = checks.check_missing(make_table(["id", "v"], rows), Context(missing_rate_error=0.2))
    assert issues_named(result, "v")[0].severity is Severity.ERROR


def test_whitespace_padding_flagged():
    table = make_table(["region"], [["Java"], [" Java "], ["Sumatra"]])
    result = checks.check_whitespace(table, Context())
    assert any("padded" in issue.message for issue in result.issues)


def test_case_variants_flagged_as_info():
    table = make_table(["region"], [["Java"], ["java"], ["JAVA"]])
    result = checks.check_whitespace(table, Context())
    info = [issue for issue in result.issues if issue.severity is Severity.INFO]
    assert info and "letter case" in info[0].message


def test_units_mixed_family_is_error():
    table = make_table(["weight"], [["5 kg"], ["11 lb"], ["3 m"]])
    result = checks.check_units(table, Context())
    assert any(issue.severity is Severity.ERROR for issue in result.issues)


def test_units_same_family_warns_and_names_base_unit():
    table = make_table(["depth_km"], [["12 km"], ["4.2 mi"], ["8000 m"]])
    result = checks.check_units(table, Context())
    warning = [issue for issue in result.issues if issue.severity is Severity.WARNING][0]
    assert "mixed units" in warning.message
    assert "convert to m" in warning.message


def test_coordinates_detect_swapped_axes():
    table = make_table(["lat", "lon"], [["-6.12", "106.85"], ["106.42", "-6.77"]])
    result = checks.check_coordinates(table, Context(latitude="lat", longitude="longitude_of_the_earth"))
    # column name mismatch -> skipped
    assert result.issues == []

    result = checks.check_coordinates(table, Context(latitude="lat", longitude="lon"))
    swapped = [issue for issue in result.issues if "swapped" in issue.message]
    assert len(swapped) == 1
    assert swapped[0].row == 1


def test_coordinates_flag_null_island_and_sentinels():
    table = make_table(["lat", "lon"], [["0", "0"], ["-999", "106.1"]])
    result = checks.check_coordinates(table, Context(latitude="lat", longitude="lon"))
    messages = " ".join(issue.message for issue in result.issues)
    assert "default, not a real location" in messages
    assert "sentinel" in messages


def test_coordinates_skip_when_columns_absent():
    result = checks.check_coordinates(make_table(["a"], [["1"]]), Context())
    assert result.note.startswith("no coordinate columns")


def test_outlier_row_maps_to_source_row():
    rows = [[f"E{i:02d}", str(4.0 + i * 0.1)] for i in range(24)]
    rows[7][1] = "9.4"
    table = make_table(["id", "magnitude"], rows)
    result = checks.check_outliers(table, Context(outlier_columns=["magnitude"]))
    assert len(result.issues) == 1
    assert result.issues[0].row == 7
    assert result.issues[0].value == "9.4"


def test_outlier_check_needs_twenty_values():
    rows = [[str(i)] for i in range(5)]
    result = checks.check_outliers(make_table(["v"], rows), Context())
    assert result.note.startswith("no numeric column")


def test_dates_flag_invalid_and_ambiguous():
    table = make_table(
        ["event_time"], [["2026-01-04T10:12:00"], ["03/04/2026"], ["2026-13-45"]]
    )
    result = checks.check_dates(table, Context(date_columns=["event_time"]))
    messages = " ".join(issue.message for issue in result.issues)
    assert "not recognisable dates" in messages
    assert "day-first and month-first" in messages


def test_schema_flags_duplicate_and_empty_headers():
    table = make_table(["id", "id", ""], [["1", "2", "3"]])
    result = checks.check_schema(table, Context())
    messages = " ".join(issue.message for issue in result.issues)
    assert "appears more than once" in messages
    assert "empty header" in messages


def test_schema_flags_missing_required_column():
    result = checks.check_schema(make_table(["id"], [["1"]]), Context(required=["lat"]))
    assert any(issue.column == "lat" and issue.severity is Severity.ERROR for issue in result.issues)


def test_numeric_check_reports_broken_cells():
    rows = [[str(value)] for value in (4.1, 4.2, 4.3, 4.4, 4.5, 4.6, 4.7, 4.8, 4.9)]
    rows.append(["four"])
    result = checks.check_numeric(make_table(["magnitude"], rows), Context())
    assert any(issue.severity is Severity.WARNING for issue in result.issues)


def test_numeric_check_skips_declared_unit_columns():
    table = make_table(["weight"], [["43.2 kg"], ["6.0 kg"], ["10.0 lb"]])
    result = checks.check_numeric(table, Context(unit_columns=["weight"]))
    assert result.issues == []


def test_numeric_check_reads_thousands_separators():
    amounts = ["450,000", "1,200,000", "4,500,000", "2,750,000", "3,100,000",
               "800,000", "1,900,000", "2,200,000", "3,400,000"]
    rows = [[amount] for amount in amounts] + [["1.2 juta"]]
    result = checks.check_numeric(make_table(["amount"], rows), Context())
    messages = " ".join(issue.message for issue in result.issues)
    assert "1 cell" in messages
