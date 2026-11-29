"""Payer rules and where they come from. Rule types live in the engine, not here."""

from datetime import date
from enum import StrEnum
from typing import Any

from pydantic import model_validator

from claimcheck.domain.base import Entity
from claimcheck.domain.records import DenialCode


class SourceDocument(Entity):
    """A payer manual or bulletin."""

    document_id: str
    payer_id: str
    title: str
    text: str


class RuleSource(Entity):
    """Why a rule exists: an exact quote from a document, or the past claims that show it."""

    document_id: str | None = None
    quote: str | None = None
    supporting_claim_ids: list[str] = []

    @model_validator(mode="after")
    def _has_evidence(self) -> "RuleSource":
        has_quote = self.document_id is not None and self.quote is not None
        if not has_quote and not self.supporting_claim_ids:
            raise ValueError("needs a document and quote, or supporting claim ids")
        return self


class Rule(Entity):
    rule_id: str
    type: str
    settings: dict[str, Any]
    denial_code: DenialCode
    effective_from: date
    effective_to: date | None = None
    source: RuleSource

    def active_on(self, day: date) -> bool:
        """Both ends included; no end means still in force."""
        return self.effective_from <= day and (self.effective_to is None or day <= self.effective_to)


class RuleSet(Entity):
    payer_id: str
    version: int
    rules: list[Rule]

    def active_on(self, day: date) -> list[Rule]:
        return [rule for rule in self.rules if rule.active_on(day)]


class ProposalStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class RuleProposal(Entity):
    """Rules the AI proposed from a document, waiting for a person."""

    proposal_id: str
    payer_id: str
    document_id: str
    rules: list[Rule]
    status: ProposalStatus = ProposalStatus.PENDING
