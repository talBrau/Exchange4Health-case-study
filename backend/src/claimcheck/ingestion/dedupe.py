"""Drops rows that are fully identical. The same id with different content is set aside, every copy."""

from collections.abc import Callable
from dataclasses import dataclass
from typing import Generic, TypeVar

from claimcheck.ingestion.report import SetAside

T = TypeVar("T")


@dataclass(frozen=True)
class Deduped(Generic[T]):
    kept: list[tuple[int, T]]
    """(line number, item), first copy of each id."""
    dropped_identical: int
    conflicts: list[SetAside]


def dedupe(rows: list[tuple[int, T]], key: Callable[[T], str]) -> Deduped[T]:
    """rows are (line number, parsed item). Compares items after normalizing."""
    groups: dict[str, list[tuple[int, T]]] = {}
    for line, item in rows:
        groups.setdefault(key(item), []).append((line, item))

    kept: list[tuple[int, T]] = []
    dropped = 0
    conflicts: list[SetAside] = []
    for item_id, group in groups.items():
        first = group[0][1]
        if all(item == first for _, item in group):
            kept.append(group[0])
            dropped += len(group) - 1
        else:
            lines = ", ".join(str(line) for line, _ in group)
            reason = f"{item_id}: same id, different content (rows {lines})"
            conflicts.extend(SetAside(row=line, reason=reason) for line, _ in group)
    return Deduped(kept, dropped, conflicts)
