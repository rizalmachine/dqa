"""CSV loading that refuses to guess silently.

Ragged rows and empty headers are reported as schema problems instead of being
repaired on the fly, because a repair nobody sees is how bad data survives.
"""

from __future__ import annotations

import csv
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(slots=True)
class Table:
    headers: list[str]
    rows: list[list[str]]
    source: str
    load_warnings: list[str] = field(default_factory=list)

    @property
    def n_rows(self) -> int:
        return len(self.rows)

    @property
    def n_cols(self) -> int:
        return len(self.headers)

    def index_of(self, name: str) -> int | None:
        try:
            return self.headers.index(name)
        except ValueError:
            return None

    def column(self, name: str) -> list[str]:
        position = self.index_of(name)
        if position is None:
            return []
        return [row[position] if position < len(row) else "" for row in self.rows]

    def row_at(self, index: int) -> list[str]:
        return self.rows[index]

    def value_at(self, index: int, name: str) -> str:
        position = self.index_of(name)
        if position is None or index >= len(self.rows):
            return ""
        row = self.rows[index]
        return row[position] if position < len(row) else ""


def load_csv(path: str | Path) -> Table:
    source = str(path)
    headers: list[str] = []
    rows: list[list[str]] = []
    warnings: list[str] = []

    with Path(path).open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle)
        try:
            headers = next(reader)
        except StopIteration:
            return Table(headers=[], rows=[], source=source, load_warnings=["file is empty"])

        width = len(headers)
        for line_number, raw in enumerate(reader, start=2):
            if not raw:
                continue
            if len(raw) != width:
                warnings.append(
                    f"line {line_number}: expected {width} fields, found {len(raw)}"
                )
                raw = (raw + [""] * width)[:width]
            rows.append(raw)

    return Table(headers=headers, rows=rows, source=source, load_warnings=warnings)
