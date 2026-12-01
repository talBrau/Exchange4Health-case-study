"""What billers did in the app: edits, dismissed suggestions, submissions.

Kept apart from the imported tables. Those never change here, and `ingest` rebuilds them without touching these.
"""

import sqlite3
from collections import defaultdict
from collections.abc import Mapping
from dataclasses import dataclass

from claimcheck.domain import CheckResult

SCHEMA = """
CREATE TABLE IF NOT EXISTS claim_edits (
    claim_id TEXT NOT NULL,
    field TEXT NOT NULL,
    value TEXT,
    PRIMARY KEY (claim_id, field)
);
CREATE TABLE IF NOT EXISTS dismissed_suggestions (
    claim_id TEXT NOT NULL,
    field TEXT NOT NULL,
    proposed TEXT NOT NULL,
    PRIMARY KEY (claim_id, field, proposed)
);
CREATE TABLE IF NOT EXISTS submissions (
    claim_id TEXT PRIMARY KEY,
    result TEXT NOT NULL,
    unedited TEXT NOT NULL,
    units_left INTEGER
);
"""

Edits = dict[str, str | None]
"""Field → its new value, for the fields that differ from the import."""


@dataclass(frozen=True)
class Submission:
    """What the biller saw when submitting. Later edits, submissions and rule changes do not alter it."""

    result: CheckResult
    unedited: CheckResult
    """The same without the claim's own edits, to show what they resolved."""
    units_left: int | None


class WorkStore:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn
        conn.executescript(SCHEMA)

    def edits(self) -> dict[str, Edits]:
        found: dict[str, Edits] = defaultdict(dict)
        for claim_id, field, value in self._conn.execute("SELECT claim_id, field, value FROM claim_edits"):
            found[claim_id][field] = value
        return dict(found)

    def save_edits(self, claim_id: str, edits: Mapping[str, str | None]) -> None:
        """Replaces all edits of the claim."""
        with self._conn:
            self._conn.execute("DELETE FROM claim_edits WHERE claim_id = ?", (claim_id,))
            self._conn.executemany(
                "INSERT INTO claim_edits VALUES (?, ?, ?)", [(claim_id, f, v) for f, v in edits.items()]
            )

    def dismissed(self) -> set[tuple[str, str, str]]:
        """(claim, field, proposed value). A different value later is a new suggestion."""
        return {(c, f, p) for c, f, p in self._conn.execute("SELECT * FROM dismissed_suggestions")}

    def dismiss(self, claim_id: str, field: str, proposed: str) -> None:
        with self._conn:
            self._conn.execute("INSERT INTO dismissed_suggestions VALUES (?, ?, ?)", (claim_id, field, proposed))

    def undo_dismiss(self, claim_id: str, field: str, proposed: str) -> None:
        with self._conn:
            self._conn.execute(
                "DELETE FROM dismissed_suggestions WHERE claim_id = ? AND field = ? AND proposed = ?",
                (claim_id, field, proposed),
            )

    def submissions(self) -> dict[str, Submission]:
        return {
            claim_id: Submission(
                CheckResult.model_validate_json(result), CheckResult.model_validate_json(unedited), units_left
            )
            for claim_id, result, unedited, units_left in self._conn.execute("SELECT * FROM submissions")
        }

    def submit(self, claim_id: str, submission: Submission) -> None:
        with self._conn:
            self._conn.execute(
                "INSERT INTO submissions VALUES (?, ?, ?, ?)",
                (
                    claim_id,
                    submission.result.model_dump_json(),
                    submission.unedited.model_dump_json(),
                    submission.units_left,
                ),
            )
