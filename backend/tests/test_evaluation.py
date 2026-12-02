from datetime import date

import pytest

from claimcheck.domain import CheckResult, ClaimStatus, DenialCode, Finding
from claimcheck.evaluation import HELD_OUT_FROM, Case, HeldOutError, format_report, make_cases
from claimcheck.evaluation.backtest import Score, mismatches, priority_evidence
from claimcheck.evaluation.cli import main
from tests.conftest import BACKEND, DATA, Pack
from tests.factories import claim, denied, paid, rule


def make(claim_id: str, found: list[str], actual: str | None, remark: str | None = None) -> Case:
    types = {"D01": "verified_visit", "D10": "units_multiple_of"}
    findings = [Finding(finding_id=c, rule=rule(types[c]), message="", next_step="", evidence=[]) for c in found]
    return Case(
        claim(claim_id),
        denied(claim_id, DenialCode(actual), remark) if actual else paid(claim_id),
        CheckResult(
            claim_id=claim_id,
            findings=findings,
            predicted_status=ClaimStatus.DENIED if found else ClaimStatus.PAID,
            predicted_denial_code=DenialCode(found[0]) if found else None,
        ),
    )


CASES = [
    make("C1", [], None),
    make("C2", ["D01", "D10"], "D01"),
    make("C3", ["D10"], "D99", "whole hours"),
    make("C4", [], "D99", "Denied - contact payer"),
    make("C5", ["D10"], None),
]


def test_score() -> None:
    assert Score.of(CASES) == Score(
        claims=5, status_right=3, flags=3, flags_right=2, denials=3, no_reason=1, code_right=1
    )


def test_mismatches_and_priority_evidence() -> None:
    assert mismatches(CASES) == {
        ("PY", "D10", "D99", "whole hours"): ["C3"],
        ("PY", "paid", "D99", "Denied - contact payer"): ["C4"],
        ("PY", "D10", "paid", ""): ["C5"],
    }
    assert dict(priority_evidence(CASES)) == {("PY", DenialCode.D01, DenialCode.D10): 1}


def test_held_out_claims_are_refused() -> None:
    result = {"C1": CASES[0].result}
    last_older, first_held_out = claim(submitted_date=date(2026, 10, 12)), claim(submitted_date=HELD_OUT_FROM)
    assert make_cases([last_older], {"C1": paid("C1")}, result)
    with pytest.raises(HeldOutError):
        make_cases([first_held_out], {"C1": paid("C1")}, result)
    assert make_cases([first_held_out], {"C1": paid("C1")}, result, allow_held_out=True)


def test_backtest_command_shows_older_claims_only(pack: Pack, capsys: pytest.CaptureFixture[str]) -> None:
    main(["--data", str(DATA), "--config", str(BACKEND / "config")])
    printed = capsys.readouterr().out
    assert "3038 past claims submitted before 2026-10-13" in printed
    held_out = {c.claim_id for c in pack.past if c.submitted_date >= HELD_OUT_FROM}
    assert not [claim_id for claim_id in held_out if claim_id in printed]


def test_older_claims_score(pack: Pack) -> None:
    older = [c for c in pack.past if c.submitted_date < HELD_OUT_FROM]
    cases = make_cases(older, pack.outcomes, pack.results)
    assert Score.of(cases) == Score(
        claims=3038, status_right=2983, flags=748, flags_right=747, denials=801, no_reason=54, code_right=736
    )
    # The payer never reports the same two codes both ways round, so an order per payer explains them all.
    pairs = priority_evidence(cases)
    assert not [pair for pair in pairs if (pair[0], pair[2], pair[1]) in pairs]


def test_backtest_document_has_the_current_numbers(pack: Pack) -> None:
    older = [c for c in pack.past if c.submitted_date < HELD_OUT_FROM]
    report = format_report(make_cases(older, pack.outcomes, pack.results))
    document = (BACKEND.parent / "context" / "backtest.md").read_text()
    missing = [line for line in report.splitlines() if line.startswith("| ") and line not in document]
    assert not missing


def test_predictions_cover_every_claim_to_check(pack: Pack) -> None:
    import csv

    from claimcheck.evaluation.predict import rows

    with (DATA / "claims_to_check.csv").open() as f:
        to_check = [r["claim_id"] for r in csv.DictReader(f)]
    table = rows([c for c in pack.claims if c.claim_id not in pack.outcomes], pack.results)
    assert sorted(r[0] for r in table) == sorted(to_check)
    assert len(table) == 546
    for _, status, code in table:
        assert (status, bool(code)) in {("paid", False), ("denied", True)}
