"""Every endpoint of context/api.md, on the real data pack. C019627, C020537 etc. are open claims in it."""

import shutil
import sqlite3
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from claimcheck.api.app import create_app
from claimcheck.authoring.claude import ask_claude
from claimcheck.authoring.reader import Model
from claimcheck.cli import main as ingest_main
from claimcheck.domain import CheckResult
from claimcheck.engine.checker import Checker
from claimcheck.engine.context import Records
from claimcheck.rules import RuleFiles
from tests import factories
from tests.conftest import BACKEND, DATA, Pack

Json = dict[str, Any]


@pytest.fixture(scope="session")
def imported_db(tmp_path_factory: pytest.TempPathFactory) -> Path:
    db = tmp_path_factory.mktemp("db") / "claims.db"
    run_ingest(db)
    return db


def run_ingest(db: Path) -> None:
    ingest_main(["--data", str(DATA), "--payers", str(BACKEND / "config" / "payers.yaml"), "--db", str(db)])


def start(db: Path, rules: Path = BACKEND / "config" / "rules", model: Model = ask_claude) -> TestClient:
    conn = sqlite3.connect(db, check_same_thread=False)
    files = RuleFiles(rules, DATA / "payers")
    return TestClient(create_app(conn, files, db.with_suffix(".rules"), model), base_url="http://test/api/")


@pytest.fixture
def db(imported_db: Path, tmp_path: Path) -> Path:
    return Path(shutil.copy(imported_db, tmp_path / "claims.db"))


@pytest.fixture
def client(db: Path) -> Iterator[TestClient]:
    with start(db) as client:
        yield client


def get(client: TestClient, path: str, **params: str | int) -> Any:
    response = client.get(path, params=params)
    assert response.status_code == 200, response.text
    return response.json()


def change(client: TestClient, claim_id: str, **fields: object) -> Json:
    response = client.patch(f"claims/{claim_id}", json=fields)
    assert response.status_code == 200, response.text
    body: Json = response.json()
    return body


def act(client: TestClient, claim_id: str, field: str, action: str) -> Json:
    response = client.post(f"claims/{claim_id}/suggestions/{claim_id}-{field}", json={"action": action})
    assert response.status_code == 200, response.text
    body: Json = response.json()
    return body


def refused(response: Any, status: int, code: str) -> str:
    assert (response.status_code, response.json()["error"]["code"]) == (status, code), response.text
    return str(response.json()["error"]["message"])


def all_open(client: TestClient) -> list[Json]:
    pages = [get(client, "claims", page=n, page_size=200)["items"] for n in (1, 2, 3)]
    return [row for page in pages for row in page]


# --- the API says what the checker says ---


@pytest.fixture(scope="session")
def expected(pack: Pack) -> dict[str, CheckResult]:
    return pack.checker().check_open(pack.claims, pack.outcomes)


def test_all_546_open_claims_show_exactly_what_the_checker_found(
    client: TestClient, expected: dict[str, CheckResult]
) -> None:
    rows = all_open(client)
    assert {r["id"] for r in rows} == set(expected) and len(rows) == 546
    for row in rows:
        result, detail = expected[row["id"]], get(client, f"claims/{row['id']}")
        assert {k: detail[k] for k in row} == row
        assert row["predicted_code"] == result.predicted_denial_code
        assert row["codes"] == [f.rule.denial_code for f in result.findings]
        assert [
            (f["id"], f["code"], f["message"], f["next_step"], f["rule_id"], f["resolved"], list(f["evidence"].values()))
            for f in detail["findings"]
        ] == [
            (f.finding_id, f.rule.denial_code, f.message, f.next_step, f.rule.rule_id, False,
             [f.evidence[0].claim_value, f.evidence[0].label, f.evidence[0].record_value])
            for f in result.findings
        ]  # fmt: skip
        assert [
            (s["field"], s["current"], s["proposed"], s["reason"], s["resolves"], s["state"])
            for s in detail["suggestions"]
        ] == [(s.field, s.current, s.proposed, s.reason, s.resolves, "pending") for s in result.suggestions]
        assert row["status"] == (
            "suggested_fix" if result.suggestions else "needs_review" if result.findings else "ready"
        )


def test_units_left_is_the_number_the_d02_finding_uses(client: TestClient) -> None:
    d02 = [r["id"] for r in all_open(client) if "D02" in r["codes"]]
    assert d02
    for claim_id in d02:
        detail = get(client, f"claims/{claim_id}")
        [finding] = [f for f in detail["findings"] if f["code"] == "D02"]
        auth = detail["authorization"]
        assert finding["evidence"]["record"] == f"{auth['units_left']} of {auth['units']} units left"


# --- list and detail ---


def test_list_filters_counts_and_pages(client: TestClient) -> None:
    everything = get(client, "claims")
    assert everything["counts"] == {"open": 546, "submitted": 0, "paid": 2731, "denied": 1099}
    assert (everything["total"], len(everything["items"])) == (546, 50)
    keys = [(r["submitted_date"], r["id"]) for r in all_open(client)]
    assert keys == sorted(keys)

    harbor = get(client, "claims", payer="PY02", code="D04", page_size=200)
    assert harbor["items"] and all(r["payer"]["id"] == "PY02" and "D04" in r["codes"] for r in harbor["items"])
    assert harbor["counts"]["open"] == harbor["total"]
    fixes = get(client, "claims", status="suggested_fix")
    assert fixes["total"] == 28 and fixes["counts"]["open"] == 546
    agency = get(client, "claims", agency="AG009", page_size=200)["items"]
    assert agency and {r["agency_id"] for r in agency} == {"AG009"}
    assert [r["id"] for r in get(client, "claims", q="c020537")["items"]] == ["C020537"]
    assert get(client, "claims", page=99)["items"] == []
    assert get(client, "claims", status="", q="nothing")["total"] == 0


def test_past_claims_show_the_payers_answer_and_no_findings(client: TestClient) -> None:
    denied = get(client, "claims", state="denied", page_size=1)["items"][0]
    detail = get(client, f"claims/{denied['id']}")
    assert detail["outcome"]["code"] == denied["codes"][0]
    assert (detail["status"], detail["predicted_code"]) == (None, None)
    assert detail["findings"] == detail["suggestions"] == detail["edits"] == []
    paid = get(client, "claims", state="paid", page_size=1)["items"][0]
    assert paid["codes"] == [] and get(client, f"claims/{paid['id']}")["outcome"]["status"] == "paid"


def test_agencies(client: TestClient) -> None:
    assert get(client, "agencies") == [f"AG{n:03}" for n in range(1, 13)]


def test_money_dates_and_missing_values(client: TestClient) -> None:
    claim = get(client, "claims/C020537")
    assert (claim["amount"], claim["service_date"], claim["auth_id"]) == ("43.20", "2026-10-16", None)
    assert (claim["frequency_code"], claim["authorization"]) == (1, None)
    assert all(len(v["clock_in"]) == len("2026-10-16T07:45") for v in claim["visits"])


# --- edit ---


def test_edit_rechecks_keeps_the_original_and_can_be_undone(client: TestClient) -> None:
    before = get(client, "claims/C020537")
    edited = change(client, "C020537", units=4, modifier="u2")["claim"]
    assert (edited["units"], edited["amount"], edited["modifier"]) == (4, "19.20", "U2")
    assert {(e["field"], e["original"], e["current"]) for e in edited["edits"]} == {
        ("units", "9", "4"), ("modifier", None, "U2"),
    }  # fmt: skip
    assert edited["codes"] == ["D07"]
    assert {f["code"] for f in edited["findings"] if f["resolved"]} == {"D09", "D10"}
    # Other rows follow: the list reads the same results.
    assert get(client, "claims", q="C020537")["items"][0]["codes"] == ["D07"]

    change(client, "C020537", units=9)
    assert change(client, "C020537", modifier=None)["claim"] == before


def test_repeated_unit_edits_do_not_drift_the_amount(client: TestClient) -> None:
    for units in (7, 3, 11):
        change(client, "C020537", units=units)
    assert change(client, "C020537", units=9)["claim"]["amount"] == "43.20"


def test_edit_changes_another_claim(client: TestClient) -> None:
    before = get(client, "claims/C019010")
    assert before["codes"] == []
    result = change(client, "C019627", auth_id="AUTH13920")
    assert result["also_changed"] == ["C019010"]
    after = get(client, "claims/C019010")
    assert after["codes"] == ["D02"] and after["edits"] == []
    assert after["authorization"]["units_left"] < before["authorization"]["units_left"]

    undone = change(client, "C019627", auth_id=result["claim"]["edits"][0]["original"])
    assert undone["also_changed"] == ["C019010"] and get(client, "claims/C019010") == before


@pytest.mark.parametrize(
    "body",
    [
        {"units": 0}, {"units": "8"}, {"units": 8.5}, {"units": 97}, {"units": 10**26}, {"auth_id": "A" * 33},
        {"original_claim_id": "C" * 33}, {"units": None}, {"modifier": "U22"}, {"modifier": ""},
        {"auth_id": " "}, {"frequency_code": 3}, {"frequency_code": None}, {"service": "T1005"},
        {"billed_amount": "1"}, {"submitted_date": "2026-01-01"},
    ],
)  # fmt: skip
def test_edit_refuses_bad_values_and_fields_that_are_facts(client: TestClient, body: Json) -> None:
    before = get(client, "claims/C020537")
    assert refused(client.patch("claims/C020537", json=body), 422, "invalid_request")
    assert get(client, "claims/C020537") == before


def test_unknown_authorization_is_accepted_and_found_by_the_checker(client: TestClient) -> None:
    edited = change(client, "C020537", auth_id="auth00000")["claim"]
    assert edited["auth_id"] == "AUTH00000" and "D08" in edited["codes"] and edited["authorization"] is None


def test_correction_must_name_a_submitted_claim_for_the_same_care(client: TestClient) -> None:
    duplicate = next(r for r in all_open(client) if r["codes"] == ["D05"])
    path = f"claims/{duplicate['id']}"
    [finding] = get(client, path)["findings"]
    earlier = finding["evidence"]["record"]
    refused(client.patch(path, json={"frequency_code": 7}), 422, "invalid_edit")
    refused(client.patch(path, json={"original_claim_id": earlier}), 422, "invalid_edit")
    other = get(client, "claims", state="paid", page_size=1)["items"][0]["id"]
    for wrong in ("C999999", duplicate["id"], other):
        body = {"frequency_code": 7, "original_claim_id": wrong}
        refused(client.patch(path, json=body), 422, "invalid_edit")
    assert get(client, f"claims/{earlier}")["state"] == "open"
    body = {"frequency_code": 7, "original_claim_id": earlier}
    refused(client.patch(path, json=body), 422, "invalid_edit")
    client.post(f"claims/{earlier}/submit", json={"confirm_with_findings": True})
    edited = change(client, duplicate["id"], frequency_code=7, original_claim_id=earlier)["claim"]
    assert (edited["frequency_code"], edited["original_claim_id"], edited["codes"]) == (7, earlier, [])
    change(client, duplicate["id"], frequency_code=1, original_claim_id=None)
    assert get(client, path)["edits"] == []


@pytest.mark.parametrize("fails_in", ["check_open", "context"])
def test_an_edit_that_cannot_be_checked_leaves_memory_and_database_unchanged(
    db: Path, monkeypatch: pytest.MonkeyPatch, fails_in: str
) -> None:
    client = start(db)
    change(client, "C020537", modifier="U2")
    before = [get(client, f"claims/{i}") for i in ("C020537", "C019627", "C019010")]

    def fail(*_: object) -> None:
        raise RuntimeError("cannot check")

    with monkeypatch.context() as patch:
        patch.setattr(Checker if fails_in == "check_open" else Records, fails_in, fail)
        with pytest.raises(RuntimeError):
            client.patch("claims/C020537", json={"units": 4})
        with pytest.raises(RuntimeError):
            client.patch("claims/C019627", json={"auth_id": "AUTH13920"})
    for c in (client, start(db)):
        assert [get(c, f"claims/{i}") for i in ("C020537", "C019627", "C019010")] == before


def test_a_correction_that_changes_nothing_gets_a_note_and_nothing_else(client: TestClient) -> None:
    assert get(client, "claims/C021718")["note"] is None
    edited = change(client, "C021718", frequency_code=7, original_claim_id="C005671")["claim"]
    assert edited["note"] == "Same units, modifier and authorization as C005671, the claim it corrects."
    assert (edited["status"], edited["codes"], edited["predicted_code"]) == ("ready", [], None)
    for different in ({"units": edited["units"] - 1}, {"modifier": "Z9"}, {"auth_id": None}):
        assert change(client, "C021718", **different)["claim"]["note"] is None
        original = {e["field"]: e["original"] for e in get(client, "claims/C021718")["edits"]}
        [field] = different
        change(client, "C021718", **{field: int(original[field]) if field == "units" else original[field]})
    assert get(client, "claims/C021718")["note"]


# --- suggestions ---


def test_accept_is_an_edit_and_undo_restores_everything(client: TestClient) -> None:
    before = get(client, "claims/C020537")
    accepted = act(client, "C020537", "units", "accept")["claim"]
    assert accepted["units"] == 8 and accepted["codes"] == ["D07"]
    assert {f["code"]: f["resolved"] for f in accepted["findings"]} == {"D07": False, "D09": True, "D10": True}
    states = {s["field"]: s["state"] for s in accepted["suggestions"]}
    assert states == {"units": "accepted", "auth_id": "pending"}
    [units] = [s for s in accepted["suggestions"] if s["field"] == "units"]
    assert (units["current"], units["proposed"], len(units["resolves"])) == ("9", "8", 2)

    both = act(client, "C020537", "auth_id", "accept")["claim"]
    assert both["status"] == "ready" and [s["state"] for s in both["suggestions"]] == ["accepted", "accepted"]
    act(client, "C020537", "auth_id", "undo")
    assert act(client, "C020537", "units", "undo")["claim"] == before


def test_accept_reports_the_other_claim_it_changes(client: TestClient) -> None:
    assert act(client, "C019627", "auth_id", "accept")["also_changed"] == ["C019010"]
    assert act(client, "C019627", "auth_id", "undo")["also_changed"] == ["C019010"]


def test_an_edit_by_hand_to_the_proposed_value_shows_as_accepted(client: TestClient) -> None:
    edited = change(client, "C020537", units=8)["claim"]
    assert {s["field"]: s["state"] for s in edited["suggestions"]}["units"] == "accepted"


def test_units_typed_by_the_biller_never_look_like_a_rounding_mistake(client: TestClient) -> None:
    """483 minutes rounded up is 33, so the checker alone would offer 32."""
    assert get(client, "claims/C019757")["suggestions"] == []
    edited = change(client, "C019757", units=33)["claim"]
    assert edited["suggestions"] == [] and edited["status"] == "needs_review"
    assert get(client, "claims", q="C019757")["items"][0]["status"] == "needs_review"


def test_dismiss_changes_no_claim_and_can_be_undone(client: TestClient) -> None:
    before = get(client, "claims/C019627")
    result = act(client, "C019627", "auth_id", "dismiss")
    dismissed = result["claim"]
    assert result["also_changed"] == []
    assert dismissed["suggestions"][0]["state"] == "dismissed" and dismissed["status"] == "needs_review"
    assert dismissed["findings"] == before["findings"] and dismissed["edits"] == []
    assert act(client, "C019627", "auth_id", "undo")["claim"] == before


def test_suggestion_errors(client: TestClient) -> None:
    path = "claims/C020537/suggestions/C020537-units"
    refused(client.post(path, json={"action": "undo"}), 409, "wrong_state")
    act(client, "C020537", "units", "accept")
    refused(client.post(path, json={"action": "accept"}), 409, "wrong_state")
    refused(client.post(path, json={"action": "dismiss"}), 409, "wrong_state")
    refused(client.post(path, json={"action": "erase"}), 422, "invalid_request")
    refused(client.post("claims/C020537/suggestions/C020537-modifier", json={"action": "accept"}), 404, "not_found")


# --- submit ---


def test_submit_with_findings_needs_a_confirmation_and_is_final(client: TestClient) -> None:
    message = refused(client.post("claims/C020537/submit", json={}), 409, "has_findings")
    assert all(code in message for code in ("D07", "D09", "D10"))
    assert get(client, "claims/C020537")["state"] == "open"

    response = client.post("claims/C020537/submit", json={"confirm_with_findings": True})
    assert response.status_code == 200 and response.json()["state"] == "submitted"
    assert get(client, "claims")["counts"]["submitted"] == 1
    assert [r["id"] for r in get(client, "claims", state="submitted")["items"]] == ["C020537"]

    refused(client.post("claims/C020537/submit", json={"confirm_with_findings": True}), 409, "not_open")
    refused(client.patch("claims/C020537", json={"units": 8}), 409, "not_open")
    path = "claims/C020537/suggestions/C020537-units"
    refused(client.post(path, json={"action": "accept"}), 409, "not_open")


def test_ready_claim_is_submitted_without_confirmation(client: TestClient) -> None:
    ready = get(client, "claims", status="ready", page_size=1)["items"][0]["id"]
    assert client.post(f"claims/{ready}/submit", json={}).json()["state"] == "submitted"


def test_a_submitted_claim_keeps_counting_for_later_claims(client: TestClient) -> None:
    act(client, "C019627", "auth_id", "accept")
    later = get(client, "claims/C019010")
    assert client.post("claims/C019627/submit", json={"confirm_with_findings": True}).status_code == 200
    assert get(client, "claims/C019010") == later and later["codes"] == ["D02"]
    change(client, "C019010", modifier="U9")  # a re-check after the submission
    assert "D02" in get(client, "claims/C019010")["codes"]


def test_past_claims_cannot_be_changed(client: TestClient) -> None:
    past = get(client, "claims", state="paid", page_size=1)["items"][0]["id"]
    refused(client.patch(f"claims/{past}", json={"units": 1}), 409, "not_open")
    refused(client.post(f"claims/{past}/submit", json={}), 409, "not_open")
    refused(client.post(f"claims/{past}/suggestions/x", json={"action": "accept"}), 409, "not_open")


def test_a_submitted_claim_keeps_what_the_biller_saw(db: Path) -> None:
    client = start(db)
    submitted = client.post("claims/C021407/submit", json={"confirm_with_findings": True}).json()
    assert submitted["codes"] == ["D06"] and submitted["predicted_code"] == "D06"
    result = change(client, "C021401", units=4)
    assert "C021407" not in result["also_changed"]

    # Another rule set: Harbor's daily maximum, the rule behind the finding, is gone.
    rules = Path(shutil.copytree(BACKEND / "config" / "rules", db.parent / "rules"))
    harbor = rules / "PY02" / "v2.yaml"
    text = harbor.read_text()
    cut = text.index("  - rule_id: PY02-D06-1"), text.index("  - rule_id: PY02-D05-1")
    harbor.write_text(text[: cut[0]] + text[cut[1] :])
    for c in (client, start(db), start(db, rules)):
        assert get(c, "claims/C021407") == submitted
        [row] = get(c, "claims", state="submitted")["items"]
        assert {k: submitted[k] for k in row} == row


def test_resolved_findings_and_accepted_suggestions_are_kept_too(db: Path) -> None:
    client = start(db)
    act(client, "C020537", "units", "accept")
    seen = client.post("claims/C020537/submit", json={"confirm_with_findings": True}).json()
    assert [f["resolved"] for f in seen["findings"]] == [False, True, True]
    assert get(start(db), "claims/C020537") == seen


def test_the_ledger_uses_the_kept_prediction(client: TestClient, pack: Pack) -> None:
    """C021407, submitted as denied, uses no units although a check now would find nothing."""
    client.post("claims/C021407/submit", json={"confirm_with_findings": True})
    change(client, "C021401", units=4)
    edited = [c.model_copy(update={"units": 4}) if c.claim_id == "C021401" else c for c in pack.claims]
    assert pack.checker().check_open(edited, pack.outcomes)["C021407"].findings == []

    denied = pack.outcomes | {"C021407": factories.denied("C021407")}
    for claim_id, result in pack.checker().check_open(edited, denied).items():
        shown = get(client, f"claims/{claim_id}")
        assert [f["id"] for f in shown["findings"] if not f["resolved"]] == [f.finding_id for f in result.findings]


# --- restart ---


def test_work_survives_a_restart_and_a_new_ingest(db: Path) -> None:
    first = start(db)
    act(first, "C020537", "units", "accept")
    act(first, "C020537", "auth_id", "dismiss")
    change(first, "C019627", auth_id="AUTH13920")
    first.post("claims/C019627/submit", json={"confirm_with_findings": True})
    ids = ("C020537", "C019627", "C019010")
    before = [get(first, f"claims/{i}") for i in ids]
    assert [c["state"] for c in before] == ["open", "submitted", "open"]

    assert [get(start(db), f"claims/{i}") for i in ids] == before
    run_ingest(db)
    again = start(db)
    assert [get(again, f"claims/{i}") for i in ids] == before
    assert act(again, "C020537", "units", "undo")["claim"]["units"] == 9
    assert act(again, "C020537", "auth_id", "undo")["claim"]["edits"] == []


# --- payers and documents ---


def test_payers(client: TestClient) -> None:
    payers = get(client, "payers")
    assert [(p["id"], p["rule_count"], p["pending_count"]) for p in payers] == [
        ("PY01", 8, 0), ("PY02", 10, 0), ("PY03", 8, 0),
    ]  # fmt: skip
    harbor = get(client, "payers/PY02")
    texts = {r["id"]: r["text"] for r in harbor["rules"]}
    assert harbor["rule_set_version"] == 2
    assert texts["PY02-D04-3"] == "T1019 needs modifier U3 on weekends"
    assert [(d["kind"], d["rule_count"]) for d in harbor["documents"]] == [("manual", 8), ("bulletin", 2)]


def test_every_quote_is_in_its_document(client: TestClient) -> None:
    seen = 0
    for payer in get(client, "payers"):
        for document in get(client, f"payers/{payer['id']}")["documents"]:
            body = get(client, f"documents/{document['id']}")
            assert body["title"] == document["title"] and len(body["rules"]) == document["rule_count"]
            for rule in body["rules"]:
                assert rule["source"]["quote"] in body["text"]
                seen += 1
    assert seen == 25


def test_learned_rule_shows_its_claims_and_a_remark(client: TestClient) -> None:
    [rule] = [r for r in get(client, "payers/PY03")["rules"] if r["denial_code"] == "D10"]
    assert rule["source"] == {
        "kind": "history",
        "label": "Learned from past denials",
        "claim_count": 41,
        "remark": "Contract amendment 3: services must be billed in whole hours",
    }


# --- errors ---


def test_unknown_things_are_404_and_bad_queries_422(client: TestClient) -> None:
    for path in ("claims/C1", "payers/PY99", "documents/x", "nothing"):
        refused(client.get(path), 404, "not_found")
    refused(client.patch("claims/C1", json={"units": 1}), 404, "not_found")
    refused(client.post("claims/C1/submit", json={}), 404, "not_found")
    refused(client.post("claims/C1/suggestions/x", json={"action": "undo"}), 404, "not_found")
    for query in ("state=lost", "status=lost", "page=0", "page_size=201", "sort=id"):
        refused(client.get(f"claims?{query}"), 422, "invalid_request")
