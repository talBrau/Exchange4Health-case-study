"""Each rule type: pass, deny, and its boundaries."""

from datetime import date, datetime, timedelta

import pytest

from claimcheck.domain import Claim
from claimcheck.engine.ledger import Ledger
from tests.factories import DAY, auth, check, claim, rule, visit

VERIFIED_VISIT = rule("verified_visit")
EIGHT_MINUTE = rule("units_within_verified_time", rounding="8_minute")
WHOLE_UNITS = rule("units_within_verified_time", rounding="whole_units")


# D01


def test_verified_visit_passes() -> None:
    assert check(claim(), VERIFIED_VISIT, visits=[visit()]) is None


@pytest.mark.parametrize("status", ["manual_edit_pending", "rejected"])
def test_only_a_verified_visit_counts(status: str) -> None:
    found = check(claim(), VERIFIED_VISIT, visits=[visit(verification_status=status)])
    assert found and status in found.evidence[0].record_value


@pytest.mark.parametrize(
    "change", [{"patient_id": "P2"}, {"service_code": "T1005"}, {"date_of_service": DAY + timedelta(days=1)}]
)
def test_visit_must_be_for_the_patient_service_and_day(change: dict[str, object]) -> None:
    assert check(claim(**change), VERIFIED_VISIT, visits=[visit()])


# D09


@pytest.mark.parametrize(
    ("minutes", "eight_minute", "whole_units"), [(127, 8, 8), (128, 9, 8), (134, 9, 8), (135, 9, 9), (120, 8, 8)]
)
def test_leftover_minutes(minutes: int, eight_minute: int, whole_units: int) -> None:
    for r, supported in [(EIGHT_MINUTE, eight_minute), (WHOLE_UNITS, whole_units)]:
        assert check(claim(units=supported), r, visits=[visit(minutes)]) is None
        assert check(claim(units=supported + 1), r, visits=[visit(minutes)])


def test_visits_of_a_day_are_added_before_rounding() -> None:
    two = [visit(64), visit(64, datetime(2026, 7, 10, 15))]
    # 64 min alone is 4 units either way; together 128 min is 8 whole units, 9 by the 8-minute rule.
    assert check(claim(units=9), EIGHT_MINUTE, visits=two) is None
    assert check(claim(units=8), WHOLE_UNITS, visits=two) is None
    assert check(claim(units=9), WHOLE_UNITS, visits=two)


def test_unverified_visit_adds_no_time() -> None:
    visits = [visit(60), visit(60, datetime(2026, 7, 10, 15), verification_status="manual_edit_pending")]
    found = check(claim(units=8), WHOLE_UNITS, visits=visits)
    assert found and found.evidence[0].record_value == "4 units (60 min)"


def test_visit_past_midnight_counts_whole_on_its_clock_in_date() -> None:
    night = [visit(240, datetime(2026, 7, 10, 22))]
    assert check(claim(units=16), WHOLE_UNITS, visits=night) is None
    assert check(claim(date_of_service=date(2026, 7, 11)), VERIFIED_VISIT, visits=night)


def test_no_verified_visit_is_only_d01() -> None:
    assert check(claim(), EIGHT_MINUTE, visits=[]) is None
    assert check(claim(), EIGHT_MINUTE, visits=[visit(verification_status="rejected")]) is None


def test_too_short_a_verified_visit_is_d09_not_d01() -> None:
    assert check(claim(units=1), WHOLE_UNITS, visits=[visit(14)])
    assert check(claim(units=1), VERIFIED_VISIT, visits=[visit(14)]) is None


# D07, D08


def test_auth_present() -> None:
    r = rule("auth_present")
    assert check(claim(), r) is None
    found = check(claim(auth_id=None), r, auths=[auth()])
    assert found and found.evidence[0].record_value == "A1"


@pytest.mark.parametrize(
    ("day", "ok"),
    [
        (date(2026, 6, 30), False),
        (date(2026, 7, 1), True),
        (date(2026, 7, 31), True),
        (date(2026, 8, 1), False),
    ],
)
def test_auth_dates_include_start_and_end(day: date, ok: bool) -> None:
    found = check(claim(date_of_service=day), rule("auth_matches"), auths=[auth()])
    assert (found is None) == ok


@pytest.mark.parametrize(
    ("change", "what"),
    [({"payer_id": "PX"}, "payer"), ({"patient_id": "P2"}, "patient"), ({"service_code": "T1005"}, "service")],
)
def test_auth_must_match(change: dict[str, object], what: str) -> None:
    found = check(claim(), rule("auth_matches"), auths=[auth(**change)])
    assert found and what in found.message


def test_unknown_auth_does_not_match() -> None:
    assert check(claim(auth_id="A9"), rule("auth_matches"), auths=[auth()])


def test_missing_auth_is_only_d07() -> None:
    assert check(claim(auth_id=None), rule("auth_matches"), auths=[auth()]) is None


# D02


def ledger_with(*earlier: Claim) -> Ledger:
    ledger = Ledger()
    for c in earlier:
        ledger.record(c, paid=True)
    return ledger


@pytest.mark.parametrize(("units", "ok"), [(12, True), (13, False)])
def test_auth_units_remaining(units: int, ok: bool) -> None:
    earlier = claim("C0", units=88, date_of_service=date(2026, 7, 9))
    found = check(claim(units=units), rule("auth_units_remaining"), auths=[auth()], ledger=ledger_with(earlier))
    assert (found is None) == ok


@pytest.mark.parametrize("change", [{"auth_id": None}, {"auth_id": "A9"}, {"date_of_service": date(2026, 8, 1)}])
def test_units_are_not_checked_against_a_missing_or_wrong_auth(change: dict[str, object]) -> None:
    assert check(claim(units=101, **change), rule("auth_units_remaining"), auths=[auth()]) is None


# D03


@pytest.mark.parametrize("days", [30, 45, 60])
def test_last_filing_day_is_on_time_and_the_day_after_is_late(days: int) -> None:
    r = rule("filing_limit", days=days)
    assert check(claim(submitted_date=DAY), r) is None
    assert check(claim(submitted_date=DAY + timedelta(days=days)), r) is None
    assert check(claim(submitted_date=DAY + timedelta(days=days + 1)), r)


# D04

FRIDAY, SATURDAY, SUNDAY, MONDAY = (DAY + timedelta(days=n) for n in range(4))


@pytest.mark.parametrize(("modifier", "ok"), [("U2", True), ("U1", False), (None, False)])
def test_modifier_required(modifier: str | None, ok: bool) -> None:
    found = check(claim(modifier=modifier), rule("modifier_required", service="T1019", modifier="U2", when="always"))
    assert (found is None) == ok


def test_modifier_rule_is_for_one_service() -> None:
    r = rule("modifier_required", service="T1019", modifier="U2", when="always")
    assert check(claim(service_code="T1005"), r) is None


@pytest.mark.parametrize(
    ("when", "days"),
    [
        ("always", [FRIDAY, SATURDAY, SUNDAY, MONDAY]),
        ("weekend", [SATURDAY, SUNDAY]),
        ("weekday", [FRIDAY, MONDAY]),
    ],
)
def test_modifier_weekday_and_weekend(when: str, days: list[date]) -> None:
    r = rule("modifier_required", service="T1019", modifier="U3", when=when)
    denied_on = [d for d in (FRIDAY, SATURDAY, SUNDAY, MONDAY) if check(claim(date_of_service=d, modifier="U1"), r)]
    assert denied_on == days


# D06


@pytest.mark.parametrize(("units", "ok"), [(12, True), (13, False)])
def test_daily_max_across_services(units: int, ok: bool) -> None:
    earlier = claim("C0", units=20, service_code="T1005")
    found = check(claim(units=units), rule("daily_max_units", max_units=32), ledger=ledger_with(earlier))
    assert (found is None) == ok
    if found:
        assert "20 units, paid or expected to be paid" in found.message
        assert found.evidence[0].record_value == "20 of 32 units"


@pytest.mark.parametrize(("units", "ok"), [(32, True), (33, False)])
def test_daily_max_for_a_single_claim(units: int, ok: bool) -> None:
    found = check(claim(units=units), rule("daily_max_units", max_units=32))
    assert (found is None) == ok
    if found:
        assert found.message == "Claim has 33 units, above the daily maximum of 32."
        assert found.evidence[0].record_value == "32 units"


@pytest.mark.parametrize(
    "change", [{"patient_id": "P2"}, {"payer_id": "PX"}, {"date_of_service": DAY - timedelta(days=1)}]
)
def test_daily_max_is_per_payer_patient_and_day(change: dict[str, object]) -> None:
    ledger = ledger_with(claim("C0", units=32, **change))
    assert check(claim(), rule("daily_max_units", max_units=32), ledger=ledger) is None


# D05


def test_first_claim_is_not_a_duplicate() -> None:
    assert check(claim(), rule("no_duplicate")) is None


def test_duplicate_names_the_earlier_claim() -> None:
    found = check(claim(units=4), rule("no_duplicate"), ledger=ledger_with(claim("C0")))
    assert found and found.evidence[0].record_value == "C0"
    assert "submitted" not in found.message  # it may still be open


@pytest.mark.parametrize(
    "change",
    [
        {"payer_id": "PX"},
        {"patient_id": "P2"},
        {"service_code": "T1005"},
        {"date_of_service": DAY - timedelta(days=1)},
    ],
)
def test_not_a_duplicate_when_something_differs(change: dict[str, object]) -> None:
    assert check(claim(), rule("no_duplicate"), ledger=ledger_with(claim("C0", **change))) is None


# D10


@pytest.mark.parametrize(("units", "ok"), [(4, True), (8, True), (2, False), (7, False), (9, False)])
def test_units_multiple_of(units: int, ok: bool) -> None:
    assert (check(claim(units=units), rule("units_multiple_of", multiple=4)) is None) == ok
