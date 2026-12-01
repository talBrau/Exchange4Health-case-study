"""Payer rules and where they come from. Rule types live in the engine, not here."""

from datetime import date
from enum import StrEnum
from typing import Any

from pydantic import model_validator

from claimcheck.domain.base import Entity
from claimcheck.domain.records import DenialCode


class DocumentKind(StrEnum):
    MANUAL = "manual"
    BULLETIN = "bulletin"


class SourceDocument(Entity):
    """A payer manual or bulletin."""

    document_id: str
    kind: DocumentKind
    payer_id: str
    title: str
    text: str


class RuleSource(Entity):
    """Why a rule exists: an exact quote from a document, or the past claims that show it."""

    document_id: str | None = None
    quote: str | None = None
    supporting_claim_ids: list[str] = []
    remark: str | None = None
    """What the payer wrote on those denials. Not a quote: the document itself was not read."""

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
    effective_from: date | None = None
    effective_to: date | None = None
    source: RuleSource

    def active_on(self, day: date) -> bool:
        """Both ends included. No start: in force since always (manuals give none). No end: still in force."""
        return (self.effective_from is None or self.effective_from <= day) and (
            self.effective_to is None or day <= self.effective_to
        )


class RuleSet(Entity):
    payer_id: str
    version: int
    priority: list[DenialCode]
    """Which code the payer reports when a claim breaks several rules: the first of these that applies."""
    rules: list[Rule]

    def active_on(self, day: date) -> list[Rule]:
        return [rule for rule in self.rules if rule.active_on(day)]


class ProposalStatus(StrEnum):
    PENDING = "pending"
    APPROVED = "approved"
    REJECTED = "rejected"


class ProposalResult(StrEnum):
    RULE_CHANGE = "rule_change"
    NO_CHANGE = "no_change"
    NEW_TYPE_NEEDED = "new_type_needed"
    """No rule type fits: a developer has to write one."""


class RuleEnd(Entity):
    """An existing rule the document ends, and its new last day (included)."""

    rule_id: str
    effective_to: date
    quote: str
    """The text in the document that ends it."""


class RuleProposal(Entity):
    """What the AI read in a document, waiting for a person."""

    proposal_id: str
    payer_id: str
    document_id: str
    result: ProposalResult
    adds: list[Rule] = []
    ends: list[RuleEnd] = []
    message: str | None = None
    """Why a new rule type is needed. Also on a rule_change, for the part of the document that fits no type."""
    status: ProposalStatus = ProposalStatus.PENDING

    @model_validator(mode="after")
    def _result_matches_changes(self) -> "RuleProposal":
        changes = bool(self.adds or self.ends)
        if (self.result == ProposalResult.RULE_CHANGE) != changes:
            raise ValueError("a rule_change must add or end a rule; no_change and new_type_needed must not")
        if self.result == ProposalResult.NEW_TYPE_NEEDED and not self.message:
            raise ValueError("new_type_needed needs a message")
        return self
