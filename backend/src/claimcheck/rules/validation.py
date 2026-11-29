"""Checks on rules before they may be used. Each returns the problems found, as text for a person.

Separate functions, so a proposed rule can be checked the same way as a loaded one.
"""

from collections.abc import Mapping
from itertools import combinations

from pydantic import ValidationError

from claimcheck.domain import Rule, RuleSet, SourceDocument
from claimcheck.engine.rule_types import RULE_TYPES


def settings_problems(rule: Rule) -> list[str]:
    """The type exists, its settings fit its schema, and the dates are in order."""
    if rule.type not in RULE_TYPES:
        return [f"{rule.rule_id}: unknown rule type {rule.type!r}"]
    problems = []
    try:
        RULE_TYPES[rule.type].settings(rule)
    except ValidationError as e:
        problems += [f"{rule.rule_id}: setting {'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors()]
    if rule.effective_from and rule.effective_to and rule.effective_to < rule.effective_from:
        problems.append(f"{rule.rule_id}: ends before it starts")
    return problems


def source_problems(
    rule: Rule, documents: Mapping[str, SourceDocument], past_remarks: Mapping[str, str | None]
) -> list[str]:
    """The quote is in the document and the remark on a supporting claim, character for character,
    and the supporting claims exist."""
    source, problems = rule.source, []
    if source.document_id is not None or source.quote is not None:
        document = documents.get(source.document_id or "")
        if document is None:
            problems.append(f"{rule.rule_id}: unknown document {source.document_id!r}")
        elif not (quote := source.quote or "").strip() or quote not in document.text:
            problems.append(f"{rule.rule_id}: quote is not in {document.document_id}: {source.quote!r}")
    unknown = [c for c in source.supporting_claim_ids if c not in past_remarks]
    if unknown:
        problems.append(f"{rule.rule_id}: unknown supporting claims {', '.join(unknown)}")
    if source.remark is not None and source.remark not in {past_remarks.get(c) for c in source.supporting_claim_ids}:
        problems.append(f"{rule.rule_id}: remark is on none of the supporting claims: {source.remark!r}")
    return problems


def conflicts(rules: list[Rule]) -> list[str]:
    """Same id twice, or two rules of one type that a single claim on a single date would fall under.

    Needs rules whose settings are valid.
    """
    problems = []
    for a, b in combinations(rules, 2):
        if a.rule_id == b.rule_id:
            problems.append(f"{a.rule_id}: duplicate rule id")
        elif a.type == b.type and _share_a_date(a, b):
            rule_type = RULE_TYPES[a.type]
            if rule_type.overlaps(rule_type.settings(a), rule_type.settings(b)):
                problems.append(f"{a.rule_id} and {b.rule_id}: conflict, both active on the same date")
    return problems


def priority_problems(rule_set: RuleSet) -> list[str]:
    """Every code the rules can give has its place in the payer's order, once."""
    missing = sorted({r.denial_code for r in rule_set.rules} - set(rule_set.priority))
    problems = [f"priority: {code} is missing" for code in missing]
    if len(set(rule_set.priority)) != len(rule_set.priority):
        problems.append("priority: a code is listed twice")
    return problems


def _share_a_date(a: Rule, b: Rule) -> bool:
    a_before_b = a.effective_to and b.effective_from and a.effective_to < b.effective_from
    b_before_a = b.effective_to and a.effective_from and b.effective_to < a.effective_from
    return not (a_before_b or b_before_a)
