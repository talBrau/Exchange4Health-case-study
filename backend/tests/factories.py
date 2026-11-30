"""Small entities for tests: pass only what the test is about."""

from datetime import date, datetime, timedelta

from claimcheck.domain import Authorization, Claim, ClaimStatus, DenialCode, Finding, Outcome, Rule, RuleSet, Visit
from claimcheck.engine.context import Records
from claimcheck.engine.ledger import Ledger
from claimcheck.engine.rule_types import RULE_TYPES

DAY = date(2026, 7, 10)  # a Friday


def claim(claim_id: str = "C1", /, **changes: object) -> Claim:
    values: dict[str, object] = dict(
        claim_id=claim_id,
        agency_id="AG1",
        payer_id="PY",
        patient_id="P1",
        service_code="T1019",
        date_of_service=DAY,
        submitted_date=DAY + timedelta(days=5),
        units=8,
        auth_id="A1",
        modifier=None,
        frequency_code="1",
        original_claim_id=None,
        billed_amount="48.80",
    )
    return Claim.model_validate(values | changes)


def visit(minutes: int = 120, start: datetime = datetime(2026, 7, 10, 8), **changes: object) -> Visit:
    values: dict[str, object] = dict(
        visit_id=f"V{start:%d%H%M}",
        caregiver_id="CG1",
        patient_id="P1",
        service_code="T1019",
        clock_in=start,
        clock_out=start + timedelta(minutes=minutes),
        verification_status="verified",
    )
    return Visit.model_validate(values | changes)


def auth(auth_id: str = "A1", /, **changes: object) -> Authorization:
    values: dict[str, object] = dict(
        auth_id=auth_id,
        payer_id="PY",
        patient_id="P1",
        service_code="T1019",
        start_date=date(2026, 7, 1),
        end_date=date(2026, 7, 31),
        units_authorized=100,
    )
    return Authorization.model_validate(values | changes)


def rule(type_: str, **changes: object) -> Rule:
    """A rule of this type. Keywords that are not rule fields are its settings."""
    fields = {k: changes.pop(k) for k in list(changes) if k in Rule.model_fields}
    values: dict[str, object] = dict(
        rule_id=type_,
        type=type_,
        settings=changes,
        denial_code=RULE_TYPES[type_].usual_code if type_ in RULE_TYPES else "D10",
        source={"document_id": "manual", "quote": "text"},
    )
    return Rule.model_validate(values | fields)


def rule_set(*rules: Rule, priority: list[DenialCode] | None = None) -> RuleSet:
    return RuleSet(payer_id="PY", version=1, priority=priority or list(DenialCode), rules=list(rules))


def paid(claim_id: str) -> Outcome:
    return Outcome(
        claim_id=claim_id, status=ClaimStatus.PAID, paid_amount=None, denial_code=None, remark=None
    )


def denied(claim_id: str, code: DenialCode = DenialCode.D99, remark: str | None = None) -> Outcome:
    return Outcome(
        claim_id=claim_id, status=ClaimStatus.DENIED, paid_amount=None, denial_code=code, remark=remark
    )


def check(
    c: Claim, r: Rule, *, visits: list[Visit] = [], auths: list[Authorization] = [], ledger: Ledger | None = None
) -> Finding | None:
    """Runs one rule on one claim, the way the checker does."""
    ctx = Records(visits, auths).context(c, ledger or Ledger())
    return RULE_TYPES[r.type].check(c, r, ctx)
