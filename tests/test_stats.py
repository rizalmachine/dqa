import pytest

from dqa import stats


@pytest.mark.parametrize(
    ("raw", "expected"),
    [
        ("12.4", 12.4),
        (" 12.4 ", 12.4),
        ("1,204.5", 1204.5),
        ("4,500,000", 4500000.0),
        ("1.234.567,89", 1234567.89),
        ("Rp 4.500.000", 4500000.0),
        ("12%", 12.0),
        ("-3", -3.0),
        ("2e3", 2000.0),
    ],
)
def test_parse_number(raw, expected):
    assert stats.parse_number(raw) == expected


@pytest.mark.parametrize("raw", ["", "n/a", "null", "-", "abc", "nan", "inf"])
def test_parse_number_rejects(raw):
    assert stats.parse_number(raw) is None


def test_is_numeric_column():
    assert stats.is_numeric_column(["1", "2", "3.5", ""]) is True
    assert stats.is_numeric_column(["a", "b", "c"]) is False
    assert stats.is_numeric_column(["", "  ", "na"]) is False


def test_iqr_bounds_known_values():
    low, high = stats.iqr_bounds([1, 2, 3, 4, 5, 6, 7, 8])
    assert low < 1
    assert high > 8


def test_iqr_flags_extreme_value():
    values = [10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 500]
    found = stats.iqr_outliers(values)
    assert len(found) == 1
    position, value, _low, _high = found[0]
    assert position == 10
    assert value == 500


def test_iqr_needs_enough_points():
    assert stats.iqr_outliers([1, 2]) == []
    with pytest.raises(ValueError):
        stats.iqr_bounds([1, 2, 3])


def test_mad_flags_extreme_value():
    values = [10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 500]
    found = stats.mad_outliers(values)
    assert any(value == 500 for _position, value, _limit in found)
