from datetime import date
from pathlib import Path

import pytest

from claimcheck.domain import Claim
from claimcheck.ingestion import PayerDirectory, ingest, normalize
from claimcheck.ingestion.payers import PayerEntry
from claimcheck.ingestion.pipeline import load_file
from claimcheck.ingestion.report import FileReport
from tests.conftest import DATA

CLAIM_HEADER = (
    "claim_id,agency_id,payer,patient_id,service_code,date_of_service,submitted_date,"
    "units,auth_id,modifier,frequency_code,original_claim_id,billed_amount"
)
GOOD = "C1,AG001,PY01,PT0001,T1019,2026-07-10,2026-07-20,8,AUTH1,U2,1,,48.8"


def load_claims(tmp_path: Path, payers: PayerDirectory, *rows: str) -> tuple[list[Claim], FileReport]:
    path = tmp_path / "claims.csv"
    path.write_text("\n".join([CLAIM_HEADER, *rows]) + "\n")
    return load_file(path, lambda row: Claim.model_validate(normalize.claim(row, payers)), key=lambda c: c.claim_id)


def test_real_data_counts_add_up(payers: PayerDirectory) -> None:
    report = ingest(DATA, payers).report
    expected = {
        "claims_history.csv": (3862, 3830, 32),
        "claims_to_check.csv": (546, 546, 0),
        "evv_visits.csv": (5076, 5076, 0),
        "authorizations.csv": (780, 780, 0),
    }
    for name, (read, loaded, identical) in expected.items():
        f = report.file(name)
        assert (f.read, f.loaded, f.dropped_identical, f.set_aside) == (read, loaded, identical, [])
        assert f.balanced


def test_messy_values_are_cleaned(tmp_path: Path, payers: PayerDirectory) -> None:
    claims, report = load_claims(
        tmp_path, payers, "C1,AG001, northwind hp ,PT0001,T1019 ,07/10/2026,2026-07-20,8,,  u2 ,1,,48.8"
    )
    assert report.set_aside == []
    claim = claims[0]
    assert claim.payer_id == "PY01"
    assert claim.service_code == "T1019"
    assert claim.modifier == "U2"
    assert claim.auth_id is None
    assert claim.date_of_service == date(2026, 7, 10)
    assert claim.submitted_date == date(2026, 7, 20)


def test_empty_modifier_is_none(tmp_path: Path, payers: PayerDirectory) -> None:
    claims, _ = load_claims(tmp_path, payers, GOOD.replace(",U2,", ",,"))
    assert claims[0].modifier is None


@pytest.mark.parametrize("alias", ["PY02", "Harbor Medicaid", "HARBOR MEDICAID PLAN"])
def test_payer_aliases_from_config(payers: PayerDirectory, alias: str) -> None:
    assert payers.resolve(alias) == "PY02"


@pytest.mark.parametrize(
    ("row", "reason"),
    [
        (GOOD.replace("PY01", "Acme Health"), "payer: unknown 'Acme Health'"),
        (GOOD.replace("T1019", "T9999"), "service_code"),
        (GOOD.replace("2026-07-10", "2026-13-40"), "date_of_service: unreadable date '2026-13-40'"),
        (GOOD.replace("2026-07-10", "10.07.2026"), "date_of_service: unreadable date"),
        (GOOD.replace(",8,", ",eight,"), "units"),
        (GOOD.replace(",8,", ",0,"), "units"),
        (GOOD.replace("48.8", "abc"), "billed_amount"),
        (GOOD.replace(",1,,", ",3,,"), "frequency_code"),
        (GOOD.replace("C1,", ",", 1), "claim_id"),
    ],
)
def test_bad_rows_are_set_aside_with_row_and_reason(
    tmp_path: Path, payers: PayerDirectory, row: str, reason: str
) -> None:
    claims, report = load_claims(tmp_path, payers, GOOD.replace("C1", "C0"), row)
    assert [c.claim_id for c in claims] == ["C0"]
    assert len(report.set_aside) == 1
    assert report.set_aside[0].row == 3
    assert reason in report.set_aside[0].reason
    assert report.balanced


def test_identical_rows_are_dropped(tmp_path: Path, payers: PayerDirectory) -> None:
    claims, report = load_claims(tmp_path, payers, GOOD, GOOD, GOOD.replace("2026-07-10", "07/10/2026"))
    assert len(claims) == 1
    assert (report.read, report.loaded, report.dropped_identical) == (3, 1, 2)


def test_same_id_with_different_content_is_set_aside(tmp_path: Path, payers: PayerDirectory) -> None:
    claims, report = load_claims(tmp_path, payers, GOOD, GOOD.replace(",8,", ",9,"))
    assert claims == []
    assert [s.row for s in report.set_aside] == [2, 3]
    assert "same id, different content" in report.set_aside[0].reason
    assert report.balanced


def test_visit_and_authorization_files(tmp_path: Path, payers: PayerDirectory) -> None:
    for name, text in {
        "claims_history.csv": CLAIM_HEADER + ",status,paid_amount,denial_code,remark\n",
        "claims_to_check.csv": CLAIM_HEADER + "\n",
        "evv_visits.csv": "visit_id,caregiver_id,patient_id,service_code,clock_in,clock_out,verification_status\n"
        "V1,CG1,PT0001,T1019,2026-06-29 21:10,2026-06-30 04:15,verified\n"
        "V2,CG1,PT0001,T1019,2026-06-30 09:00,2026-06-30 08:00,verified\n"
        "V3,CG1,PT0001,T1019,2026-06-30 09:00,2026-06-30 10:00,unknown\n",
        "authorizations.csv": "auth_id,patient_id,payer_id,service_code,start_date,end_date,units_authorized\n"
        "AUTH1,PT0001,PY03,T1005,2026-06-01,2026-08-31,216\n"
        "AUTH2,PT0001,PY09,T1005,2026-06-01,2026-08-31,216\n",
    }.items():
        (tmp_path / name).write_text(text)

    result = ingest(tmp_path, payers)
    assert [v.visit_id for v in result.visits] == ["V1"]
    assert result.visits[0].minutes() == 425
    visits = result.report.file("evv_visits.csv")
    assert [s.row for s in visits.set_aside] == [3, 4]
    assert "clock_out must be after clock_in" in visits.set_aside[0].reason
    assert [a.auth_id for a in result.authorizations] == ["AUTH1"]
    assert "payer: unknown 'PY09'" in result.report.file("authorizations.csv").set_aside[0].reason


def test_alias_naming_two_payers_is_rejected() -> None:
    with pytest.raises(ValueError, match="names two payers"):
        PayerDirectory({"PY01": PayerEntry(name="A", aliases=["X"]), "PY02": PayerEntry(name="B", aliases=["x "])})
