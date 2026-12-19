from dqa import units


def test_parses_number_with_unit():
    quantity = units.parse_quantity("12.4 km")
    assert quantity is not None
    assert quantity.value == 12.4
    assert quantity.unit == "km"
    assert quantity.family == "length"
    assert quantity.base_value == 12400.0


def test_parses_without_space():
    quantity = units.parse_quantity("4.2mi")
    assert quantity is not None
    assert quantity.family == "length"
    assert round(quantity.base_value) == 6759


def test_parses_thousands_separator():
    quantity = units.parse_quantity("1,204 m")
    assert quantity is not None
    assert quantity.value == 1204.0


def test_parses_negative_and_scientific():
    assert units.parse_quantity("-30.5 C").value == -30.5
    assert units.parse_quantity("2e3 m").value == 2000.0


def test_returns_none_without_unit():
    assert units.parse_quantity("12.4") is None
    assert units.parse_quantity("") is None
    assert units.parse_quantity("unknown") is None


def test_families_are_distinguished():
    assert units.parse_quantity("5 kg").family == "mass"
    assert units.parse_quantity("5 F").family == "temperature"


def test_declared_unit_from_header():
    assert units.declared_unit("depth_km") == "km"
    assert units.declared_unit("mass (kg)") == "kg"
    assert units.declared_unit("magnitude") is None
