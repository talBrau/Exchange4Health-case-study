"""Reads a CSV file as raw text rows. Knows nothing about what the columns mean."""

import csv
from collections.abc import Collection, Iterator
from pathlib import Path

Row = dict[str, str]


class MissingColumnsError(Exception):
    """The file lacks a column we need. Stops the import: no row of it can be read."""


def read_rows(path: Path, columns: Collection[str]) -> Iterator[tuple[int, Row | str]]:
    """Yields (line number in the file, row), or a reason instead of the row when its
    number of values differs from the header. The header is line 1. A UTF-8 BOM is accepted."""
    with path.open(newline="", encoding="utf-8-sig") as f:
        reader = csv.reader(f)
        header = [name.strip() for name in next(reader, [])]
        missing = [c for c in columns if c not in header]
        if missing:
            raise MissingColumnsError(f"{path.name}: missing columns {', '.join(missing)}")
        for values in reader:
            if not values:
                continue  # blank line
            if len(values) != len(header):
                yield reader.line_num, f"expected {len(header)} values, found {len(values)}"
            else:
                yield reader.line_num, dict(zip(header, values))
