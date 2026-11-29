"""The loader, the payers' rule sets and their versions."""

from datetime import date
from pathlib import Path
from typing import Any

import pytest
import yaml

from claimcheck.domain import DenialCode
from claimcheck.engine.checker import Checker
from claimcheck.engine.context import Records
from claimcheck.engine.rule_types import RULE_TYPES
from claimcheck.evaluation import HELD_OUT_FROM
from claimcheck.rules import RuleError
from claimcheck.rules.describe import describe
from claimcheck.rules.loader import PayerRules, load_payer
from tests.conftest import BACKEND, Pack

QUOTE = "Claims must be received within 30 days."


def rule(**changes: Any) -> dict[str, Any]:
    values: dict[str, Any] = dict(
        rule_id="R1",
        type="filing_limit",
        denial_code="D03",
        settings={"days": 30},
        source={"document_id": "manual", "quote": QUOTE},
    )
    return values | changes


def load(tmp_path: Path, *rules: dict[str, Any], priority: list[str] = ["D03"], **payer: Any) -> PayerRules:
    folder = tmp_path / "PY"
    folder.mkdir(exist_ok=True)
    (tmp_path / "manual.md").write_text(f"# Manual\n\n{QUOTE} Claims without U2 are denied.")
    documents = [{"id": "manual", "kind": "manual", "title": "Manual"}]
    (folder / "payer.yaml").write_text(yaml.safe_dump({"documents": documents, "priority": priority} | payer))
    (folder / "v1.yaml").write_text(yaml.safe_dump({"rules": list(rules)}))
    return load_payer(folder, tmp_path, {"C1": "Whole hours only", "C0": "Other", "C9": None})


def test_loads(tmp_path: Path) -> None:
    assert load(tmp_path, rule()).active.rules[0].settings == {"days": 30}


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"type": "weekly_limit"}, "unknown rule type"),
        ({"settings": {}}, "setting days: Field required"),
        ({"settings": {"days": 30, "grace": 2}}, "setting grace: Extra inputs"),
        ({"settings": {"days": "30"}}, "setting days"),
        ({"settings": {"days": 0}}, "setting days"),
        ({"type": "units_within_verified_time", "settings": {"rounding": "half"}}, "setting rounding"),
        ({"type": "modifier_required", "settings": {"service": "T9", "modifier": "U2", "when": "always"}}, "service"),
        ({"type": "modifier_required", "settings": {"service": "T1019", "modifier": "u2", "when": "always"}}, "modif"),
        ({"effective_from": "2026-08-01", "effective_to": "2026-07-31"}, "ends before it starts"),
        ({"source": {"document_id": "manual", "quote": "within 31 days"}}, "quote is not in"),
        ({"source": {"document_id": "manual", "quote": QUOTE.lower()}}, "quote is not in"),
        ({"source": {"document_id": "manual", "quote": " "}}, "quote is not in"),
        ({"source": {"document_id": "other", "quote": QUOTE}}, "unknown document"),
        ({"source": {"supporting_claim_ids": ["C1", "C2"]}}, "unknown supporting claims C2"),
        ({"source": {"document_id": "manual", "supporting_claim_ids": ["C1"]}}, "quote is not in"),
        ({"source": {"supporting_claim_ids": ["C1"], "remark": "whole hours only"}}, "remark is on none"),
        ({"source": {"supporting_claim_ids": ["C1"], "remark": "Other"}}, "remark is on none"),
        ({"source": {"document_id": "manual", "quote": QUOTE, "remark": "Other"}}, "remark is on none"),
        ({"source": {}}, "needs a document and quote"),
        ({"denial_code": "D77"}, "denial_code"),
        ({"denial_code": "D04"}, "D04 is missing"),
        ({"until": "2026-08-01"}, "Extra inputs"),
    ],
)
def test_a_bad_rule_stops_the_load(tmp_path: Path, changes: dict[str, Any], message: str) -> None:
    with pytest.raises(RuleError, match=message):
        load(tmp_path, rule(**changes))


def test_duplicate_rule_id_stops_the_load(tmp_path: Path) -> None:
    ended = rule(effective_to="2026-07-31")
    with pytest.raises(RuleError, match="duplicate rule id"):
        load(tmp_path, ended, rule(effective_from="2026-08-01"))


@pytest.mark.parametrize(
    ("first", "second", "ok"),
    [
        ({"effective_to": "2026-07-31"}, {"effective_from": "2026-08-01"}, True),
        ({"effective_to": "2026-08-01"}, {"effective_from": "2026-08-01"}, False),
        ({}, {"effective_from": "2026-08-01"}, False),
        ({"effective_from": "2026-08-01"}, {"effective_to": "2026-07-31"}, True),
        ({}, {}, False),
    ],
)
def test_two_rules_of_one_type_on_one_date_conflict(
    tmp_path: Path, first: dict[str, str], second: dict[str, str], ok: bool
) -> None:
    rules = [rule(**first), rule(rule_id="R2", settings={"days": 45}, **second)]
    if ok:
        load(tmp_path, *rules)
    else:
        with pytest.raises(RuleError, match="R1 and R2: conflict"):
            load(tmp_path, *rules)


@pytest.mark.parametrize(
    ("when", "service", "ok"),
    [
        (("weekday", "weekend"), "T1019", True),
        (("weekday", "weekday"), "T1019", False),
        (("always", "weekend"), "T1019", False),
        (("always", "always"), "T1005", True),
    ],
)
def test_modifier_rules_conflict_only_if_one_claim_falls_under_both(
    tmp_path: Path, when: tuple[str, str], service: str, ok: bool
) -> None:
    rules = [
        rule(rule_id=f"R{w}", type="modifier_required", settings={"service": s, "modifier": f"U{w}", "when": when[w]})
        for w, s in enumerate(["T1019", service])
    ]
    if ok:
        load(tmp_path, *rules)
    else:
        with pytest.raises(RuleError, match="conflict"):
            load(tmp_path, *rules)


def test_every_code_needs_one_place_in_the_priority_order(tmp_path: Path) -> None:
    with pytest.raises(RuleError, match="twice"):
        load(tmp_path, rule(), priority=["D03", "D03"])


def test_active_version_is_configuration_and_defaults_to_the_latest(tmp_path: Path) -> None:
    load(tmp_path, rule())
    (tmp_path / "PY" / "v2.yaml").write_text(yaml.safe_dump({"rules": [rule(settings={"days": 45})]}))
    assert load(tmp_path, rule()).active.version == 2
    assert load(tmp_path, rule(), active_version=1).active.version == 1
    with pytest.raises(RuleError, match="no rule set version 3"):
        load(tmp_path, rule(), active_version=3)


def test_a_remark_must_be_on_a_supporting_claim(tmp_path: Path) -> None:
    source = {"supporting_claim_ids": ["C0", "C1"], "remark": "Whole hours only"}
    assert load(tmp_path, rule(source=source)).active.rules[0].source.remark == "Whole hours only"


# The real rule sets


def test_every_payer_loads_in_both_versions(pack: Pack) -> None:
    assert {p: sorted(r.versions) for p, r in pack.payers.items()} == {p: [1, 2] for p in ("PY01", "PY02", "PY03")}
    assert {r.active.version for r in pack.payers.values()} == {2}


def test_every_rule_type_is_used() -> None:
    used = {
        r["type"]
        for path in (BACKEND / "config" / "rules").glob("*/v*.yaml")
        for r in yaml.safe_load(path.read_text())["rules"]
    }
    assert used == set(RULE_TYPES)


@pytest.mark.parametrize(
    ("payer", "ended", "added"),
    [
        ("PY01", {"PY01-D03-1": date(2026, 7, 31)}, {"PY01-D03-2": date(2026, 8, 1)}),
        (
            "PY02",
            {"PY02-D04-1": date(2026, 8, 31)},
            {"PY02-D04-2": date(2026, 9, 1), "PY02-D04-3": date(2026, 9, 1)},
        ),
        ("PY03", {}, {"PY03-D10-1": date(2026, 7, 1)}),
    ],
)
def test_version_2_only_ends_and_adds(
    pack: Pack, payer: str, ended: dict[str, date], added: dict[str, date]
) -> None:
    v1, v2 = ({r.rule_id: r for r in pack.payers[payer].versions[n].rules} for n in (1, 2))
    assert {k: r.effective_from for k, r in v2.items() if k not in v1} == added
    changed = {k: v2[k] for k in v1 if v1[k] != v2[k]}
    assert {k: r.effective_to for k, r in changed.items()} == ended
    for k, r in changed.items():
        assert r == v1[k].model_copy(update={"effective_to": r.effective_to})


@pytest.mark.parametrize(
    ("payer", "code", "first_day"),
    [
        ("PY01", DenialCode.D03, date(2026, 8, 1)),
        ("PY02", DenialCode.D04, date(2026, 9, 1)),
        ("PY03", DenialCode.D10, date(2026, 7, 1)),
    ],
)
def test_versions_differ_only_where_the_change_applies(
    pack: Pack, payer: str, code: DenialCode, first_day: date
) -> None:
    rule_sets = [p.versions[1] if p.payer_id == payer else p.active for p in pack.payers.values()]
    before = Checker(Records(pack.visits, pack.authorizations), rule_sets).check_all(pack.claims, pack.outcomes)
    direct = 0
    for c in pack.claims:
        old, new = ({f.rule.denial_code for f in r[c.claim_id].findings} for r in (before, pack.results))
        if old == new:
            continue
        assert c.payer_id == payer
        if code in old ^ new:
            direct += 1
            assert c.date_of_service >= first_day
            if payer == "PY02":
                assert c.service_code == "T1019" and c.date_of_service.weekday() >= 5
        # A claim now paid or denied changes what is left for later ones: only D02 and D06 may follow.
        assert (old ^ new) - {code} <= {DenialCode.D02, DenialCode.D06}
    assert direct > 0


def test_the_learned_rule_rests_on_older_denied_claims_only(pack: Pack) -> None:
    rules = [r for p in pack.payers.values() for r in p.active.rules if r.source.document_id is None]
    claims = {c.claim_id: c for c in pack.past}
    assert [r.rule_id for r in rules] == ["PY03-D10-1"]
    support = rules[0].source.supporting_claim_ids
    assert len(support) == 41
    assert rules[0].source.remark == "Contract amendment 3: services must be billed in whole hours"
    for claim_id in support:
        c, outcome = claims[claim_id], pack.outcomes[claim_id]
        assert c.submitted_date < HELD_OUT_FROM
        assert c.payer_id == "PY03" and c.units % 4 and c.date_of_service >= date(2026, 7, 1)
        assert "hour" in (outcome.remark or "")


def test_no_payer_names_in_code(pack: Pack) -> None:
    words = {"py01", "py02", "py03", "northwind", "harbor", "summit"}
    for path in (BACKEND / "src").rglob("*.py"):
        assert not [w for w in words if w in path.read_text().lower()], path


def test_rule_types_document_is_up_to_date() -> None:
    document = BACKEND.parent / "context" / "rule_types.md"
    assert document.read_text() == describe(), "run `uv run rule-types`"
