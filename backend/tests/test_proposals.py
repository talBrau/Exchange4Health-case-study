"""Bulletins and proposals, with a fake model, on the real data pack. Most start where the demo starts:
Harbor (PY02) on version 1, its bulletin not known yet."""

import json
import shutil
import sqlite3
import threading
from collections.abc import Callable, Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import anthropic
import pytest
import yaml
from fastapi.testclient import TestClient

import claimcheck.api.app as app_module
from claimcheck.authoring import ModelError
from claimcheck.authoring.claude import KEY, ask_claude
from claimcheck.domain import ProposalResult
from claimcheck.engine.checker import Checker
from claimcheck.evaluation.reader import ReaderCase
from claimcheck.rules import RuleFiles
from claimcheck.service.proposals import ProposalService
from claimcheck.storage import ProposalStore
from tests.conftest import BACKEND, DATA, Pack
from tests.test_api import Json, act, all_open, change, get, imported_db, refused, run_ingest, start
from tests.test_authoring import answer, perfect

__all__ = ["imported_db"]

BULLETIN = (DATA / "payers" / "PY02_harbor_bulletin_2026-08.md").read_text(encoding="utf-8")
NEW: Json = {"payer_id": "PY02", "title": "Provider Notice 2026-08", "text": BULLETIN}
QUOTE = "Weekday T1019 continues to use U2."


@pytest.fixture
def db(imported_db: Path, tmp_path: Path) -> Path:
    """The demo's start."""
    db = Path(shutil.copy(imported_db, tmp_path / "demo.db"))
    committed = RuleFiles(BACKEND / "config" / "rules", DATA / "payers")
    committed.copy_to(db.with_suffix(".rules") / "0").go_back("PY02", 1)
    return db


@pytest.fixture
def correct(pack: Pack) -> str:
    """The answer that gives the committed version 2."""
    harbor = pack.payers["PY02"]
    document = harbor.documents["PY02_harbor_bulletin_2026-08"]
    result = ProposalResult.RULE_CHANGE
    return perfect(ReaderCase("", document, harbor.versions[1], harbor.versions[2], result))


@pytest.fixture
def client(db: Path, correct: str) -> Iterator[TestClient]:
    with start(db, model=lambda _: correct) as client:
        yield client


def upload(client: TestClient, **fields: str) -> str:
    response = client.post("bulletins", json=NEW | fields)
    assert response.status_code == 201, response.text
    return str(response.json()["proposal_id"])


def decide(client: TestClient, proposal_id: str, **body: object) -> Json:
    response = client.post(f"proposals/{proposal_id}/decision", json=body or {"action": "approve"})
    assert response.status_code == 200, response.text
    result: Json = response.json()
    return result


def approve_fails(client: TestClient, proposal_id: str, status: int, code: str) -> str:
    body = {"action": "approve"}
    return refused(client.post(f"proposals/{proposal_id}/decision", json=body), status, code)


def checks(proposal: Json) -> dict[str, bool]:
    return {c["name"]: c["ok"] for c in proposal["checks"]}


def everything(client: TestClient) -> list[Json]:
    """All a screen can show."""
    claims = [get(client, f"claims/{r['id']}") for r in all_open(client)]
    payers = [get(client, "payers"), *(get(client, f"payers/{p}") for p in ("PY01", "PY02", "PY03"))]
    return [*claims, *payers, get(client, "proposals")]


def disk(db: Path) -> dict[str, bytes]:
    folders = [db.with_suffix(".rules"), BACKEND / "config", DATA]
    return {str(p): p.read_bytes() for folder in folders for p in folder.rglob("*") if p.is_file()}


# --- the demo ---


def test_the_start_has_version_1_and_no_bulletin(client: TestClient) -> None:
    harbor = get(client, "payers/PY02")
    assert harbor["rule_set_version"] == 1 and len(harbor["rules"]) == 8
    assert [d["id"] for d in harbor["documents"]] == ["PY02_harbor_provider_manual"]
    assert get(client, "payers/PY01")["rule_set_version"] == 2
    refused(client.get("documents/PY02_harbor_bulletin_2026-08"), 404, "not_found")


def test_approving_the_correct_proposal_gives_the_findings_of_the_committed_version_2(
    client: TestClient, imported_db: Path, tmp_path: Path
) -> None:
    proposal_id = upload(client)
    document_id = get(client, f"proposals/{proposal_id}")["document"]["id"]
    before = {r["id"]: r for r in all_open(client)}
    result = decide(client, proposal_id)
    with start(Path(shutil.copy(imported_db, tmp_path / "committed.db"))) as committed:

        def findings(c: TestClient, claim_id: str) -> Any:
            detail = get(c, f"claims/{claim_id}")
            # The order of the rules in the file, and the generated document id, are the only differences.
            for f in detail["findings"]:
                if f["source"].get("document_id") == document_id:
                    f["source"]["document_id"] = "PY02_harbor_bulletin_2026-08"
            detail["findings"].sort(key=lambda f: f["id"])
            detail["codes"].sort()
            return detail

        for claim_id in before:
            assert findings(client, claim_id) == findings(committed, claim_id)
    assert len(before) == 546
    changed = [i for i, r in before.items() if r["codes"] != get(client, f"claims/{i}")["codes"]]
    assert changed and set(changed) <= set(result["changed_claims"])


# --- upload ---


def test_a_proposal_shows_all_a_person_needs(client: TestClient) -> None:
    proposal = get(client, f"proposals/{upload(client)}")
    assert (proposal["status"], proposal["result"], proposal["can_approve"]) == ("pending", "rule_change", True)
    assert proposal["summary"] == (
        "Ends: T1019 needs modifier U2. "
        "Adds: T1019 needs modifier U2 on weekdays; T1019 needs modifier U3 on weekends."
    )
    assert len(proposal["quotes"]) == 3 and all(q in proposal["document"]["text"] for q in proposal["quotes"])
    assert proposal["ends"][0]["effective_to"] == "2026-08-31"
    assert checks(proposal) == {
        "schema_valid": True, "quote_found": True, "no_conflict": True, "no_gap": True, "priority_known": True,
        "up_to_date": True,
    }  # fmt: skip
    affected = {a["claim_id"]: a for a in proposal["affected"]}
    assert affected["C019445"] == {
        "claim_id": "C019445", "before": ["D04"], "after": [], "fix_before": ["modifier U2"], "fix_after": [],
    }  # fmt: skip
    [listed] = get(client, "proposals", status="pending")
    assert listed["summary"] == proposal["summary"] and listed["title"] == NEW["title"]
    assert [p["pending_count"] for p in get(client, "payers")] == [0, 1, 0]
    document = get(client, f"documents/{proposal['document']['id']}")
    assert document["proposal"]["id"] == proposal["id"] and document["rules"] == []


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("text", ""), ("text", " \n\t"), ("text", "x" * 50_001), ("text", "a\x00b"), ("text", 3),
        ("text", "\ud800"), ("title", "\ud800"), ("title", ""), ("title", "  "), ("title", "x" * 121),
        ("title", "two\nlines"), ("title", "a‮b"), ("more", "x"),
    ],
)  # fmt: skip
def test_unreadable_uploads_are_refused(client: TestClient, field: str, value: object) -> None:
    body = json.dumps(NEW | {field: value})
    refused(client.post("bulletins", content=body, headers={"Content-Type": "application/json"}), 422, "invalid_request")
    assert get(client, "proposals") == []


def test_unknown_payer(client: TestClient) -> None:
    refused(client.post("bulletins", json=NEW | {"payer_id": "../PY02"}), 404, "not_found")


def test_a_title_never_becomes_a_path_and_windows_line_ends_are_found_again(db: Path) -> None:
    quote = "The daily limit\nis withdrawn from 1 September 2026."
    end = {"rule_id": "PY02-D06-1", "effective_to": "2026-08-31", "quote": quote}
    with start(db, model=lambda _: answer(ends=[end])) as client:
        before = {Path(p).name for p in disk(db)}
        title = "../../x: {a: [b] 'c' \"d\" # <script>"
        proposal_id = upload(client, title=title, text="﻿Notice\r\n\r\n" + quote.replace("\n", "\r\n"))
        assert decide(client, proposal_id)["rule_set_version"] == 2
        document_id = get(client, f"proposals/{proposal_id}")["document"]["id"]
        assert {Path(p).name for p in disk(db)} - before == {f"{document_id}.md"}
    with start(db) as again:
        assert get(again, f"documents/{document_id}")["title"] == title


def test_the_same_text_twice(client: TestClient) -> None:
    first = upload(client)
    same = NEW | {"title": "Other", "text": BULLETIN.replace("\n", "\r\n") + "\n"}
    assert NEW["title"] in refused(client.post("bulletins", json=same), 409, "duplicate")
    manual = (DATA / "payers" / "PY02_harbor_provider_manual.md").read_text(encoding="utf-8")
    refused(client.post("bulletins", json=NEW | {"text": manual}), 409, "duplicate")
    decide(client, first, action="reject")
    second = upload(client)
    decide(client, second)
    refused(client.post("bulletins", json=NEW), 409, "duplicate")


def test_the_other_screens_work_while_the_ai_reads(db: Path, correct: str) -> None:
    reading, go_on = threading.Event(), threading.Event()

    def slow(_: object) -> str:
        reading.set()
        assert go_on.wait(20)
        return correct

    with start(db, model=slow) as client:
        answers: list[Any] = []
        thread = threading.Thread(target=lambda: answers.append(client.post("bulletins", json=NEW)))
        thread.start()
        assert reading.wait(20)
        assert change(client, "C020537", modifier="U2")["claim"]["modifier"] == "U2"
        refused(client.post("bulletins", json=NEW), 409, "being_read")
        assert get(client, "proposals") == []
        go_on.set()
        thread.join()
        assert answers[0].status_code == 201
        assert get(client, "claims/C020537")["modifier"] == "U2" and len(get(client, "proposals")) == 1


@pytest.mark.parametrize(
    ("code", "status", "says"),
    [
        ("no_key", 503, "ANTHROPIC_API_KEY"), ("refused", 502, "refused"), ("cut_off", 502, "in parts"),
        ("timeout", 504, "in time"), ("unavailable", 502, "Try again"),
    ],
)  # fmt: skip
def test_model_errors_are_clear_and_store_nothing(
    db: Path, correct: str, code: str, status: int, says: str
) -> None:
    errors = [ModelError("why", code)]

    def model(_: object) -> str:
        if errors:
            raise errors.pop()
        return correct

    with start(db, model=model) as client:
        assert says in refused(client.post("bulletins", json=NEW), status, code)
        assert get(client, "proposals") == []
        upload(client)  # The same text can be tried again.


def test_without_a_key(db: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(KEY, raising=False)
    with start(db, model=ask_claude) as client:
        assert KEY in refused(client.post("bulletins", json=NEW), 503, "no_key")


@pytest.mark.parametrize(
    ("error", "code"),
    [
        (anthropic.APITimeoutError(request=None), "timeout"),  # type: ignore[arg-type]
        (type("ReadTimeout", (OSError,), {})("secret"), "timeout"),
        (ConnectionResetError("secret"), "unavailable"),
    ],
)
def test_a_lost_connection_is_a_clear_error(
    db: Path, monkeypatch: pytest.MonkeyPatch, error: Exception, code: str
) -> None:
    def fail(**_: object) -> None:
        raise error

    monkeypatch.setenv(KEY, "test")
    messages = SimpleNamespace(stream=fail)
    monkeypatch.setattr(anthropic, "Anthropic", lambda **_: SimpleNamespace(messages=messages))
    with start(db, model=ask_claude) as client:
        status = 504 if code == "timeout" else 502
        assert "secret" not in refused(client.post("bulletins", json=NEW), status, code)


@pytest.mark.parametrize("text", ["not json", "{}", '{"adds": [{"type": "magic"}], "ends": [], "unsupported": []}'])
def test_an_unreadable_answer_stores_nothing(db: Path, text: str) -> None:
    with start(db, model=lambda _: text) as client:
        refused(client.post("bulletins", json=NEW), 502, "unreadable_answer")
        assert get(client, "proposals") == []


# --- proposals that cannot be approved, or only with care ---


def test_no_change_and_new_type_can_only_be_closed(db: Path) -> None:
    unsupported = [{"quote": QUOTE, "reason": "No type for that."}]
    for text, result in [(answer(), "no_change"), (answer(unsupported=unsupported), "new_type_needed")]:
        with start(db, model=lambda _, text=text: text) as client:  # type: ignore[misc]
            proposal_id = upload(client)
            proposal = get(client, f"proposals/{proposal_id}")
            assert (proposal["result"], proposal["can_approve"], proposal["affected"]) == (result, False, None)
            assert proposal["quotes"] == ([QUOTE] if result == "new_type_needed" else [])
            approve_fails(client, proposal_id, 409, "cannot_approve")
            decide(client, proposal_id, action="reject")


def test_a_rule_that_already_exists_is_named(db: Path, correct: str) -> None:
    answers = [answer(), answer(), correct]
    with start(db, model=lambda _: answers.pop()) as client:
        decide(client, upload(client))
        # Pasted: no markup, other line breaks.
        again = get(client, f"proposals/{upload(client, text=BULLETIN.replace('*', '').replace('. ', '.  '))}")
        assert (again["result"], again["existing"]) == (
            "no_change",
            ["T1019 on weekdays needs U2. From Sep 1, 2026.", "T1019 on weekends needs U3. From Sep 1, 2026."],
        )
        other = get(client, f"proposals/{upload(client, text='Our phone number has changed.')}")
        assert (other["result"], other["existing"]) == ("no_change", [])


def test_a_wrong_answer_is_shown_and_cannot_be_approved(db: Path, correct: str) -> None:
    wrong = json.loads(correct)
    wrong["adds"][0] |= {"settings": {"days": []}, "quote": "not there"}
    wrong["ends"].append({"rule_id": "PY02-D77-1", "effective_to": "2026-08-31", "quote": "Subject"})
    with start(db, model=lambda _: json.dumps(wrong)) as client:
        proposal_id = upload(client)
        proposal = get(client, f"proposals/{proposal_id}")
        assert not {"schema_valid", "quote_found", "no_conflict"} & {n for n, ok in checks(proposal).items() if ok}
        assert proposal["affected"] is None and [r["id"] for r in proposal["ends"]] == ["PY02-D04-1"]
        assert "PY02-D77-1" in approve_fails(client, proposal_id, 409, "cannot_approve")


def test_ok_checks_with_a_message_are_shown_and_do_not_block(db: Path, correct: str) -> None:
    late = json.loads(correct)
    for add in late["adds"]:
        add["effective_from"] = "2026-10-01"
    late["adds"].append(
        {"type": "filing_limit", "settings": {"days": 45}, "effective_from": None, "effective_to": None, "quote": QUOTE}
    )
    with start(db, model=lambda _: json.dumps(late)) as client:
        proposal_id = upload(client)
        proposal = get(client, f"proposals/{proposal_id}")
        messages = {c["name"]: c["message"] for c in proposal["checks"] if c["message"]}
        assert set(messages) == {"no_gap", "priority_known"} and proposal["can_approve"]
        decide(client, proposal_id)
        rules_dir = db.with_suffix(".rules") / "1" / "rules" / "PY02"
        assert "- D03" in (rules_dir / "payer.yaml").read_text() and (rules_dir / "v2.yaml").exists()


def test_a_proposal_decided_before_changes_existed_still_shows_them(client: TestClient, db: Path) -> None:
    proposal_id = upload(client)
    decide(client, proposal_id)
    shown = get(client, f"proposals/{proposal_id}")
    with sqlite3.connect(db) as other:
        [[saved]] = other.execute("SELECT shown FROM proposals").fetchall()
        old = {k: v for k, v in json.loads(saved).items() if k not in ("changes", "quotes", "ends", "adds")}
        other.execute("UPDATE proposals SET shown = ?", (json.dumps(old),))
    with start(db) as again:
        assert get(again, f"proposals/{proposal_id}") == shown
        assert get(again, "payers/PY02")["history"][0]["approval"]
        assert shown["changes"][0]["parts"][1]["text"] == "U2 stays on weekdays."


# --- affected claims ---


def test_affected_respects_edits_and_submissions_and_changes_nothing(client: TestClient, db: Path) -> None:
    proposal_id = upload(client)

    def affected() -> dict[str, Json]:
        return {a["claim_id"]: a for a in get(client, f"proposals/{proposal_id}")["affected"]}

    first = affected()
    edited, submitted = "C019445", "C019459"
    assert {edited, submitted} <= set(first)
    modifier = get(client, f"claims/{edited}")["suggestions"][0]["proposed"]
    act(client, edited, "modifier", "accept")
    assert affected()[edited]["before"] == [] and affected()[edited]["after"] == ["D04"] and modifier == "U2"
    client.post(f"claims/{submitted}/submit", json={"confirm_with_findings": True})
    kept = get(client, f"claims/{submitted}")
    before, files = everything(client), disk(db)
    assert submitted not in affected()
    assert (everything(client), disk(db)) == (before, files)
    changed = decide(client, proposal_id)["changed_claims"]
    assert edited in changed and submitted not in changed
    assert get(client, f"claims/{submitted}") == kept
    assert get(client, f"claims/{edited}")["codes"] == ["D04"]


def test_an_outdated_proposal_is_described_by_the_rules_the_ai_read(client: TestClient) -> None:
    first, second = upload(client), upload(client, text=BULLETIN + "\nOnce more.")
    described = get(client, f"proposals/{second}")["changes"]
    decide(client, first)
    outdated = get(client, f"proposals/{second}")
    assert outdated["changes"] == described and not checks(outdated)["up_to_date"] and outdated["affected"] is None


def test_a_missing_weekday_half_is_said_and_does_not_block(db: Path, correct: str) -> None:
    half = json.loads(correct)
    half["adds"] = [a for a in half["adds"] if a["settings"]["when"] == "weekend"]
    with start(db, model=lambda _: json.dumps(half)) as client:
        proposal = get(client, f"proposals/{upload(client)}")
        assert proposal["changes"][0]["gaps"] == ["Weekdays: no modifier rule for T1019 from Sep 1, 2026."]
        assert proposal["can_approve"] and next(c for c in proposal["checks"] if c["name"] == "no_gap")["message"] is None


# --- approve and reject ---


def test_approve_is_recorded_and_survives_restart_and_ingest(client: TestClient, db: Path) -> None:
    proposal_id = upload(client)
    committed = disk(db)
    result = decide(client, proposal_id, action="approve")
    assert {p: b for p, b in disk(db).items() if p in committed} == committed
    proposal = result["proposal"]
    assert (proposal["status"], proposal["can_approve"], result["rule_set_version"]) == ("approved", False, 2)
    decision = proposal["decision"]
    assert decision["rule_set_version"] == 2 and decision["at"].endswith("+00:00")
    assert [a["claim_id"] for a in proposal["affected"]] == result["changed_claims"]

    harbor = get(client, "payers/PY02")
    assert [r["id"] for r in harbor["rules"] if r["proposed_by_ai"]] == ["PY02-D04-2", "PY02-D04-3"]
    newest, oldest = harbor["history"]
    assert newest["approval"] == {"proposal_id": proposal_id, "at": decision["at"]}
    assert [r["id"] for r in newest["adds"]] == ["PY02-D04-2", "PY02-D04-3"]
    assert [(r["id"], r["effective_to"]) for r in newest["ends"]] == [("PY02-D04-1", "2026-08-31")]
    assert oldest["approval"] is None and len(oldest["adds"]) == 8
    assert get(client, "payers")[1]["pending_count"] == 0

    after = everything(client)
    assert everything(start(db)) == after
    run_ingest(db)
    again = start(db)
    assert everything(again) == after and get(again, f"proposals/{proposal_id}") == proposal


def test_a_pending_proposal_survives_restart_and_ingest(client: TestClient, db: Path) -> None:
    proposal_id = upload(client)
    before = get(client, f"proposals/{proposal_id}")
    run_ingest(db)
    assert get(start(db), f"proposals/{proposal_id}") == before


def test_deny_changes_no_rule_and_the_bulletin_can_be_added_again(client: TestClient, db: Path) -> None:
    proposal_id = upload(client)
    before, files = everything(client), disk(db)
    result = decide(client, proposal_id, action="reject")
    assert (result["changed_claims"], result["rule_set_version"]) == ([], 1)
    assert disk(db) == files and everything(client)[:546] == before[:546]
    assert get(start(db), f"proposals/{proposal_id}") == result["proposal"]
    assert decide(client, upload(client))["rule_set_version"] == 2


def test_the_rule_shown_is_the_rule_written(client: TestClient, db: Path) -> None:
    shown = get(client, f"proposals/{upload(client)}")
    decide(client, shown["id"])
    written = yaml.safe_load((db.with_suffix(".rules") / "1" / "rules" / "PY02" / "v2.yaml").read_text())["rules"]
    by_id = {r["rule_id"]: r for r in written}
    for rule in [*shown["ends"], *shown["adds"]]:
        saved = by_id[rule["id"]]
        assert all(saved.get(k) == rule[k] for k in ("settings", "denial_code", "effective_from", "effective_to"))
        assert saved["source"]["quote"] == rule["quote"]


def test_a_database_made_when_proposals_could_be_edited_still_works(
    client: TestClient, db: Path, correct: str
) -> None:
    first = upload(client)
    second = upload(client, text=BULLETIN + "\nOnce more.")
    with sqlite3.connect(db) as other:
        other.execute("ALTER TABLE proposals ADD COLUMN revision INTEGER NOT NULL DEFAULT 0")
    again = start(db, model=lambda _: correct)
    assert get(again, f"proposals/{first}")["can_approve"]
    decide(again, second, action="reject")
    with sqlite3.connect(db) as other:
        [[saved]] = other.execute("SELECT shown FROM proposals WHERE new_version IS NULL AND shown NOT NULL").fetchall()
        old = json.loads(saved) | {"revision": 1, "adds": [{"id": "x"}], "ends": []}
        old["decision"] |= {"reason": "No", "edited": True}
        del old["quotes"]
        other.execute("UPDATE proposals SET shown = ? WHERE shown NOT NULL", (json.dumps(old),))
    assert get(start(db), f"proposals/{second}")["ends"]
    decide(again, upload(again, text=BULLETIN + "\nOnce more."))


@pytest.mark.parametrize("first", [{"action": "approve"}, {"action": "reject"}])
def test_decisions_are_final(client: TestClient, first: Json) -> None:
    proposal_id = upload(client)
    decide(client, proposal_id, **first)
    approve_fails(client, proposal_id, 409, "decided")
    again = {"action": "reject"}
    refused(client.post(f"proposals/{proposal_id}/decision", json=again), 409, "decided")


def test_an_outdated_proposal_cannot_overwrite_newer_rules(client: TestClient, db: Path) -> None:
    first, second = upload(client), upload(client, text=BULLETIN + "\nA second notice.")
    # Both would add rules with the same ids.
    decide(client, first)
    state, files = everything(client), disk(db)
    outdated = get(client, f"proposals/{second}")
    assert not checks(outdated)["up_to_date"] and not checks(outdated)["no_conflict"]
    assert outdated["affected"] is None and not outdated["can_approve"]
    assert "rules changed" in approve_fails(client, second, 409, "cannot_approve")
    assert (everything(client), disk(db)) == (state, files)


def test_outdated_even_when_nothing_collides(db: Path, correct: str) -> None:
    cap = answer(ends=[{"rule_id": "PY02-D06-1", "effective_to": "2026-08-31", "quote": QUOTE}])
    answers = [cap, correct]
    with start(db, model=lambda _: answers.pop()) as client:
        first, second = upload(client), upload(client, text=BULLETIN + "\nA second notice.")
        decide(client, first)
        failed = [n for n, ok in checks(get(client, f"proposals/{second}")).items() if not ok]
        assert failed == ["up_to_date"]
        approve_fails(client, second, 409, "cannot_approve")
        decide(client, second, action="reject")
        answers.append(cap)
        third = upload(client, text=BULLETIN + "\nA second notice.")
        assert decide(client, third)["rule_set_version"] == 3
    with start(db) as again:
        assert [v["version"] for v in get(again, "payers/PY02")["history"]] == [3, 2, 1]


def failing(*_: object, **__: object) -> None:
    raise OSError("disk full")


@pytest.mark.parametrize(
    ("target", "name"),
    [
        (RuleFiles, "copy_to"), (RuleFiles, "add_version"), (app_module, "load_payers"), (Checker, "check_open"),
        (ProposalStore, "decide"), (ProposalService, "_decided"),
    ],
)  # fmt: skip
def test_a_failure_midway_changes_nothing(
    client: TestClient, db: Path, monkeypatch: pytest.MonkeyPatch, target: Any, name: str
) -> None:
    proposal_id = upload(client)
    shown, state, files = get(client, f"proposals/{proposal_id}"), everything(client), disk(db)
    with monkeypatch.context() as patch:
        calls = 0
        real: Callable[..., Any] = getattr(target, name)

        def second_time(*args: Any, **kwargs: Any) -> Any:
            # Looking at the proposal first is also a check.
            nonlocal calls
            calls += 1
            return real(*args, **kwargs) if calls == 1 and name == "check_open" else failing()

        patch.setattr(target, name, second_time)
        approve_fails(client, proposal_id, 500, "approve_failed")
    for c in (client, start(db)):
        assert get(c, f"proposals/{proposal_id}") == shown and everything(c) == state
    assert disk(db) == files
    assert decide(client, proposal_id)["rule_set_version"] == 2


def test_a_failed_commit_and_a_half_written_folder_change_nothing(client: TestClient, db: Path) -> None:
    proposal_id = upload(client)
    state, files = everything(client), disk(db)
    with sqlite3.connect(db) as other:
        other.execute("CREATE TRIGGER no BEFORE UPDATE ON proposals BEGIN SELECT RAISE(ABORT, 'no'); END")
    approve_fails(client, proposal_id, 500, "approve_failed")
    assert (everything(client), disk(db)) == (state, files)
    with sqlite3.connect(db) as other:
        other.execute("DROP TRIGGER no")
    # What a crash just before the decision was saved would leave.
    junk = db.with_suffix(".rules") / "1" / "rules" / "PY02"
    junk.mkdir(parents=True)
    (junk / "v9.yaml").write_text("half")
    again = start(db)
    assert everything(again) == state
    assert decide(again, proposal_id)["rule_set_version"] == 2


def test_without_a_demo_the_committed_rules_are_used_until_an_approval(
    imported_db: Path, tmp_path: Path, correct: str
) -> None:
    db = Path(shutil.copy(imported_db, tmp_path / "claims.db"))
    text = "From 1 January 2027 the daily limit is withdrawn."
    end = answer(ends=[{"rule_id": "PY02-D06-1", "effective_to": "2026-12-31", "quote": text}])
    with start(db, model=lambda _: end) as client:
        refused(client.post("bulletins", json=NEW), 409, "duplicate")  # Harbor's bulletin is already known.
        proposal_id = upload(client, text=text)
        assert not db.with_suffix(".rules").exists()
        assert decide(client, proposal_id)["rule_set_version"] == 3
    shutil.rmtree(db.with_suffix(".rules"))
    with pytest.raises(ValueError, match="is missing"):
        start(db)


def test_a_pinned_older_version_is_not_mistaken_for_the_latest(imported_db: Path, tmp_path: Path, correct: str) -> None:
    db = Path(shutil.copy(imported_db, tmp_path / "claims.db"))
    rules = Path(shutil.copytree(BACKEND / "config" / "rules", tmp_path / "rules"))
    with (rules / "PY02" / "payer.yaml").open("a") as f:
        f.write("\nactive_version: 1\n")
    with start(db, rules, lambda _: correct) as client:
        proposal_id = upload(client, text=BULLETIN + "\nOnce more.")
        assert decide(client, proposal_id)["rule_set_version"] == 3
        assert get(client, "payers/PY02")["rule_set_version"] == 3


def test_unknown_proposals(client: TestClient) -> None:
    refused(client.get("proposals/x"), 404, "not_found")
    approve_fails(client, "x", 404, "not_found")
    refused(client.get("proposals?status=lost"), 422, "invalid_request")


# --- uv run api --demo ---


def test_demo_start_restart_and_reset(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, correct: str) -> None:
    for name in ("config", "data"):
        shutil.copytree(BACKEND / name if name == "config" else DATA, tmp_path / "app" / name)
    monkeypatch.chdir(tmp_path / "app")
    served: list[Any] = []
    monkeypatch.setattr("uvicorn.run", lambda app, **_: served.append(app))
    monkeypatch.setattr(app_module, "ask_claude", lambda _: correct)
    before = disk(Path("claims.db"))

    def run(*args: str) -> TestClient:
        app_module.main(["--data", "data", *args])
        return TestClient(served[-1], base_url="http://test/api/")

    def version(client: TestClient) -> Any:
        return get(client, "payers/PY02")["rule_set_version"]

    first = run("--demo")
    assert version(first) == 1
    assert [get(first, f"payers/{p}")["rule_set_version"] for p in ("PY01", "PY02", "PY03")] == [1, 1, 2]
    ids = [d["id"] for p in ("PY01", "PY02") for d in get(first, f"payers/{p}")["documents"]]
    assert ids == ["PY01_northwind_provider_manual", "PY02_harbor_provider_manual"]
    proposal_id = upload(first)
    decide(first, proposal_id)
    change(first, "C020537", modifier="U2")
    again = run("--demo")
    assert version(again) == 2 and get(again, "claims/C020537")["edits"]
    reset = run("--demo", "--reset")
    assert version(reset) == 1 and get(reset, "proposals") == [] and not get(reset, "claims/C020537")["edits"]
    assert not Path("claims.db").exists() and disk(Path("claims.db")) == before
    for args in (["--demo", "PY02"], ["--reset"]):
        with pytest.raises(SystemExit):
            run(*args)


def test_the_reset_button_goes_back_to_the_demo_start_without_a_restart(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, correct: str
) -> None:
    shutil.copytree(BACKEND / "config", tmp_path / "app" / "config")
    monkeypatch.chdir(tmp_path / "app")
    served: list[Any] = []
    monkeypatch.setattr("uvicorn.run", lambda app, **_: served.append(app))
    monkeypatch.setattr(app_module, "ask_claude", lambda _: correct)
    app_module.main(["--data", str(DATA), "--demo"])
    client = TestClient(served[-1], base_url="http://test/api/")
    start = everything(client)
    decide(client, upload(client))
    upload(client, text=BULLETIN + "\nOnce more.")
    change(client, "C020537", modifier="U2")
    assert client.post("claims/C019627/submit", json={"confirm_with_findings": True}).status_code == 200
    assert get(client, "payers/PY02")["rule_set_version"] == 2

    assert client.post("demo/reset").status_code == 204
    assert get(client, "payers/PY02")["rule_set_version"] == 1
    assert get(client, "claims", state="submitted")["total"] == 0
    assert get(client, "proposals", status="pending") == []
    assert everything(client) == start
    assert sorted(p.name for p in Path().iterdir()) == ["config", "demo.db", "demo.rules"]


def test_without_demo_there_is_no_reset(client: TestClient) -> None:
    refused(client.post("demo/reset"), 404, "not_found")
    assert get(client, "payers/PY02")["rule_set_version"] == 1


def test_the_reading_is_about_the_rules_the_model_was_given(db: Path, correct: str) -> None:
    """Another proposal is approved while the model reads."""
    clients: list[TestClient] = []
    inside = False

    def model(_: object) -> str:
        nonlocal inside
        if not inside:
            inside = True
            decide(clients[0], upload(clients[0], text=BULLETIN + "\nOther."))
        return correct

    with start(db, model=model) as client:
        clients.append(client)
        proposal = get(client, f"proposals/{upload(client)}")
        assert not checks(proposal)["up_to_date"] and not proposal["can_approve"]
        assert get(client, "payers/PY02")["rule_set_version"] == 2
