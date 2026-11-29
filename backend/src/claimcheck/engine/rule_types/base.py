"""What every rule type is made of."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from typing import ClassVar, Literal

from pydantic import BaseModel, ConfigDict

from claimcheck.domain import Claim, DenialCode, Evidence, Finding, Rule
from claimcheck.engine.context import CheckContext


class Settings(BaseModel):
    """Base of every settings schema: an unknown setting is an error."""

    model_config = ConfigDict(frozen=True, extra="forbid")


class NoSettings(Settings):
    pass


@dataclass(frozen=True)
class Breach:
    """How the claim breaks the rule."""

    message: str
    claim_value: str
    label: str
    record_value: str


@dataclass(frozen=True)
class Fix:
    """The one value a field can have. Paperwork only: it never fits a claim to a limit or changes the facts
    of the care. Units only to correct how the verified minutes were rounded; the minutes stay the same."""

    field: Literal["units", "modifier", "auth_id"]
    value: int | str
    reason: str


class RuleType[S: Settings](ABC):
    """One kind of rule. The class docstring says when a claim is denied; it is shown to the AI reader.

    A subclass is stateless: it reads the claim, the rule's settings and the context, nothing else.
    """

    name: ClassVar[str]
    usual_code: ClassVar[DenialCode]
    schema: type[S]
    next_step: ClassVar[str]
    """What the biller can do. Never to fit the claim to a limit."""

    def settings(self, rule: Rule) -> S:
        return self.schema.model_validate(rule.settings)

    def check(self, claim: Claim, rule: Rule, ctx: CheckContext) -> Finding | None:
        breach = self.breach(claim, self.settings(rule), ctx)
        if breach is None:
            return None
        evidence = Evidence(claim_value=breach.claim_value, label=breach.label, record_value=breach.record_value)
        return Finding(
            finding_id=f"{claim.claim_id}-{rule.rule_id}",
            rule=rule,
            message=breach.message,
            next_step=self.next_step,
            evidence=[evidence],
        )

    @abstractmethod
    def breach(self, claim: Claim, settings: S, ctx: CheckContext) -> Breach | None:
        """None when the claim passes."""

    def fix(self, claim: Claim, settings: S, ctx: CheckContext) -> Fix | None:
        """For a claim that breaks the rule. None when the records do not show exactly one answer."""
        return None

    def overlaps(self, a: S, b: S) -> bool:
        """Can one claim fall under two rules with these settings? Then they conflict if active on the same date."""
        return True
