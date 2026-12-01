"""Rules decided by the claim's own fields and the payer's settings."""

from datetime import date, timedelta
from typing import Annotated, Literal

from pydantic import Field

from claimcheck.domain import Claim, DenialCode, ServiceCode
from claimcheck.engine.context import CheckContext
from claimcheck.engine.rule_types.base import Breach, Fix, RuleType, Settings

StrictPositive = Annotated[int, Field(strict=True, gt=0)]

UNITS_PER_DAY = 96
"""24 hours of 15-minute units: no limit above it makes sense."""


class FilingLimitSettings(Settings):
    days: StrictPositive = Field(
        le=3650, description="Calendar days after the date of service. The last day is on time."
    )


class FilingLimit(RuleType[FilingLimitSettings]):
    """Denied when the claim is submitted more than this many calendar days after the date of service."""

    name = "filing_limit"
    usual_code = DenialCode.D03
    schema = FilingLimitSettings
    next_step = "The deadline has passed. Nothing on the claim can fix this."

    def breach(self, claim: Claim, settings: FilingLimitSettings, ctx: CheckContext) -> Breach | None:
        last_day = claim.date_of_service + timedelta(days=settings.days)
        if claim.submitted_date <= last_day:
            return None
        late = (claim.submitted_date - last_day).days
        return Breach(
            f"Submitted {late} day{'s' if late > 1 else ''} after the {settings.days}-day filing limit.",
            f"submitted {claim.submitted_date}",
            "Last filing day",
            f"{last_day}",
        )


class ModifierSettings(Settings):
    service: ServiceCode = Field(description="The service code the modifier applies to.")
    modifier: str = Field(pattern=r"^[A-Z0-9]{2}$", description="Two characters, upper case, e.g. `A1`.")
    when: Literal["always", "weekday", "weekend"] = Field(
        description="Which dates of service: `weekend` is Saturday and Sunday."
    )

    def applies_to(self, day: date) -> bool:
        return self.when == "always" or (self.when == "weekend") == (day.weekday() >= 5)


class ModifierRequired(RuleType[ModifierSettings]):
    """Denied when a claim for the service, on such a day, has no modifier or a different one."""

    name = "modifier_required"
    usual_code = DenialCode.D04
    schema = ModifierSettings
    next_step = "Use the modifier the payer requires."

    def breach(self, claim: Claim, settings: ModifierSettings, ctx: CheckContext) -> Breach | None:
        if claim.service_code != settings.service or not settings.applies_to(claim.date_of_service):
            return None
        if claim.modifier == settings.modifier:
            return None
        day = f"{claim.date_of_service:%A}"
        return Breach(
            f"{settings.service} on a {day} needs modifier {settings.modifier}.",
            claim.modifier or "empty",
            "Required modifier",
            settings.modifier,
        )

    def fix(self, claim: Claim, settings: ModifierSettings, ctx: CheckContext) -> Fix | None:
        return Fix("modifier", settings.modifier, "The modifier the rule requires.")

    def overlaps(self, a: ModifierSettings, b: ModifierSettings) -> bool:
        return a.service == b.service and ("always" in (a.when, b.when) or a.when == b.when)


class UnitsMultipleOfSettings(Settings):
    multiple: StrictPositive = Field(le=UNITS_PER_DAY, description="In 15-minute units: half hours is 2.")


class UnitsMultipleOf(RuleType[UnitsMultipleOfSettings]):
    """Denied when the units are not a multiple of this number."""

    name = "units_multiple_of"
    usual_code = DenialCode.D10
    schema = UnitsMultipleOfSettings
    next_step = "The payer pays in fixed increments. Check the visit record and the contract."

    def breach(self, claim: Claim, settings: UnitsMultipleOfSettings, ctx: CheckContext) -> Breach | None:
        if claim.units % settings.multiple == 0:
            return None
        return Breach(
            f"Units must be a multiple of {settings.multiple}.",
            f"{claim.units} units",
            "Billing increment",
            f"{settings.multiple} units",
        )
