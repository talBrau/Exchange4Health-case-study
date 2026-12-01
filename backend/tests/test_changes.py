"""How a proposal is grouped and worded for a person."""

from datetime import date
from itertools import product
from typing import Any

import pytest

from claimcheck.authoring.checks import check_proposal
from claimcheck.domain import DocumentKind, Rule, RuleEnd, RuleProposal, RuleSet, SourceDocument
from claimcheck.engine.rule_types import RULE_TYPES
from claimcheck.rules import wording as w
from claimcheck.rules.describe import settings_schema
from claimcheck.service.changes import changes, effect
from claimcheck.service.shapes import AffectedClaim, Change
from tests.conftest import Pack

LAST = date(2026, 8, 31)
START = date(2026, 9, 1)
QUOTE = "From 1 September 2026 the new requirement U2 U3 U4 45 24 applies to all claims."


def rule(rule_id: str, type_: str, start: date | None = None, to: date | None = None, **settings: Any) -> Rule:
    return Rule.model_validate(
        {
            "rule_id": rule_id, "type": type_, "settings": settings, "denial_code": RULE_TYPES[type_].usual_code,
            "effective_from": start, "effective_to": to, "source": {"document_id": "B", "quote": QUOTE},
        }
    )  # fmt: skip


def modifier(rule_id: str, value: str, when: str, start: date | None = START, to: date | None = None) -> Rule:
    return rule(rule_id, "modifier_required", start, to, service="T1019", modifier=value, when=when)


def end(rule_id: str, last: date = LAST, quote: str = QUOTE) -> RuleEnd:
    return RuleEnd(rule_id=rule_id, effective_to=last, quote=quote)


U2 = modifier("old", "U2", "always", None)
LIMIT = rule("limit", "filing_limit", days=30)
CAP = rule("cap", "daily_max_units", max_units=32)
WEEKEND, WEEKDAY = modifier("we", "U3", "weekend"), modifier("wd", "U2", "weekday")


def proposal(adds: list[Rule], ends: list[RuleEnd]) -> RuleProposal:
    return RuleProposal.model_validate(
        {"proposal_id": "P", "payer_id": "PY02", "document_id": "B", "result": "rule_change"} | {"adds": adds, "ends": ends}
    )


def show(adds: list[Rule], ends: list[RuleEnd], current: list[Rule], ai: RuleProposal | None = None) -> list[Change]:
    rules = RuleSet(payer_id="PY02", version=1, priority=sorted({r.denial_code for r in current}), rules=current)
    p = proposal(adds, ends)
    shown = changes(p, ai or p, rules)
    # Every rule is in exactly one change, and what `no_gap` finds is always also said here.
    assert sorted(i for c in shown for i in c.adds) == sorted(r.rule_id for r in adds)
    assert sorted(i for c in shown for i in c.ends) == sorted(e.rule_id for e in ends)
    document = SourceDocument(document_id="B", kind=DocumentKind.MANUAL, payer_id="PY02", title="B", text=QUOTE)
    no_gap = next(c for c in check_proposal(p, rules, document) if c.name == "no_gap")
    if no_gap.message and "not checked" not in no_gap.message:
        assert any(c.gaps for c in shown)
    return shown


def texts(change: Change) -> list[str]:
    return [p.text for p in change.parts]


# --- the two bulletins in the pack ---


def from_pack(pack: Pack, payer: str) -> list[Change]:
    old, new = pack.payers[payer].versions[1], pack.payers[payer].versions[2]
    known = {r.rule_id: r for r in old.rules}
    adds = [r for r in new.rules if r.rule_id not in known]
    ends = [
        RuleEnd(rule_id=r.rule_id, effective_to=r.effective_to, quote=adds[-1].source.quote or "")
        for r in new.rules
        if r.rule_id in known and r.effective_to
    ]
    p = proposal(adds, ends)
    return changes(p, p, old)


def test_harbor(pack: Pack) -> None:
    [change] = from_pack(pack, "PY02")
    assert texts(change) == ["T1019 on weekends needs U3.", "U2 stays on weekdays."]
    assert (change.one_date, change.effective_from, change.gaps, change.notes) == (True, START, [], [])
    assert change.fields == ["modifier", "when"]


def test_northwind(pack: Pack) -> None:
    [change] = from_pack(pack, "PY01")
    assert texts(change) == ["Claims must be submitted within 45 days of the date of service, instead of 30."]
    assert change.effective_from == date(2026, 8, 1) and change.fields == ["days"]


# --- grouping ---


def test_a_withdrawn_rule() -> None:
    [change] = show([], [end("cap")], [CAP, U2])
    assert texts(change) == ["The limit of 32 units a day ends."]
    assert change.one_date and change.effective_from == START and change.gaps == []


def test_a_new_rule_with_no_start() -> None:
    [change] = show([rule("n", "units_multiple_of", multiple=4)], [], [U2])
    assert texts(change) == ["Units must be a multiple of 4."]
    assert change.one_date and change.effective_from is None and change.fields == ["multiple"]


def test_several_changes_are_several_blocks_in_the_order_the_ai_reported_them() -> None:
    days = rule("d", "filing_limit", date(2026, 10, 1), days=45)
    shown = show([days, WEEKDAY, WEEKEND], [end("old"), end("limit", date(2026, 9, 30)), end("cap")], [U2, LIMIT, CAP])
    assert [(c.adds, c.ends) for c in shown] == [(["d"], ["limit"]), (["wd", "we"], ["old"]), ([], ["cap"])]
    assert [c.effective_from for c in shown] == [date(2026, 10, 1), START, START]


def test_a_rule_for_another_service_is_another_change() -> None:
    other = rule("o", "modifier_required", START, service="T1005", modifier="U4", when="always")
    first, second = show([WEEKDAY, WEEKEND, other], [end("old")], [U2])
    assert (second.adds, second.ends, texts(second)) == (["o"], [], ["T1005 needs U4."])


def test_one_rule_replacing_two_is_one_change() -> None:
    current = [modifier("a", "U2", "weekday", None), modifier("b", "U3", "weekend", None)]
    [change] = show([modifier("n", "U4", "always")], [end("a"), end("b")], current)
    assert change.ends == ["a", "b"]
    assert texts(change) == ["T1019 needs U4, instead of U2 on weekdays and U3 on weekends."]


# --- what stays ---


def test_only_a_part_that_stays() -> None:
    [change] = show([modifier("n", "U2", "always")], [end("old")], [U2])
    assert texts(change) == ["T1019 needs U2, as before."] and change.parts[0].kind == "stays"


@pytest.mark.parametrize(
    "weekday",
    [
        modifier("wd", "U4", "weekday"),
        modifier("wd", "U2", "weekday", date(2026, 9, 2)),
        modifier("wd", "U2", "weekday", None),
        modifier("wd", "U2", "weekday", to=date(2026, 12, 31)),
        rule("wd", "modifier_required", START, service="T1005", modifier="U2", when="weekday"),
        WEEKDAY.model_copy(update={"denial_code": CAP.denial_code}),
    ],
)
def test_any_difference_is_shown_as_a_change(weekday: Rule) -> None:
    for change in show([weekday, WEEKEND], [end("old")], [U2]):
        assert "stays" not in {p.kind for p in change.parts} and not any("stays" in t for t in texts(change))


def test_a_wider_rule_does_not_stay() -> None:
    [change] = show([modifier("n", "U2", "always")], [end("a")], [modifier("a", "U2", "weekday", None)])
    assert texts(change) == ["T1019 needs U2."]


def test_the_old_rules_own_end_is_kept() -> None:
    old = modifier("old", "U2", "always", None, date(2026, 12, 31))
    until = modifier("wd", "U2", "weekday", to=date(2026, 12, 31))
    [change] = show([until, WEEKEND], [end("old")], [old])
    assert [p.kind for p in change.parts] == ["new", "stays"]
    [longer] = show([WEEKDAY, WEEKEND], [end("old")], [old])
    assert [p.kind for p in longer.parts] == ["new", "new"]


# --- gaps ---


@pytest.mark.parametrize(
    ("adds", "gaps"),
    [
        ([WEEKEND], ["Weekdays: no modifier rule for T1019 from Sep 1, 2026."]),
        ([WEEKDAY], ["Weekends: no modifier rule for T1019 from Sep 1, 2026."]),
        (
            [WEEKDAY, modifier("we", "U3", "weekend", date(2026, 10, 1))],
            ["Weekends: no modifier rule for T1019 from Sep 1, 2026 to Sep 30, 2026."],
        ),
        (
            [modifier("n", "U3", "always", date(2026, 10, 1))],
            ["Every day: no modifier rule for T1019 from Sep 1, 2026 to Sep 30, 2026."],
        ),
        (
            [WEEKDAY, modifier("we", "U3", "weekend", to=date(2026, 12, 31))],
            ["Weekends: no modifier rule for T1019 from Jan 1, 2027."],
        ),
    ],
)
def test_claims_and_days_left_without_a_rule_are_said(adds: list[Rule], gaps: list[str]) -> None:
    [change] = show(adds, [end("old")], [U2])
    assert change.gaps == gaps


def test_a_gap_in_a_type_without_scope() -> None:
    [change] = show([rule("n", "filing_limit", date(2026, 9, 3), days=45)], [end("limit")], [LIMIT])
    assert change.gaps == ["No filing limit from Sep 1, 2026 to Sep 2, 2026."]
    assert not change.one_date and change.effective_from is None
    assert [(p.kind, p.effective_to) for p in change.parts] == [("new", None), ("ended", LAST)]


def test_days_another_rule_already_covers_are_no_gap() -> None:
    later = modifier("later", "U2", "weekday", date(2026, 9, 1))
    old = modifier("old", "U2", "always", None, None)
    [change] = show([WEEKEND], [end("old")], [old, later])
    assert change.gaps == []


# --- notes, edits ---


def test_no_date_question_only_for_the_part_that_stays() -> None:
    undated = "Weekday T1019 continues to use U2."
    weekday = WEEKDAY.model_copy(update={"source": WEEKDAY.source.model_copy(update={"quote": undated})})
    [change] = show([weekday, WEEKEND], [end("old")], [U2])
    assert change.notes == []
    # The start follows from the old rule's end, so the question is asked there if that has no date either.
    [change] = show([weekday, WEEKEND], [end("old", quote=undated)], [U2])
    said = "This sentence gives no start date. The AI used Sep 1, 2026 as the start date. Is that right?"
    assert [(n.text, n.quote) for n in change.notes] == [(said, undated)]
    new = weekday.model_copy(update={"settings": weekday.settings | {"modifier": "U2", "when": "weekend"}})
    [change] = show([new], [], [])
    assert [n.text for n in change.notes] == [said]


def test_a_separately_edited_date_is_shown_per_rule() -> None:
    ai = proposal([WEEKDAY, WEEKEND], [end("old")])
    late = WEEKEND.model_copy(update={"effective_from": date(2026, 10, 1)})
    [change] = show([WEEKDAY, late], [end("old")], [U2], ai)
    assert [e.model_dump() for e in change.edits] == [
        {"label": "Start date (Weekends)", "original": "Sep 1, 2026", "current": "Oct 1, 2026"}
    ]
    assert not change.one_date and change.gaps


def test_a_changed_value_can_be_changed_back() -> None:
    ai = proposal([rule("n", "filing_limit", START, days=45)], [end("limit")])
    [change] = show([rule("n", "filing_limit", START, days=30)], [end("limit")], [LIMIT], ai)
    assert change.fields == ["days"] and change.edits[0].label == "Days"


def test_unreadable_values_and_unknown_rules_do_not_hide_anything() -> None:
    bad = WEEKEND.model_copy(update={"settings": WEEKEND.settings | {"modifier": []}})
    ends = [end("old"), end("made-up")]
    [change, unknown] = show([WEEKDAY, bad], ends, [U2], proposal([WEEKDAY, WEEKEND], ends))
    assert change.adds == ["wd", "we"] and "A value cannot be read." in texts(change)
    assert texts(unknown) == ["made-up is not a rule of this payer."]
    [last] = show([], [end("old", date.max)], [U2])
    assert not last.one_date


# --- effect ---


def claim(before: str, after: str) -> AffectedClaim:
    return AffectedClaim(claim_id="C", before=before.split(), after=after.split(), fix_before=[], fix_after=[])


@pytest.mark.parametrize(
    ("affected", "text"),
    [
        ([], "No open claims change."),
        ([claim("D04", "")] * 11 + [claim("D02 D04", "D02")] * 5,
         "16 open claims. 11 become ready, 5 have another problem."),
        ([claim("", "D04")], "1 open claim. 1 was ready and now has a problem."),
        ([claim("D04", ""), claim("", "D04"), claim("", "D04")],
         "3 open claims. 1 becomes ready, 2 were ready and now have a problem."),
        # One problem gone and another one new is worse, not better.
        ([claim("D04", "D03"), claim("D02 D04", "D02"), claim("D04", "D04")],
         "3 open claims. 1 gets a new problem, 1 has another problem, 1 gets a different suggested fix."),
    ],
)  # fmt: skip
def test_effect(affected: list[AffectedClaim], text: str) -> None:
    assert effect(affected) == text


# --- wording agrees with the rule types ---


def test_slots_agree_with_overlaps_and_every_type_has_sentences() -> None:
    assert w._SENTENCES.keys() == RULE_TYPES.keys()
    for name, rule_type in RULE_TYPES.items():
        schema = settings_schema(rule_type)
        choices = [s.get("enum") or ([7] if s["type"] == "integer" else ["U7"]) for s in schema.values()]
        options = [rule("r", name, **dict(zip(schema, values, strict=True))) for values in product(*choices)]
        for a, b in product(options, options):
            overlaps = rule_type.overlaps(rule_type.settings(a), rule_type.settings(b))
            assert overlaps == bool(w.slots(a) & w.slots(b))
        for r in options:
            assert all(t.endswith(".") and "_" not in t for t in (w.needs(r), w.stays(r), w.no_longer(r)))
