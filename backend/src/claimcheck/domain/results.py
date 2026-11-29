"""What a check of one claim returns."""

from typing import Literal

from claimcheck.domain.base import Entity
from claimcheck.domain.records import ClaimStatus, DenialCode
from claimcheck.domain.rules import Rule


class Suggestion(Entity):
    """One field to change on the claim. The same suggestion may resolve several findings."""

    field: Literal["units", "modifier", "auth_id"]
    value: str
    reason: str


class Finding(Entity):
    """One rule the claim breaks, with the records that show it."""

    rule: Rule
    message: str
    evidence: list[str]
    suggestion: Suggestion | None = None


class CheckResult(Entity):
    claim_id: str
    findings: list[Finding]
    predicted_status: ClaimStatus
    predicted_denial_code: DenialCode | None
