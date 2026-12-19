import json

from conftest import EXAMPLES

from dqa import audit
from dqa import cli
from dqa.config import load_config
from dqa.model import Severity
from dqa.report import render_html


def test_audit_runs_end_to_end_on_sample():
    run = audit(EXAMPLES / "sample_events.csv", EXAMPLES / "dqa.toml")
    assert run.rows == 33
    assert run.verdict in {"blocked", "usable with warnings"}
    assert run.counts[Severity.ERROR] > 0
    names = {result.name for result in run.results}
    assert {"schema", "duplicates", "units", "coordinates", "dates"} <= names


def test_sample_findings_are_the_planted_ones():
    run = audit(EXAMPLES / "sample_events.csv", EXAMPLES / "dqa.toml")
    by_check = {result.name: result for result in run.results}

    duplicate_rows = {issue.row for issue in by_check["duplicates"].issues}
    assert 9 in duplicate_rows  # EV009 repeated verbatim

    unit_messages = " ".join(issue.message for issue in by_check["units"].issues)
    assert "mixed units" in unit_messages

    coordinate_messages = " ".join(issue.message for issue in by_check["coordinates"].issues)
    assert "swapped" in coordinate_messages
    assert "default, not a real location" in coordinate_messages

    date_messages = " ".join(issue.message for issue in by_check["dates"].issues)
    assert "not recognisable dates" in date_messages


def test_report_is_self_contained_and_escapes_html():
    run = audit(EXAMPLES / "sample_events.csv", EXAMPLES / "dqa.toml")
    html = render_html(run, sample_rows=5)
    assert html.startswith("<!doctype html>")
    assert "<script" not in html
    assert "http://" not in html and "https://" not in html
    assert "Data quality report" in html
    assert "more findings not shown" in html


def test_cli_writes_report_and_returns_failure_code(tmp_path):
    out = tmp_path / "report.html"
    code = cli.main([str(EXAMPLES / "sample_events.csv"), "-c", str(EXAMPLES / "dqa.toml"), "-o", str(out)])
    assert code == 1
    assert out.is_file()
    assert "Data quality report" in out.read_text(encoding="utf-8")


def test_cli_json_output(tmp_path):
    out = tmp_path / "report.html"
    data = tmp_path / "summary.json"
    cli.main([str(EXAMPLES / "sample_events.csv"), "-c", str(EXAMPLES / "dqa.toml"), "-o", str(out), "--json", str(data)])
    payload = json.loads(data.read_text(encoding="utf-8"))
    assert payload["rows"] == 33
    assert payload["totals"]["error"] > 0
    assert any(check["name"] == "coordinates" for check in payload["checks"])


def test_cli_never_fails_when_asked(tmp_path):
    code = cli.main(
        [
            str(EXAMPLES / "sample_events.csv"),
            "-c",
            str(EXAMPLES / "dqa.toml"),
            "-o",
            str(tmp_path / "r.html"),
            "--fail-on",
            "never",
        ]
    )
    assert code == 0


def test_clean_file_has_clean_verdict(tmp_path):
    clean = tmp_path / "clean.csv"
    clean.write_text("id,value\n1,10\n2,20\n3,30\n", encoding="utf-8")
    run = audit(clean)
    assert run.verdict in {"clean", "usable with warnings"}
    assert run.counts[Severity.ERROR] == 0


def test_config_parsing():
    context = load_config(EXAMPLES / "dqa.toml")
    assert context.key_columns == ["event_id"]
    assert context.latitude == "latitude"
    assert context.missing_rate_error == 0.2
    assert context.fail_on == "error"
