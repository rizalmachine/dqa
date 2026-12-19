"""Core data structures for a quality audit run.

An audit produces ``Issue`` objects, never silent fixes. Every issue carries the
row index it came from, the column name, the offending value, and optional
evidence so a reviewer can reproduce the finding by hand.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum


class Severity(str, Enum):
    """How much a finding should block downstream use of the data."""

    ERROR = "error"
    WARNING = "warning"
    INFO = "info"

    @property
    def rank(self) -> int:
        return _RANK[self]


_RANK = {Severity.ERROR: 0, Severity.WARNING: 1, Severity.INFO: 2}


@dataclass(frozen=True, slots=True)
class Issue:
    check: str
    severity: Severity
    message: str
    row: int | None = None
    column: str | None = None
    value: str | None = None
    evidence: dict[str, str] = field(default_factory=dict)

    def as_row(self) -> list[str]:
        return [
            self.severity.value,
            self.check,
            "" if self.column is None else self.column,
            "" if self.row is None else str(self.row + 2),  # +2: 1-based line incl. header
            "" if self.value is None else self.value,
            self.message,
        ]


@dataclass(slots=True)
class CheckResult:
    name: str
    title: str
    issues: list[Issue] = field(default_factory=list)
    note: str = ""

    @property
    def counts(self) -> dict[Severity, int]:
        counts = {severity: 0 for severity in Severity}
        for issue in self.issues:
            counts[issue.severity] += 1
        return counts

    @property
    def passed(self) -> bool:
        return not any(issue.severity is Severity.ERROR for issue in self.issues)

    @property
    def worst(self) -> Severity | None:
        if not self.issues:
            return None
        return min((issue.severity for issue in self.issues), key=lambda s: s.rank)


@dataclass(slots=True)
class RunReport:
    source: str
    rows: int
    columns: list[str]
    results: list[CheckResult] = field(default_factory=list)

    @property
    def counts(self) -> dict[Severity, int]:
        totals = {severity: 0 for severity in Severity}
        for result in self.results:
            for severity, count in result.counts.items():
                totals[severity] += count
        return totals

    @property
    def failed_checks(self) -> list[CheckResult]:
        return [result for result in self.results if not result.passed]

    @property
    def verdict(self) -> str:
        if not self.results:
            return "no checks ran"
        if any(result.counts[Severity.ERROR] for result in self.results):
            return "blocked"
        if any(result.counts[Severity.WARNING] for result in self.results):
            return "usable with warnings"
        return "clean"
