"""Rules about the EVV visits behind a claim."""

from math import ceil
from typing import Literal

from pydantic import Field

from claimcheck.domain import Claim, DenialCode
from claimcheck.engine.context import CheckContext
from claimcheck.engine.rule_types.base import Breach, Fix, NoSettings, RuleType, Settings

MINUTES_PER_UNIT = 15


class VerifiedVisit(RuleType[NoSettings]):
    """Denied when there is no verified visit for the patient, service and date of service."""

    name = "verified_visit"
    usual_code = DenialCode.D01
    schema = NoSettings
    next_step = "Get the visit verified before submitting. A pending or rejected visit does not count."

    def breach(self, claim: Claim, settings: NoSettings, ctx: CheckContext) -> Breach | None:
        if ctx.verified_visits:
            return None
        found = ", ".join(f"{v.visit_id} {v.verification_status}" for v in ctx.visits) or "none"
        return Breach("No verified visit on the date of service.", f"{claim.date_of_service}", "Visits", found)


class UnitsSettings(Settings):
    rounding: Literal["8_minute", "whole_units"] = Field(
        description="`whole_units`: only complete 15-minute units count. "
        "`8_minute`: after the last full unit, 8 or more leftover minutes count as one more unit."
    )


class UnitsWithinVerifiedTime(RuleType[UnitsSettings]):
    """Denied when the units exceed the verified time that day, all verified visits added together and then rounded.

    Not checked when there is no verified visit.
    """

    name = "units_within_verified_time"
    usual_code = DenialCode.D09
    schema = UnitsSettings
    next_step = (
        "Check the visit record and how its minutes were rounded to units. If the visit is wrong or "
        "incomplete, have it corrected and verified before submitting."
    )

    def supported_units(self, minutes: int, settings: UnitsSettings) -> int:
        units, leftover = divmod(minutes, MINUTES_PER_UNIT)
        return units + 1 if settings.rounding == "8_minute" and leftover >= 8 else units

    def breach(self, claim: Claim, settings: UnitsSettings, ctx: CheckContext) -> Breach | None:
        supported = self.supported_units(ctx.verified_minutes, settings)
        if not ctx.verified_visits or claim.units <= supported:
            return None
        return Breach(
            f"Claim has {claim.units} units. Verified visits support {supported}.",
            f"{claim.units} units",
            "Visit" if len(ctx.verified_visits) == 1 else "Visits",
            f"{supported} units ({ctx.verified_minutes} min)",
        )

    def fix(self, claim: Claim, settings: UnitsSettings, ctx: CheckContext) -> Fix | None:
        """Only a rounding mistake: the minutes rounded up where the payer does not count the leftover ones.
        Anything else over may be a wrong visit, and an unverified visit may be the missing time."""
        supported = self.supported_units(ctx.verified_minutes, settings)
        rounded_up = ceil(ctx.verified_minutes / MINUTES_PER_UNIT)
        all_verified = len(ctx.verified_visits) == len(ctx.visits)
        if claim.units != rounded_up or not all_verified or supported == 0:
            return None
        leftover = ctx.verified_minutes % MINUTES_PER_UNIT
        return Fix(
            "units",
            supported,
            f"{_count(ctx.verified_minutes, 'minute')} is {_count(supported, 'full unit')} and "
            f"{_count(leftover, 'minute')} left over, which this payer does not count. "
            "If the visit time is wrong, correct the visit instead.",
        )


def _count(n: int, noun: str) -> str:
    return f"{n} {noun}" if n == 1 else f"{n} {noun}s"
