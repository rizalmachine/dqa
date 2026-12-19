"""Audit configuration.

Kept as a plain dataclass plus a thin TOML reader so checks stay testable
without touching the filesystem.
"""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, field
from pathlib import Path

_LATITUDE_HINTS = ("lat", "latitude", "y")
_LONGITUDE_HINTS = ("lon", "lng", "long", "longitude", "x")


@dataclass(slots=True)
class Context:
    key_columns: list[str] = field(default_factory=list)
    latitude: str | None = None
    longitude: str | None = None
    required: list[str] = field(default_factory=list)
    unit_columns: list[str] = field(default_factory=list)
    date_columns: list[str] = field(default_factory=list)
    outlier_columns: list[str] = field(default_factory=list)
    missing_rate_error: float = 0.2
    outlier_iqr_k: float = 1.5
    sample_rows: int = 25
    fail_on: str = "error"

    def resolve_coordinates(self, headers: list[str]) -> None:
        """Fill latitude/longitude from headers when the config left them blank."""
        lowered = {header.strip().lower(): header for header in headers}
        if self.latitude is None:
            for hint in _LATITUDE_HINTS:
                if hint in lowered:
                    self.latitude = lowered[hint]
                    break
        if self.longitude is None:
            for hint in _LONGITUDE_HINTS:
                if hint in lowered:
                    self.longitude = lowered[hint]
                    break


def context_from_dict(data: dict) -> Context:
    columns = data.get("columns", {})
    thresholds = data.get("thresholds", {})
    output = data.get("output", {})
    return Context(
        key_columns=list(columns.get("key", [])),
        latitude=columns.get("latitude"),
        longitude=columns.get("longitude"),
        required=list(columns.get("required", [])),
        unit_columns=list(columns.get("units", [])),
        date_columns=list(columns.get("dates", [])),
        outlier_columns=list(columns.get("numeric_outliers", [])),
        missing_rate_error=float(thresholds.get("missing_rate_error", 0.2)),
        outlier_iqr_k=float(thresholds.get("outlier_iqr_k", 1.5)),
        sample_rows=int(output.get("sample_rows", 25)),
        fail_on=str(output.get("fail_on", "error")),
    )


def load_config(path: str | Path | None) -> Context:
    if path is None:
        return Context()
    with Path(path).open("rb") as handle:
        return context_from_dict(tomllib.load(handle))
