"""Ledger, order, dates, priority, and that no check sees an outcome."""

import ast
import pickle
import random
from dataclasses import fields
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pytest

import claimcheck
from claimcheck.domain import CheckResult, Claim, ClaimStatus, DenialCode, Finding, Outcome, Rule
from claimcheck.engine import checker as checker_module
from claimcheck.engine.checker import Checker
from claimcheck.engine.context import CheckContext, Records
from claimcheck.engine.rule_types import RuleType
from tests.conftest import Pack
from tests.factories import DAY, auth, claim, denied, paid, rule, rule_set, visit

LATER = DAY + timedelta(days=6)


def run(claims: list[Claim], outcomes: list[Outcome], *rules: Rule, units: int = 100) -> dict[str, CheckResult]:
    checker = Checker(Records([], [auth(units_authorized=units)]), [rule_set(*rules)])
    return checker.check_all(claims, {o.claim_id: o for o in outcomes})


def codes(result: CheckResult) -> list[DenialCode]:
    return [f.rule.denial_code for f in result.findings]


def test_submission_order_decides_who_gets_the_last_units() -> None:
    def pair(first: str, second: str) -> list[Claim]:
        # The one submitted first has the later date of service: submission decides.
        return [
            claim(first, units=8, submitted_date=DAY, date_of_service=DAY),
            claim(second, units=8, submitted_date=LATER, date_of_service=DAY - timedelta(days=1)),
        ]

    result = run(pair("X", "Y"), [], rule("auth_units_remaining"), units=10)
    assert (codes(result["X"]), codes(result["Y"])) == ([], [DenialCode.D02])
    result = run(pair("Y", "X"), [], rule("auth_units_remaining"), units=10)
    assert (codes(result["X"]), codes(result["Y"])) == ([DenialCode.D02], [])


def test_same_submission_day_goes_by_date_of_service_then_claim_id() -> None:
    claims = [
        claim("C3", date_of_service=DAY),
        claim("C2", date_of_service=DAY),
        claim("C9", date_of_service=DAY - timedelta(days=1)),
    ]
    assert [c.claim_id for c in sorted(claims, key=checker_module.submission_order)] == ["C9", "C2", "C3"]


def test_exactly_the_units_left_pass_and_then_none_are_left() -> None:
    claims = [claim(f"C{n}", units=5, date_of_service=DAY + timedelta(days=n)) for n in range(3)]
    result = run(claims, [], rule("auth_units_remaining"), units=10)
    assert [codes(result[c.claim_id]) for c in claims] == [[], [], [DenialCode.D02]]


@pytest.mark.parametrize(("outcome", "expected"), [(paid("C1"), [DenialCode.D02]), (denied("C1"), [])])
def test_only_paid_claims_use_authorization_units(outcome: Outcome, expected: list[DenialCode]) -> None:
    claims = [claim("C1"), claim("C2", submitted_date=LATER)]
    assert codes(run(claims, [outcome], rule("auth_units_remaining"), units=10)["C2"]) == expected


@pytest.mark.parametrize(("outcome", "expected"), [(paid("C1"), [DenialCode.D06]), (denied("C1"), [])])
def test_only_paid_claims_use_the_daily_maximum(outcome: Outcome, expected: list[DenialCode]) -> None:
    claims = [claim("C1", service_code="T1005"), claim("C2", submitted_date=LATER)]
    assert codes(run(claims, [outcome], rule("daily_max_units", max_units=10))["C2"]) == expected


def test_past_claim_counts_with_its_real_outcome_not_our_prediction() -> None:
    # We would deny C1 (late), the payer paid it: its units are used.
    claims = [claim("C1", submitted_date=LATER), claim("C2", submitted_date=LATER, date_of_service=LATER)]
    rules = [rule("filing_limit", days=1), rule("auth_units_remaining")]
    result = run(claims, [paid("C1")], *rules, units=10)
    assert codes(result["C1"]) == [DenialCode.D03]
    assert codes(result["C2"]) == [DenialCode.D02]
    # Open, our prediction counts: denied, so nothing is used.
    assert codes(run(claims, [], *rules, units=10)["C2"]) == []


def test_a_denied_claim_still_makes_a_later_new_one_a_duplicate() -> None:
    claims = [claim("C1"), claim("C2", submitted_date=LATER)]
    assert codes(run(claims, [denied("C1")], rule("no_duplicate"))["C2"]) == [DenialCode.D05]


def test_a_correction_is_not_a_duplicate() -> None:
    correction = claim("C2", submitted_date=LATER, frequency_code="7", original_claim_id="C1")
    assert codes(run([claim("C1"), correction], [denied("C1")], rule("no_duplicate"))["C2"]) == []


def test_a_rule_applies_by_date_of_service_first_and_last_day_included() -> None:
    old = rule("filing_limit", rule_id="old", days=1, effective_to=date(2026, 7, 31))
    new = rule("filing_limit", rule_id="new", days=9, effective_from=date(2026, 8, 1), effective_to=date(2026, 8, 31))
    for day, expected in [
        (date(2026, 7, 31), ["old"]),
        (date(2026, 8, 1), ["new"]),
        (date(2026, 8, 31), ["new"]),
        (date(2026, 9, 1), []),
    ]:
        result = run([claim(date_of_service=day, submitted_date=day + timedelta(days=20))], [], old, new)
        assert [f.rule.rule_id for f in result["C1"].findings] == expected


def test_every_finding_is_returned_and_priority_picks_one_code() -> None:
    rules = [rule("verified_visit"), rule("filing_limit", days=1), rule("units_multiple_of", multiple=3)]
    for first in (DenialCode.D01, DenialCode.D03, DenialCode.D10):
        priority = [first, *(c for c in DenialCode if c != first)]
        result = Checker(Records([], []), [rule_set(*rules, priority=priority)]).check_all([claim()], {})["C1"]
        assert set(codes(result)) == {DenialCode.D01, DenialCode.D03, DenialCode.D10}
        assert result.predicted_denial_code == first


# No check sees an outcome


def test_nothing_a_rule_type_receives_holds_an_outcome(monkeypatch: pytest.MonkeyPatch, pack: Pack) -> None:
    """Serializes all that checks were given, at the end of the run when the ledger knows the most."""
    seen: list[tuple[Claim, Rule, CheckContext]] = []
    original = RuleType.check

    def spy(self: RuleType[Any], c: Claim, r: Rule, ctx: CheckContext) -> Finding | None:
        seen.append((c, r, ctx))
        return original(self, c, r, ctx)

    monkeypatch.setattr(RuleType, "check", spy)
    pack.checker().check_all(pack.claims, pack.outcomes)
    assert len(seen) > 4376 * 7
    given = pickle.dumps(seen[-1])
    assert b"Claim" in given and b"Ledger" in given
    for word in {"Outcome", "ClaimStatus", *(o.remark for o in pack.outcomes.values() if o.remark)}:
        assert word.encode() not in given


def test_context_has_no_room_for_an_outcome() -> None:
    assert {f.name for f in fields(CheckContext)} == {
        "visits", "authorization", "covering_authorizations", "ledger",
    }  # fmt: skip


def test_only_the_checker_and_evaluation_import_outcome() -> None:
    package = Path(claimcheck.__file__).parent
    importers = {
        path.relative_to(package).as_posix()
        for part in ("engine", "fixes", "rules")
        for path in (package / part).rglob("*.py")
        for node in ast.walk(ast.parse(path.read_text()))
        if isinstance(node, (ast.ImportFrom, ast.Import)) and any(alias.name == "Outcome" for alias in node.names)
    }
    assert importers == {"engine/checker.py"}


@pytest.mark.parametrize("position", [0, 700, 1500, 2900, 4000, 4375])
def test_own_and_later_outcomes_never_change_a_result(pack: Pack, position: int) -> None:
    """Flip the outcome of one claim and of every claim after it: results up to and including it stay the same."""
    ordered = sorted(pack.claims, key=checker_module.submission_order)
    flipped = dict(pack.outcomes)
    for c in ordered[position:]:
        if c.claim_id in flipped:
            was_paid = flipped[c.claim_id].status == ClaimStatus.PAID
            flipped[c.claim_id] = denied(c.claim_id) if was_paid else paid(c.claim_id)
    results = pack.checker().check_all(pack.claims, flipped)
    for c in ordered[: position + 1]:
        assert results[c.claim_id] == pack.results[c.claim_id]


def test_shuffling_the_input_does_not_change_results(pack: Pack) -> None:
    shuffled = list(pack.claims)
    random.Random(1).shuffle(shuffled)
    visits, auths = list(pack.visits), list(pack.authorizations)
    random.Random(2).shuffle(visits)
    random.Random(3).shuffle(auths)
    again = Checker(Records(visits, auths), pack.rule_sets()).check_all(shuffled, pack.outcomes)
    assert again == pack.checker().check_all(pack.claims, pack.outcomes)


# Re-check


def test_check_open_returns_the_same_results_for_open_claims_only(pack: Pack) -> None:
    everything = pack.checker().check_all(pack.claims, pack.outcomes)
    open_ids = {c.claim_id for c in pack.claims} - pack.outcomes.keys()
    expected = {claim_id: r for claim_id, r in everything.items() if claim_id in open_ids}
    assert len(expected) == 546
    assert pack.checker().check_open(pack.claims, pack.outcomes) == expected


def test_recheck_with_an_edited_claim_changes_later_claims_and_keeps_nothing() -> None:
    claims = [claim("C1", units=8), claim("C2", units=8, submitted_date=LATER, date_of_service=LATER)]
    checker = Checker(Records([visit(60)], [auth(units_authorized=12)]), [rule_set(rule("auth_units_remaining"))])
    before = checker.check_open(claims, {})
    edited = [claims[0].model_copy(update={"units": 4}), claims[1]]
    assert codes(before["C2"]) == [DenialCode.D02]
    assert codes(checker.check_open(edited, {})["C2"]) == []
    assert checker.check_open(claims, {}) == before
