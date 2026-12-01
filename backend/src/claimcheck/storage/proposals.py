"""Uploaded documents and what the AI proposed from them, with the person's edits and decision."""

import sqlite3
from dataclasses import dataclass

from claimcheck.domain import ProposalStatus, RuleProposal, SourceDocument

SCHEMA = """
CREATE TABLE IF NOT EXISTS proposals (
    proposal_id TEXT PRIMARY KEY,
    document TEXT NOT NULL,
    answer TEXT NOT NULL,
    base_version INTEGER NOT NULL,
    by_ai TEXT NOT NULL,
    proposal TEXT NOT NULL,
    revision INTEGER NOT NULL DEFAULT 0,
    new_version INTEGER,
    shown TEXT
);
"""


@dataclass(frozen=True)
class StoredProposal:
    document: SourceDocument
    answer: str
    """What the model wrote, unchanged."""
    base_version: int
    """The payer's rule set the model was given."""
    by_ai: RuleProposal
    proposal: RuleProposal
    """As edited by a person, with its status."""
    revision: int = 0
    """How often it was edited."""
    new_version: int | None = None
    """The rule set version it became, once approved."""
    shown: str | None = None
    """What the approver saw, once decided (JSON)."""

    @property
    def status(self) -> ProposalStatus:
        return self.proposal.status

    @property
    def edited(self) -> bool:
        return (self.proposal.adds, self.proposal.ends) != (self.by_ai.adds, self.by_ai.ends)


class ProposalStore:
    def __init__(self, conn: sqlite3.Connection) -> None:
        self._conn = conn
        conn.executescript(SCHEMA)

    def all(self) -> list[StoredProposal]:
        """Oldest first."""
        rows = self._conn.execute(
            "SELECT document, answer, base_version, by_ai, proposal, revision, new_version, shown "
            "FROM proposals ORDER BY rowid"
        )
        return [
            StoredProposal(
                SourceDocument.model_validate_json(document),
                answer,
                base_version,
                RuleProposal.model_validate_json(by_ai),
                RuleProposal.model_validate_json(proposal),
                *rest,
            )
            for document, answer, base_version, by_ai, proposal, *rest in rows
        ]

    def add(self, p: StoredProposal) -> None:
        with self._conn:
            self._conn.execute(
                "INSERT INTO proposals (proposal_id, document, answer, base_version, by_ai, proposal) "
                "VALUES (?, ?, ?, ?, ?, ?)",
                (
                    p.proposal.proposal_id,
                    p.document.model_dump_json(),
                    p.answer,
                    p.base_version,
                    p.by_ai.model_dump_json(),
                    p.proposal.model_dump_json(),
                ),
            )

    def edit(self, proposal: RuleProposal) -> None:
        with self._conn:
            self._conn.execute(
                "UPDATE proposals SET proposal = ?, revision = revision + 1 WHERE proposal_id = ?",
                (proposal.model_dump_json(), proposal.proposal_id),
            )

    def decide(self, proposal: RuleProposal, new_version: int | None, shown: str) -> None:
        with self._conn:
            self._conn.execute(
                "UPDATE proposals SET proposal = ?, new_version = ?, shown = ? WHERE proposal_id = ?",
                (proposal.model_dump_json(), new_version, shown, proposal.proposal_id),
            )

    def approved_count(self) -> int:
        """Also says which folder holds the rules in use, so saving a decision is what switches them."""
        return sum(p.status == ProposalStatus.APPROVED for p in self.all())
