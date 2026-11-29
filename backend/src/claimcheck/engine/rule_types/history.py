"""Rules about the claims submitted before this one."""

from pydantic import Field

from claimcheck.domain import Claim, DenialCode, FrequencyCode
from claimcheck.engine.context import CheckContext
from claimcheck.engine.rule_types.base import Breach, NoSettings, RuleType, Settings
from claimcheck.engine.rule_types.billing import StrictPositive


class DailyMaxSettings(Settings):
    max_units: StrictPositive = Field(description="Units per patient per day, all services combined.")


class DailyMaxUnits(RuleType[DailyMaxSettings]):
    """Denied when the units already paid for the patient that day, plus this claim, exceed the maximum."""

    name = "daily_max_units"
    usual_code = DenialCode.D06
    schema = DailyMaxSettings
    next_step = "Check this claim and the patient's other claims that day against the visits."

    def breach(self, claim: Claim, settings: DailyMaxSettings, ctx: CheckContext) -> Breach | None:
        paid = ctx.ledger.paid_units(claim.payer_id, claim.patient_id, claim.date_of_service)
        if paid + claim.units <= settings.max_units:
            return None
        return Breach(
            f"{paid} units already paid that day. This claim would make {paid + claim.units}, "
            f"above the maximum of {settings.max_units}.",
            f"{claim.units} units",
            "Paid that day",
            f"{paid} of {settings.max_units} units",
        )


class NoDuplicate(RuleType[NoSettings]):
    """Denied when a new claim matches one already submitted, paid or denied: same patient, service, date and payer.

    A correction (frequency code 7) is never a duplicate.
    """

    name = "no_duplicate"
    usual_code = DenialCode.D05
    schema = NoSettings
    next_step = (
        "If this corrects the earlier claim, submit it as a correction (frequency code 7) of that "
        "claim. Otherwise do not submit it."
    )

    def breach(self, claim: Claim, settings: NoSettings, ctx: CheckContext) -> Breach | None:
        earlier = ctx.ledger.earlier_claim(claim)
        if earlier is None or claim.frequency_code == FrequencyCode.CORRECTION:
            return None
        return Breach(
            f"Same patient, service and date as {earlier}, already submitted.",
            f"{claim.service_code} on {claim.date_of_service}",
            "Earlier claim",
            earlier,
        )
