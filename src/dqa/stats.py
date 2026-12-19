"""Small numeric helpers: tolerant parsing and bounded outlier detection."""

from __future__ import annotations

import math
import statistics

NULL_TOKENS = {"", "na", "n/a", "null", "none", "nan", "-", "?"}


def parse_number(raw: str | None) -> float | None:
    """Parse ``"12.4"``, ``" 12.4 "``, ``"1,204.5"`` and ``"12%"``."""
    if raw is None:
        return None
    text = raw.strip()
    if text.lower() in NULL_TOKENS:
        return None
    if text.endswith("%"):
        text = text[:-1].strip()
    if "," in text and "." in text:
        text = text.replace(",", "")
    elif text.count(",") == 1 and len(text.split(",")[-1]) == 3:
        text = text.replace(",", "")
    else:
        text = text.replace(",", ".")
    try:
        value = float(text)
    except ValueError:
        return None
    if math.isnan(value) or math.isinf(value):
        return None
    return value


def is_numeric_column(values: list[str], threshold: float = 0.9) -> bool:
    present = [value for value in values if value.strip().lower() not in NULL_TOKENS]
    if not present:
        return False
    parsed = sum(1 for value in present if parse_number(value) is not None)
    return parsed / len(present) >= threshold


def numeric_values(values: list[str]) -> list[float]:
    parsed = (parse_number(value) for value in values)
    return [value for value in parsed if value is not None]


def iqr_bounds(values: list[float], k: float = 1.5) -> tuple[float, float]:
    """Tukey fences. Requires at least four points."""
    if len(values) < 4:
        raise ValueError("iqr_bounds needs at least four values")
    ordered = sorted(values)
    q1, _q2, q3 = statistics.quantiles(ordered, n=4, method="inclusive")
    spread = q3 - q1
    return q1 - k * spread, q3 + k * spread


def iqr_outliers(values: list[float], k: float = 1.5) -> list[tuple[int, float, float, float]]:
    """Return ``(position, value, low, high)`` for every value outside the fences."""
    if len(values) < 4:
        return []
    low, high = iqr_bounds(values, k)
    return [
        (position, value, low, high)
        for position, value in enumerate(values)
        if value < low or value > high
    ]


def mad_outliers(values: list[float], threshold: float = 3.5) -> list[tuple[int, float, float]]:
    """Median absolute deviation, more robust when outliers dominate the spread."""
    if len(values) < 4:
        return []
    median = statistics.median(values)
    deviations = [abs(value - median) for value in values]
    mad = statistics.median(deviations)
    if mad == 0:
        return []
    limit = threshold * 1.4826 * mad
    return [
        (position, value, limit)
        for position, value in enumerate(values)
        if abs(value - median) > limit
    ]
