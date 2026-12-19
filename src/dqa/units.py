"""Measurement parsing and unit-family detection.

A column that mixes kilometres and miles is not a formatting quirk: it silently
corrupts every aggregate computed from it. This module parses quantities such as
``"12.4 km"`` and reports which unit family each value belongs to.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

_QUANTITY = re.compile(
    r"""^\s*
        (?P<number>[-+]?(?:\d{1,3}(?:,\d{3})+|\d+)(?:\.\d+)?(?:[eE][-+]?\d+)?)
        \s*
        (?P<unit>[A-Za-z°µ/\^][A-Za-z°µ/\^0-9]*)?
        \s*$""",
    re.VERBOSE,
)

LENGTH = {
    "m": 1.0,
    "meter": 1.0,
    "metre": 1.0,
    "meters": 1.0,
    "metres": 1.0,
    "km": 1000.0,
    "kilometer": 1000.0,
    "kilometre": 1000.0,
    "kilometers": 1000.0,
    "kilometres": 1000.0,
    "cm": 0.01,
    "mm": 0.001,
    "mi": 1609.344,
    "mile": 1609.344,
    "miles": 1609.344,
    "ft": 0.3048,
    "feet": 0.3048,
    "foot": 0.3048,
    "yd": 0.9144,
    "yard": 0.9144,
    "yds": 0.9144,
    "nmi": 1852.0,
}

MASS = {
    "kg": 1.0,
    "kilogram": 1.0,
    "kilograms": 1.0,
    "g": 0.001,
    "gram": 0.001,
    "grams": 0.001,
    "mg": 1e-6,
    "lb": 0.45359237,
    "lbs": 0.45359237,
    "pound": 0.45359237,
    "pounds": 0.45359237,
    "oz": 0.028349523125,
    "t": 1000.0,
    "tonne": 1000.0,
    "tonnes": 1000.0,
}

TEMPERATURE = {
    "c": 1.0,
    "°c": 1.0,
    "celsius": 1.0,
    "f": 1.0,
    "°f": 1.0,
    "fahrenheit": 1.0,
    "k": 1.0,
    "kelvin": 1.0,
}

FAMILIES: dict[str, dict[str, float]] = {
    "length": LENGTH,
    "mass": MASS,
    "temperature": TEMPERATURE,
}

_BASE_UNIT = {"length": "m", "mass": "kg", "temperature": "C"}


@dataclass(frozen=True, slots=True)
class Quantity:
    value: float
    unit: str
    family: str

    @property
    def base_value(self) -> float:
        return self.value * FAMILIES[self.family][self.unit]

    @property
    def base_unit(self) -> str:
        return _BASE_UNIT[self.family]


def _parse_number(text: str) -> float | None:
    cleaned = text.replace(",", "")
    try:
        return float(Decimal(cleaned))
    except (InvalidOperation, ValueError):
        return None


def parse_quantity(text: str) -> Quantity | None:
    """Parse ``"12.4 km"`` or ``"12.4km"``. Returns None when there is no unit."""
    if text is None:
        return None
    match = _QUANTITY.match(text)
    if not match:
        return None
    unit = (match.group("unit") or "").strip()
    if not unit:
        return None
    number = _parse_number(match.group("number"))
    if number is None:
        return None
    lowered = unit.lower()
    for family, units in FAMILIES.items():
        if lowered in units:
            return Quantity(value=number, unit=lowered, family=family)
    return None


def declared_unit(header: str) -> str | None:
    """Guess a unit declared in a header such as ``depth_km`` or ``mass (kg)``."""
    lowered = header.lower()
    for family, units in FAMILIES.items():
        for unit, _factor in units.items():
            if len(unit) < 2:
                continue
            for separator in ("_", " ", "(", "-"):
                if f"{separator}{unit}" in lowered:
                    return unit
    return None
