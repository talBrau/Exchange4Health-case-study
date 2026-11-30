"""Rules about the prior authorization a claim quotes."""

from claimcheck.domain import Claim, DenialCode
from claimcheck.engine.context import CheckContext
from claimcheck.engine.rule_types.base import Breach, Fix, NoSettings, RuleType


def only_covering_authorization(ctx: CheckContext) -> Fix | None:
    if len(ctx.covering_authorizations) != 1:
        return None
    only = ctx.covering_authorizations[0]
    return Fix("auth_id", only.auth_id, "The only authorization for this payer, patient, service and date.")


class AuthPresent(RuleType[NoSettings]):
    """Denied when the claim has no authorization number."""

    name = "auth_present"
    usual_code = DenialCode.D07
    schema = NoSettings
    next_step = "Add the authorization number that covers this patient, service and date."

    def breach(self, claim: Claim, settings: NoSettings, ctx: CheckContext) -> Breach | None:
        if claim.auth_id is not None:
            return None
        found = ", ".join(a.auth_id for a in ctx.covering_authorizations) or "none"
        return Breach("Authorization number is missing.", "empty", "Matching authorization", found)

    def fix(self, claim: Claim, settings: NoSettings, ctx: CheckContext) -> Fix | None:
        return only_covering_authorization(ctx)


class AuthMatches(RuleType[NoSettings]):
    """Denied when the authorization quoted is unknown, or is for another payer, patient, service or period.

    Start and end dates are included. Not checked when the authorization number is missing.
    """

    name = "auth_matches"
    usual_code = DenialCode.D08
    schema = NoSettings
    next_step = (
        "Quote the authorization that covers this patient, service and date. If there is none, "
        "request one."
    )

    def breach(self, claim: Claim, settings: NoSettings, ctx: CheckContext) -> Breach | None:
        auth = ctx.authorization
        if claim.auth_id is None or (auth is not None and auth.covers(claim)):
            return None
        if auth is None:
            return Breach(f"Authorization {claim.auth_id} is not on file.", claim.auth_id, "Authorizations", "not found")
        period = f"{auth.start_date} to {auth.end_date}"
        differences = [
            (what, claimed, authorized)
            for what, differs, claimed, authorized in [
                ("payer", auth.payer_id != claim.payer_id, claim.payer_id, auth.payer_id),
                ("patient", auth.patient_id != claim.patient_id, claim.patient_id, auth.patient_id),
                ("service", auth.service_code != claim.service_code, claim.service_code, auth.service_code),
                (
                    "date of service",
                    not auth.start_date <= claim.date_of_service <= auth.end_date,
                    f"{claim.date_of_service}",
                    period,
                ),
            ]
            if differs
        ]
        whats, claimed, authorized = (", ".join(values) for values in zip(*differences))
        return Breach(f"Authorization {claim.auth_id} is for another {whats}.", claimed, claim.auth_id, authorized)

    def fix(self, claim: Claim, settings: NoSettings, ctx: CheckContext) -> Fix | None:
        return only_covering_authorization(ctx)


class AuthUnitsRemaining(RuleType[NoSettings]):
    """Denied when the units exceed what is left on the authorization, after earlier paid claims.

    Not checked when the authorization is missing or does not match the claim.
    """

    name = "auth_units_remaining"
    usual_code = DenialCode.D02
    schema = NoSettings
    next_step = "Request a new authorization from the payer."

    def breach(self, claim: Claim, settings: NoSettings, ctx: CheckContext) -> Breach | None:
        auth = ctx.authorization
        if auth is None or not auth.covers(claim):
            return None
        left = auth.units_authorized - ctx.ledger.units_used(auth.auth_id)
        if claim.units <= left:
            return None
        return Breach(
            f"Claim has {claim.units} units. The authorization has {left} left, counting earlier claims paid or "
            "expected to be paid.",
            f"{claim.units} units",
            auth.auth_id,
            f"{left} of {auth.units_authorized} units left",
        )
