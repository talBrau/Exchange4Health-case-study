"""`uv run evaluate-reader`: compares what the AI reader proposes with the handwritten rules, as markdown.

Calls the real model, once per case. Never part of the tests.
"""

import argparse
import sys
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

import yaml

from claimcheck.authoring import ModelError, Reading, apply, read_document
from claimcheck.authoring.claude import KEY, MODEL, ask_claude, has_key
from claimcheck.authoring.reader import Model
from claimcheck.domain import Claim, DocumentKind, Outcome, ProposalResult, Rule, RuleSet, SourceDocument
from claimcheck.engine.checker import Checker
from claimcheck.engine.context import Records
from claimcheck.engine.rule_types import RULE_TYPES
from claimcheck.ingestion import Ingested, PayerDirectory, ingest
from claimcheck.rules import PayerRules, conflicts, load_payers, settings_problems


@dataclass(frozen=True)
class ReaderCase:
    name: str
    document: SourceDocument
    current: RuleSet
    """What the reader is given."""
    expected: RuleSet
    """The answer key: never given to the reader."""
    expected_result: ProposalResult
    expected_message: bool = False
    """Part of the document, or all of it, fits no rule type."""


@dataclass(frozen=True)
class Verdict:
    """How a reading differs from the answer key."""

    differences: list[str]
    changed_claims: list[str] | None
    """Claims whose findings differ between the two rule sets. None: could not be, or need not be, run."""

    @property
    def same(self) -> bool:
        return not self.differences and not self.changed_claims


def key_cases(payers: Mapping[str, PayerRules]) -> list[ReaderCase]:
    """Manual and no rules → version 1. Version 1 and the bulletin → version 2."""
    cases = []
    for payer in payers.values():
        first = payer.versions[1]
        for document in payer.documents.values():
            manual = document.kind == DocumentKind.MANUAL
            current = first.model_copy(update={"version": 0, "rules": []}) if manual else first
            expected = first if manual else payer.versions[2]
            cases.append(
                ReaderCase(document.document_id, document, current, expected, ProposalResult.RULE_CHANGE)
            )
    return cases


def invented_cases(path: Path) -> list[ReaderCase]:
    cases = []
    for entry in yaml.safe_load(path.read_text(encoding="utf-8")):
        rules = [Rule.model_validate(r) for r in entry["rules"]]
        current = RuleSet(payer_id="PX", version=1, priority=sorted({r.denial_code for r in rules}), rules=rules)
        document = SourceDocument(
            document_id="PX_document",
            kind=DocumentKind.BULLETIN,
            payer_id="PX",
            title=entry["title"],
            text=entry["text"],
        )
        expected = current.model_copy(
            update={"rules": [Rule.model_validate(r) for r in entry.get("expected_rules", entry["rules"])]}
        )
        cases.append(
            ReaderCase(
                entry["name"],
                document,
                current,
                expected,
                ProposalResult(entry["expected"]),
                entry.get("message", False),
            )
        )
    return cases


def describe_rule(rule: Rule) -> str:
    """What is compared: not ids, nor which words are quoted."""
    if settings_problems(rule):
        settings = f"unreadable settings {rule.settings}"
    else:
        values = RULE_TYPES[rule.type].settings(rule).model_dump(mode="json")
        settings = ", ".join(f"{k}={v}" for k, v in sorted(values.items())) or "no settings"
    dates = f"{rule.effective_from or 'always'} to {rule.effective_to or 'open'}"
    return f"{rule.type} ({settings}), {dates}, {rule.denial_code}"


def compare(reading: Reading, case: ReaderCase, claims: list[Claim], data: Ingested) -> Verdict:
    differences = [f"check {c.name} failed: {c.message}" for c in reading.checks if not c.ok]
    proposal = reading.proposal
    if proposal is None:
        return Verdict(["no proposal", *differences], None)
    if proposal.result != case.expected_result:
        differences.append(f"result: {proposal.result}, expected {case.expected_result}")
    if case.expected_message and not proposal.message:
        differences.append("does not say that a rule type is missing")
    if proposal.message and not case.expected_message:
        differences.append(f"says a rule type is missing: {proposal.message}")
    proposed = apply(proposal, case.current)
    got, expected = ([describe_rule(r) for r in rules] for rules in (proposed.rules, case.expected.rules))
    differences += [f"missing: {r}" for r in expected if r not in got]
    differences += [f"extra: {r}" for r in got if r not in expected]
    runnable = not any(map(settings_problems, proposed.rules)) and not conflicts(proposed.rules)
    if not runnable or not claims:
        return Verdict(differences, None)
    outcomes = {o.claim_id: o for o in data.outcomes}
    return Verdict(differences, changed_claims(proposed, case.expected, claims, outcomes, data))


def changed_claims(
    proposed: RuleSet, expected: RuleSet, claims: list[Claim], outcomes: Mapping[str, Outcome], data: Ingested
) -> list[str]:
    """Compares our findings under the two rule sets. Outcomes only feed the ledger; nothing is scored."""
    records = Records(data.visits, data.authorizations)
    found = []
    for rule_set in (proposed, expected):
        results = Checker(records, [rule_set]).check_all(claims, outcomes)
        found.append({i: {(f.rule.type, f.rule.denial_code) for f in r.findings} for i, r in results.items()})
    return [claim_id for claim_id in found[0] if found[0][claim_id] != found[1][claim_id]]


def evaluate(cases: list[ReaderCase], model: Model, data: Ingested) -> str:
    lines, same = [], 0
    for case in cases:
        lines += [f"## {case.name}", ""]
        try:
            reading = read_document(case.document, case.current, model)
        except ModelError as e:
            lines += [f"**NO ANSWER**: {e}", ""]
            continue
        claims = [c for c in data.claims if c.payer_id == case.document.payer_id]
        verdict = compare(reading, case, claims, data)
        same += verdict.same
        lines += ["**SAME** as the answer key." if verdict.same else "**DIFFERENT** from the answer key:"]
        lines += [f"- {d}" for d in verdict.differences]
        lines += [f"- note, {c.name}: {c.message}" for c in reading.checks if c.ok and c.message]
        if verdict.changed_claims is not None:
            ids = verdict.changed_claims
            shown = f": {', '.join(ids[:10])}{' …' if len(ids) > 10 else ''}" if ids else ""
            lines.append(f"- claims with different findings: {len(ids)} of {len(claims)}{shown}")
        elif claims:
            lines.append("- claims with different findings: not run")
        lines += ["", "Proposed:", "", "```json", reading.answer, "```", ""]
    return "\n".join([f"{same} of {len(cases)} readings are the same as the answer key.", "", *lines])


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", type=Path, default=Path("../data"), help="data pack folder")
    parser.add_argument("--config", type=Path, default=Path("config"), help="config folder")
    args = parser.parse_args(argv)

    data = ingest(args.data, PayerDirectory.from_file(args.config / "payers.yaml"))
    payers = load_payers(args.config / "rules", args.data / "payers", {o.claim_id: o.remark for o in data.outcomes})
    cases = key_cases(payers) + invented_cases(args.config / "reader_cases.yaml")
    print("# AI reader evaluation\n")
    if not has_key():
        print(f"**NOT RUN**: {KEY} is not set. No score.\n\nCases that would be read:\n")
        print("\n".join(f"- {c.name}" for c in cases))
        sys.exit(1)
    print(f"Model: {MODEL}, one run.\n")
    print(evaluate(cases, ask_claude, data))
