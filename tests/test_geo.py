import pytest

from dqa import geo


def test_parse_valid_pair():
    coordinate = geo.parse_coordinate("-6.12", "106.85")
    assert coordinate.latitude == -6.12
    assert coordinate.longitude == 106.85


@pytest.mark.parametrize("raw", ["", "NA", "null", "-", None])
def test_parse_rejects_null_tokens(raw):
    with pytest.raises(geo.CoordinateError):
        geo.parse_coordinate(raw, "106.85")


def test_parse_rejects_text():
    with pytest.raises(geo.CoordinateError):
        geo.parse_coordinate("south", "106.85")


def test_latitude_bounds():
    assert geo.latitude_problem(95.0) is not None
    assert geo.latitude_problem(-95.0) is not None
    assert geo.latitude_problem(-6.1) is None


def test_sentinel_is_not_a_coordinate():
    assert geo.latitude_problem(-999.0) is not None
    assert geo.longitude_problem(-9999.0) is not None


def test_swapped_detection():
    assert geo.looks_swapped(106.42, -6.77) is True
    assert geo.looks_swapped(-6.42, 106.77) is False


def test_null_island():
    assert geo.is_null_island(0.0, 0.0) is True
    assert geo.is_null_island(0.0, 0.001) is False
