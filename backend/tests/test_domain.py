from datetime import date, datetime
from decimal import Decimal

import pytest
from pydantic import ValidationError

from claimcheck.domain import (
    Authorization,
    Claim,
    DenialCode,
    FrequencyCode,
    Outcome,
    Rule,
    RuleSet,
    RuleSource,
    ServiceCode,
    VerificationStatus,
    Visit,
)


def make_claim(**changes: object) -> Claim:
    values: dict[str, object] = dict(
        claim_id="C1",
        agency_id="AG001",
        payer_id="PY01",
        patient_id="PT0001",
        service_code=ServiceCode.PERSONAL_CARE,
        date_of_service=date(2026, 7, 10),
        submitted_date=date(2026, 7, 20),
        units=8,
        auth_id="AUTH1",
        modifier=None,
        frequency_code=FrequencyCode.NEW,
        original_claim_id=None,
        billed_amount=Decimal("48.8"),
    )
    return Claim.model_validate(values | changes)


AUTH = Authorization(
    auth_id="AUTH1",
    payer_id="PY01",
    patient_id="PT0001",
    service_code=ServiceCode.PERSONAL_CARE,
    start_date=date(2026, 7, 1),
    end_date=date(2026, 7, 31),
    units_authorized=100,
)


@pytest.mark.parametrize("day", [date(2026, 7, 1), date(2026, 7, 15), date(2026, 7, 31)])
def test_authorization_covers_start_and_end_dates(day: date) -> None:
    assert AUTH.covers(make_claim(date_of_service=day))


@pytest.mark.parametrize("day", [date(2026, 6, 30), date(2026, 8, 1)])
def test_authorization_does_not_cover_outside_dates(day: date) -> None:
    assert not AUTH.covers(make_claim(date_of_service=day))


@pytest.mark.parametrize(
    "change",
    [{"payer_id": "PY02"}, {"patient_id": "PT0002"}, {"service_code": ServiceCode.RESPITE}],
)
def test_authorization_needs_same_payer_patient_and_service(change: dict[str, object]) -> None:
    assert not AUTH.covers(make_claim(**change))


def make_visit(clock_in: datetime, clock_out: datetime) -> Visit:
    return Visit(
        visit_id="V1",
        caregiver_id="CG1",
        patient_id="PT0001",
        service_code=ServiceCode.PERSONAL_CARE,
        clock_in=clock_in,
        clock_out=clock_out,
        verification_status=VerificationStatus.VERIFIED,
    )


def test_visit_minutes() -> None:
    assert make_visit(datetime(2026, 7, 1, 8, 10), datetime(2026, 7, 1, 12, 34)).minutes() == 264


def test_visit_past_midnight_belongs_to_clock_in_date() -> None:
    visit = make_visit(datetime(2026, 6, 29, 21, 10), datetime(2026, 6, 30, 4, 15))
    assert visit.minutes() == 425
    assert visit.service_date == date(2026, 6, 29)


def test_visit_cannot_end_before_it_starts() -> None:
    with pytest.raises(ValidationError):
        make_visit(datetime(2026, 7, 1, 12, 0), datetime(2026, 7, 1, 8, 0))


def make_rule(rule_id: str, start: date, end: date | None) -> Rule:
    return Rule(
        rule_id=rule_id,
        type="filing_limit",
        settings={"days": 30},
        denial_code=DenialCode.D03,
        effective_from=start,
        effective_to=end,
        source=RuleSource(document_id="manual", quote="within 30 days"),
    )


def test_rule_set_active_on_includes_both_ends() -> None:
    old = make_rule("old", date(2026, 1, 1), date(2026, 7, 31))
    new = make_rule("new", date(2026, 8, 1), None)
    rules = RuleSet(payer_id="PY01", version=1, rules=[old, new])
    assert rules.active_on(date(2025, 12, 31)) == []
    assert rules.active_on(date(2026, 7, 31)) == [old]
    assert rules.active_on(date(2026, 8, 1)) == [new]
    assert rules.active_on(date(2030, 1, 1)) == [new]


def test_rule_source_needs_quote_or_claims() -> None:
    assert RuleSource(supporting_claim_ids=["C1"])
    with pytest.raises(ValidationError):
        RuleSource(document_id="manual")


def test_claim_carries_no_outcome_fields() -> None:
    outcome_fields = set(Outcome.model_fields) - {"claim_id"}
    assert outcome_fields == {"status", "paid_amount", "denial_code", "remark"}
    assert not outcome_fields & set(Claim.model_fields)
    with pytest.raises(ValidationError):
        make_claim(status="paid")
