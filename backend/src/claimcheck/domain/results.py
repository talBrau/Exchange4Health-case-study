"""What a check of one claim returns."""

from typing import Literal

from pydantic import model_validator

from claimcheck.domain.base import Entity
from claimcheck.domain.records import ClaimStatus, DenialCode
from claimcheck.domain.rules import Rule


class Evidence(Entity):
    """One comparison behind a finding, e.g. "34 units" / "Visit" / "32 units (483 min)"."""

    claim_value: str
    """What the claim says."""
    label: str
    """The record or rule it is compared with."""
    record_value: str
    """What that record or rule says."""


class Finding(Entity):
    """One rule the claim breaks, with the records that show it."""

    finding_id: str
    """Unique within the claim's result."""
    rule: Rule
    message: str
    """Why the payer would deny it."""
    next_step: str
    """What the biller can do about it. Fixed per rule type; an exact value is a `Suggestion`."""
    evidence: list[Evidence]


class Suggestion(Entity):
    """One field to change on the claim. It may resolve several findings (34 → 32 units clears D09 and D10)."""

    field: Literal["units", "modifier", "auth_id"]
    current: str | None
    """None when the field is empty."""
    proposed: str
    reason: str
    resolves: list[str]
    """finding_ids in the same result."""


class CheckResult(Entity):
    claim_id: str
    findings: list[Finding]
    suggestions: list[Suggestion] = []
    predicted_status: ClaimStatus
    predicted_denial_code: DenialCode | None

    @model_validator(mode="after")
    def _suggestions_name_findings(self) -> "CheckResult":
        ids = [f.finding_id for f in self.findings]
        if len(ids) != len(set(ids)):
            raise ValueError("finding_id must be unique within a result")
        for s in self.suggestions:
            if not s.resolves or not set(s.resolves) <= set(ids):
                raise ValueError(f"suggestion for {s.field} must resolve findings of this result")
        return self
