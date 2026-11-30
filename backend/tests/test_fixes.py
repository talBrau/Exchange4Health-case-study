"""Fixes correct paperwork (D04, D07, D08, and D09 for rounding only). They never fit a claim to a limit."""

from datetime import datetime
from decimal import Decimal

import pytest

from claimcheck.domain import Authorization, CheckResult, Claim, Rule, Suggestion, Visit
from claimcheck.engine.checker import Checker
from claimcheck.engine.context import Records
from claimcheck.engine.ledger import Ledger
from claimcheck.engine.rule_types import RULE_TYPES
from claimcheck.fixes import apply_change
from tests.conftest import Pack
from tests.factories import auth, claim, rule, rule_set, visit

D07, D08, D02 = rule("auth_present"), rule("auth_matches"), rule("auth_units_remaining")
D04 = rule("modifier_required", service="T1019", modifier="U2", when="always")
D09 = rule("units_within_verified_time", rounding="whole_units")


def result(c: Claim, *rules: Rule, visits: list[Visit] = [], auths: list[Authorization] = []) -> CheckResult:
    return Checker(Records(visits, auths), [rule_set(*rules)]).check_all([c], {})[c.claim_id]


def only(r: CheckResult) -> Suggestion:
    assert len(r.suggestions) == 1
    return r.suggestions[0]


@pytest.mark.parametrize("modifier", [None, "U1"])
def test_d04_suggests_the_required_modifier(modifier: str | None) -> None:
    s = only(result(claim(modifier=modifier), D04))
    assert (s.field, s.current, s.proposed) == ("modifier", modifier, "U2")


@pytest.mark.parametrize("auth_id", [None, "A9"])
def test_missing_or_wrong_auth_suggests_the_one_that_fits(auth_id: str | None) -> None:
    s = only(result(claim(auth_id=auth_id), D07, D08, auths=[auth()]))
    assert (s.field, s.current, s.proposed) == ("auth_id", auth_id, "A1")


@pytest.mark.parametrize("auths", [[], [auth("A1"), auth("A2")]])
def test_no_auth_suggestion_unless_exactly_one_fits(auths: list[Authorization]) -> None:
    for auth_id in (None, "A9"):
        r = result(claim(auth_id=auth_id), D07, D08, auths=auths)
        assert r.findings and not r.suggestions


def test_a_fix_that_breaks_another_rule_is_not_offered() -> None:
    r = result(claim(auth_id=None), D07, D02, auths=[auth(units_authorized=4)])
    assert [f.rule.denial_code for f in r.findings] == ["D07"] and not r.suggestions


ROUNDING = {r: rule("units_within_verified_time", rounding=r) for r in ("whole_units", "8_minute")}


@pytest.mark.parametrize(
    ("rounding", "minutes", "units", "proposed"),
    [
        ("whole_units", 121, 9, "8"),
        ("whole_units", 134, 9, "8"),
        ("8_minute", 121, 9, "8"),
        ("8_minute", 127, 9, "8"),  # 7 left over: not counted
        ("whole_units", 127, 9, "8"),
        ("whole_units", 128, 9, "8"),  # 8 left over: whole units do not count them
        ("8_minute", 128, 9, None),  # the 8-minute rule does: no finding
        ("8_minute", 128, 10, None),  # more than rounded up
        ("whole_units", 120, 9, None),  # nothing left over: not rounding
        ("whole_units", 127, 10, None),
        ("whole_units", 14, 1, None),  # supports no unit at all
    ],
)
def test_d09_value_for_a_rounding_mistake_only(rounding: str, minutes: int, units: int, proposed: str | None) -> None:
    r = result(claim(units=units), ROUNDING[rounding], visits=[visit(minutes)])
    assert [s.proposed for s in r.suggestions] == ([proposed] if proposed else [])
    assert bool(r.findings) == ((rounding, minutes, units) != ("8_minute", 128, 9))


@pytest.mark.parametrize(
    ("rounding", "minutes", "text"),
    [
        ("whole_units", 138, "138 minutes is 9 full units and 3 minutes left over, which this payer does not count."),
        ("8_minute", 142, "142 minutes is 9 full units and 7 minutes left over, which this payer does not count."),
        ("whole_units", 16, "16 minutes is 1 full unit and 1 minute left over, which this payer does not count."),
    ],
)
def test_the_reason_shows_the_calculation_and_the_condition(rounding: str, minutes: int, text: str) -> None:
    s = only(result(claim(units=minutes // 15 + 1), ROUNDING[rounding], visits=[visit(minutes)]))
    assert s.reason == f"{text} If the visit time is wrong, correct the visit instead."


def test_two_visits_are_added_before_rounding() -> None:
    # 64 + 63 = 127: rounded up together 9, separately 10.
    two = [visit(64), visit(63, datetime(2026, 7, 10, 15))]
    assert only(result(claim(units=9), D09, visits=two)).proposed == "8"
    assert not result(claim(units=10), D09, visits=two).suggestions


@pytest.mark.parametrize("status", ["manual_edit_pending", "rejected"])
def test_no_units_value_while_a_visit_that_day_is_not_verified(status: str) -> None:
    visits = [visit(127), visit(30, datetime(2026, 7, 10, 15), verification_status=status)]
    r = result(claim(units=9), D09, visits=visits)
    assert r.findings and not r.suggestions


def test_no_units_value_that_breaks_another_rule() -> None:
    # 8 billed, 7 supported: 7 is not whole hours.
    r = result(claim(units=8), D09, rule("units_multiple_of", multiple=4), visits=[visit(110)])
    assert [f.rule.denial_code for f in r.findings] == ["D09"] and not r.suggestions


def test_a_units_value_may_clear_d10_too() -> None:
    r = result(claim(units=9), D09, rule("units_multiple_of", multiple=4), visits=[visit(122)])
    assert only(r).resolves == [f.finding_id for f in r.findings] and len(r.findings) == 2


def test_new_units_change_the_billed_amount_at_the_same_rate() -> None:
    fixed = apply_change(claim(units=8), "units", "6")
    assert (fixed.units, fixed.billed_amount) == (6, Decimal("36.60"))
    assert apply_change(claim(), "modifier", "U2").billed_amount == Decimal("48.80")


def test_a_fix_names_only_what_it_resolves() -> None:
    r = result(claim(units=9, auth_id=None), D09, D07, visits=[visit(120)], auths=[auth()])
    assert [f.rule.denial_code for f in r.findings] == ["D09", "D07"]
    assert only(r).resolves == ["C1-auth_present"]


def test_two_problems_two_suggestions() -> None:
    r = result(claim(auth_id=None), D04, D07, auths=[auth()])
    assert [s.field for s in r.suggestions] == ["modifier", "auth_id"]


@pytest.mark.parametrize(
    "r",
    [
        rule("verified_visit"),
        D02,
        rule("filing_limit", days=1),
        rule("daily_max_units", max_units=8),
        D09,
        rule("units_multiple_of", multiple=4),
    ],
)
def test_never_a_suggestion_for_these_codes(r: Rule) -> None:
    visits = [] if r.type == "verified_visit" else [visit(120)]
    found = result(claim(units=9), r, visits=visits, auths=[auth(units_authorized=8)])
    assert found.findings and not found.suggestions


def test_c020537_gets_the_authorization_and_the_rounding(pack: Pack) -> None:
    r = pack.results["C020537"]
    assert [f.rule.denial_code for f in r.findings] == ["D09", "D07", "D10"]
    assert [(s.field, s.proposed) for s in r.suggestions] == [("units", "8"), ("auth_id", "AUTH12126")]


def test_every_problem_says_what_to_do() -> None:
    assert all(t.next_step for t in RULE_TYPES.values())


def test_c019757_shows_both_problems_with_evidence_and_no_suggestion(pack: Pack) -> None:
    r = pack.results["C019757"]
    assert [f.rule.denial_code for f in r.findings] == ["D09", "D10"]
    assert r.findings[0].evidence[0].record_value == "32 units (483 min)"
    assert not r.suggestions


def test_every_suggestion_on_the_real_claims_does_what_it_says(pack: Pack) -> None:
    open_claims = [c for c in pack.claims if c.claim_id not in pack.outcomes]
    edited: dict[str, Claim] = {}
    records = Records(pack.visits, pack.authorizations)
    for c in open_claims:
        for s in pack.results[c.claim_id].suggestions:
            if s.field == "units":
                minutes = records.context(c, Ledger()).verified_minutes
                assert c.units == -(-minutes // 15)
            edited[c.claim_id] = apply_change(edited.get(c.claim_id, c), s.field, s.proposed)
    assert edited
    after = pack.checker().check_open([edited.get(c.claim_id, c) for c in pack.claims], pack.outcomes)
    for claim_id in edited:
        resolved = {f for s in pack.results[claim_id].suggestions for f in s.resolves}
        assert not resolved & {f.finding_id for f in after[claim_id].findings}
