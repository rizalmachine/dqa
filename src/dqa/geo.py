"""Geographic coordinate validation.

Includes the failure modes that survive a naive range check: swapped latitude
and longitude, the (0, 0) null island default, and numeric sentinels such as
-999 that look like valid coordinates.
"""

from __future__ import annotations

from dataclasses import dataclass

NULL_TOKENS = {"", "na", "n/a", "null", "none", "nan", "-", "?", "unknown", "not available"}

# Sentinels that parse as numbers, so they pass a range check but are not data.
NUMERIC_SENTINELS = {-999.0, -9999.0, -99999.0, 999.0, 9999.0}


@dataclass(frozen=True, slots=True)
class Coordinate:
    latitude: float
    longitude: float


class CoordinateError(ValueError):
    """Raised when a coordinate cannot be interpreted at all."""


def parse_coordinate(latitude: str | None, longitude: str | None) -> Coordinate:
    lat = _parse_axis(latitude, "latitude")
    lon = _parse_axis(longitude, "longitude")
    return Coordinate(latitude=lat, longitude=lon)


def _parse_axis(raw: str | None, axis: str) -> float:
    if raw is None or raw.strip().lower() in NULL_TOKENS:
        raise CoordinateError(f"{axis} is empty or a null token")
    try:
        return float(raw.strip())
    except ValueError as exc:
        raise CoordinateError(f"{axis} is not a number: {raw!r}") from exc


def latitude_problem(value: float) -> str | None:
    if value in NUMERIC_SENTINELS:
        return "numeric sentinel, not a real latitude"
    if value < -90.0 or value > 90.0:
        return "latitude outside [-90, 90]"
    return None


def longitude_problem(value: float) -> str | None:
    if value in NUMERIC_SENTINELS:
        return "numeric sentinel, not a real longitude"
    if value < -180.0 or value > 180.0:
        return "longitude outside [-180, 180]"
    return None


def looks_swapped(latitude: float, longitude: float) -> bool:
    """A latitude beyond 90 is only plausible if the two axes were swapped."""
    return abs(latitude) > 90.0 and abs(longitude) <= 90.0


def is_null_island(latitude: float, longitude: float) -> bool:
    return latitude == 0.0 and longitude == 0.0
