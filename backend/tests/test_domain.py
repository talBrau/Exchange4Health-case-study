from datetime import date, datetime
from decimal import Decimal

import pytest
from pydantic import ValidationError

from claimcheck.domain import (
    Authorization,
    CheckResult,
    Claim,
    ClaimStatus,
    DenialCode,
    DocumentKind,
    Evidence,
    Finding,
    FrequencyCode,
    Outcome,
    ProposalResult,
    Rule,
    RuleEnd,
    RuleProposal,
    RuleSet,
    RuleSource,
    ServiceCode,
    SourceDocument,
    Suggestion,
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


def make_rule(rule_id: str, start: date | None, end: date | None) -> Rule:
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
    rules = RuleSet(payer_id="PY01", version=1, priority=[DenialCode.D03], rules=[old, new])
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


def test_rule_without_start_date_is_active_until_its_end() -> None:
    rule = make_rule("manual", None, date(2026, 7, 31))
    assert rule.active_on(date(2000, 1, 1))
    assert rule.active_on(date(2026, 7, 31))
    assert not rule.active_on(date(2026, 8, 1))


def test_source_document_has_a_kind() -> None:
    doc = SourceDocument(document_id="d1", kind=DocumentKind.BULLETIN, payer_id="PY01", title="Bulletin", text="...")
    assert doc.kind == "bulletin"
    with pytest.raises(ValidationError):
        SourceDocument.model_validate({"document_id": "d1", "kind": "memo", "payer_id": "PY01", "title": "", "text": ""})


def make_finding(finding_id: str, code: DenialCode) -> Finding:
    return Finding(
        finding_id=finding_id,
        rule=make_rule(finding_id, None, None).model_copy(update={"denial_code": code}),
        message="units exceed verified time",
        next_step="check the visit record",
        evidence=[Evidence(claim_value="34 units", label="Visit", record_value="32 units (483 min)")],
    )


def test_one_suggestion_resolves_several_findings() -> None:
    fix = Suggestion(field="units", current="34", proposed="32", reason="verified visits", resolves=["f1", "f2"])
    result = CheckResult(
        claim_id="C019757",
        findings=[make_finding("f1", DenialCode.D09), make_finding("f2", DenialCode.D10)],
        suggestions=[fix],
        predicted_status=ClaimStatus.DENIED,
        predicted_denial_code=DenialCode.D10,
    )
    assert result.suggestions[0].resolves == ["f1", "f2"]
    assert result.findings[0].evidence[0].record_value == "32 units (483 min)"
    assert Suggestion(field="modifier", current=None, proposed="U2", reason="rule", resolves=["f1"]).current is None


@pytest.mark.parametrize(
    ("finding_ids", "resolves"),
    [(["f1", "f1"], ["f1"]), (["f1"], ["f9"]), (["f1"], [])],
)
def test_check_result_needs_unique_findings_that_suggestions_name(
    finding_ids: list[str], resolves: list[str]
) -> None:
    with pytest.raises(ValidationError):
        CheckResult(
            claim_id="C1",
            findings=[make_finding(i, DenialCode.D09) for i in finding_ids],
            suggestions=[Suggestion(field="units", current="34", proposed="32", reason="", resolves=resolves)],
            predicted_status=ClaimStatus.DENIED,
            predicted_denial_code=DenialCode.D09,
        )


def make_proposal(result: ProposalResult, **changes: object) -> RuleProposal:
    values: dict[str, object] = dict(proposal_id="p1", payer_id="PY01", document_id="d1", result=result)
    return RuleProposal.model_validate(values | changes)


def test_rule_change_proposal_adds_and_ends_rules() -> None:
    proposal = make_proposal(
        ProposalResult.RULE_CHANGE,
        adds=[make_rule("new", date(2026, 8, 1), None)],
        ends=[RuleEnd(rule_id="old", effective_to=date(2026, 7, 31), quote="text")],
    )
    assert proposal.ends[0].effective_to == date(2026, 7, 31)
    assert make_proposal(ProposalResult.NO_CHANGE).adds == []
    assert make_proposal(ProposalResult.NEW_TYPE_NEEDED, message="needs a weekly cap type").message


@pytest.mark.parametrize(
    ("result", "changes"),
    [
        (ProposalResult.RULE_CHANGE, {}),
        (ProposalResult.NO_CHANGE, {"ends": [RuleEnd(rule_id="old", effective_to=date(2026, 7, 31), quote="text")]}),
        (ProposalResult.NEW_TYPE_NEEDED, {"adds": [make_rule("new", None, None)], "message": "x"}),
        (ProposalResult.NEW_TYPE_NEEDED, {}),
    ],
)
def test_proposal_result_must_match_its_changes(result: ProposalResult, changes: dict[str, object]) -> None:
    with pytest.raises(ValidationError):
        make_proposal(result, **changes)
