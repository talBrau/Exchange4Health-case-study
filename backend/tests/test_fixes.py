from decimal import Decimal

import pytest

from claimcheck.domain import Authorization, Claim, CheckResult, Rule, Suggestion, Visit
from claimcheck.engine.checker import Checker
from claimcheck.engine.context import Records
from claimcheck.fixes import apply_change
from tests.conftest import Pack
from tests.factories import auth, claim, rule, rule_set, visit

D09 = rule("units_within_verified_time", rounding="whole_units")
D10 = rule("units_multiple_of", multiple=4)
D07, D08, D02 = rule("auth_present"), rule("auth_matches"), rule("auth_units_remaining")
D04 = rule("modifier_required", service="T1019", modifier="U2", when="always")


def result(c: Claim, *rules: Rule, visits: list[Visit] = [], auths: list[Authorization] = []) -> CheckResult:
    return Checker(Records(visits, auths), [rule_set(*rules)]).check_all([c], {})[c.claim_id]


def only(r: CheckResult) -> Suggestion:
    assert len(r.suggestions) == 1
    return r.suggestions[0]


def test_d04_suggests_the_required_modifier() -> None:
    s = only(result(claim(modifier="U1"), D04))
    assert (s.field, s.current, s.proposed) == ("modifier", "U1", "U2")
    assert only(result(claim(), D04)).current is None


@pytest.mark.parametrize("auth_id", [None, "A9"])
def test_missing_or_wrong_auth_suggests_the_one_that_fits(auth_id: str | None) -> None:
    s = only(result(claim(auth_id=auth_id), D07, D08, auths=[auth()]))
    assert (s.field, s.current, s.proposed) == ("auth_id", auth_id, "A1")


@pytest.mark.parametrize("auths", [[], [auth("A1"), auth("A2")]])
def test_no_auth_suggestion_unless_exactly_one_fits(auths: list[Authorization]) -> None:
    r = result(claim(auth_id=None), D07, D08, auths=auths)
    assert r.findings and not r.suggestions


def test_d09_suggests_the_units_the_visits_support() -> None:
    s = only(result(claim(units=9), D09, visits=[visit(120)]))
    assert (s.field, s.current, s.proposed) == ("units", "9", "8")


def test_no_units_suggestion_when_the_visit_supports_none() -> None:
    r = result(claim(units=1), D09, visits=[visit(14)])
    assert r.findings and not r.suggestions


def test_a_fix_that_breaks_another_rule_is_not_offered() -> None:
    # 8 units → 7 would clear D09 but break D10.
    r = result(claim(units=8), D09, D10, visits=[visit(105)])
    assert [f.rule.denial_code for f in r.findings] == ["D09"] and not r.suggestions
    # The only matching authorization has too few units left.
    r = result(claim(auth_id=None), D07, D02, auths=[auth(units_authorized=4)])
    assert [f.rule.denial_code for f in r.findings] == ["D07"] and not r.suggestions


def test_a_fix_names_only_what_it_really_resolves() -> None:
    # 10 → 9 clears D09. 9 is still not whole hours.
    r = result(claim(units=10), D09, D10, visits=[visit(135)])
    assert only(r).resolves == ["C1-units_within_verified_time"]


def test_two_problems_two_suggestions() -> None:
    r = result(claim(units=10, auth_id=None), D09, D07, visits=[visit(120)], auths=[auth()])
    assert {s.field for s in r.suggestions} == {"units", "auth_id"}


def test_two_different_answers_for_a_field_give_no_suggestion() -> None:
    other = rule("units_within_verified_time", rule_id="other", rounding="8_minute")
    r = result(claim(units=10), D09, other, visits=[visit(128)])
    assert len(r.findings) == 2 and not r.suggestions


@pytest.mark.parametrize(
    ("rules", "visits"),
    [
        ([rule("verified_visit")], []),
        ([D02], []),
        ([rule("filing_limit", days=1)], []),
        ([rule("daily_max_units", max_units=8)], []),
        ([D10], []),
    ],
)
def test_never_a_suggestion_for_these_codes(rules: list[Rule], visits: list[Visit]) -> None:
    r = result(claim(units=9), *rules, visits=visits, auths=[auth(units_authorized=8)])
    assert r.findings and not r.suggestions


def test_c019757_one_suggestion_resolves_d09_and_d10(pack: Pack) -> None:
    r = pack.checker().check_open(pack.claims, pack.outcomes)["C019757"]
    assert [f.rule.denial_code for f in r.findings] == ["D09", "D10"]
    s = only(r)
    assert (s.field, s.current, s.proposed) == ("units", "34", "32")
    assert s.resolves == [f.finding_id for f in r.findings]
    assert r.findings[0].evidence[0].record_value == "32 units (483 min)"


def test_applying_every_suggestion_clears_what_it_promises_and_never_fits_a_limit(pack: Pack) -> None:
    checker = pack.checker()
    for c in pack.claims:
        before = pack.results[c.claim_id]
        for s in before.suggestions:
            resolved = {f.rule.denial_code for f in before.findings if f.finding_id in s.resolves}
            assert resolved & {"D04", "D07", "D08", "D09"}
            if s.field == "units":
                assert "D09" in resolved
    c = next(c for c in pack.claims if c.claim_id == "C019757")
    fixed = apply_change(c, "units", "32")
    after = checker.check_open([fixed if x is c else x for x in pack.claims], pack.outcomes)["C019757"]
    assert not after.findings


def test_new_units_change_the_billed_amount_at_the_same_rate() -> None:
    fixed = apply_change(claim(units=8), "units", "6")
    assert (fixed.units, fixed.billed_amount) == (6, Decimal("36.60"))
    assert apply_change(claim(), "modifier", "U2").billed_amount == Decimal("48.80")
