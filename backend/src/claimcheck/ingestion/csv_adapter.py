"""Reads a CSV file as raw text rows. Knows nothing about what the columns mean."""

import csv
from collections.abc import Iterator
from pathlib import Path


def read_rows(path: Path) -> Iterator[tuple[int, dict[str, str]]]:
    """Yields (line number in the file, row). The header is line 1."""
    with path.open(newline="", encoding="utf-8") as f:
        for line, row in enumerate(csv.DictReader(f), start=2):
            yield line, row
