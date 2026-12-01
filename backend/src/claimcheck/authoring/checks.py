"""Code's checks on a proposal, before a person sees it. They report problems and never change the proposal."""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, timedelta

from claimcheck.domain import DenialCode, Rule, RuleProposal, RuleSet, SourceDocument
from claimcheck.engine.rule_types import RULE_TYPES
from claimcheck.rules import conflicts, priority_problems, settings_problems, source_problems


@dataclass(frozen=True)
class Check:
    name: str
    ok: bool
    message: str | None = None
    """What failed. On a check that is ok: a note the approver must see, which does not block."""

    @classmethod
    def of(cls, name: str, problems: list[str]) -> "Check":
        return cls(name, not problems, "\n".join(problems) or None)


def apply(proposal: RuleProposal, current: RuleSet) -> RuleSet:
    """The rule set the proposal would give, as the next version. Only computed: nothing is saved or activated."""
    last_day = {e.rule_id: e.effective_to for e in proposal.ends}
    kept = [
        r.model_copy(update={"effective_to": last_day[r.rule_id]}) if r.rule_id in last_day else r
        for r in current.rules
    ]
    update = {
        "version": current.version + 1,
        "rules": [*kept, *proposal.adds],
        "priority": [*current.priority, *new_codes(proposal, current)],
    }
    return current.model_copy(update=update)


def new_codes(proposal: RuleProposal, current: RuleSet) -> list[DenialCode]:
    """Codes with no place in the payer's order. `apply` puts them last: nothing says where they belong."""
    return sorted({r.denial_code for r in proposal.adds} - set(current.priority))


def check_proposal(
    proposal: RuleProposal, current: RuleSet, document: SourceDocument, unsupported_quotes: Sequence[str] = ()
) -> list[Check]:
    result = apply(proposal, current)
    schema = [p for rule in result.rules for p in settings_problems(rule)] + _end_problems(proposal, current)

    quotes = [p for rule in proposal.adds for p in source_problems(rule, {document.document_id: document}, {})]
    cited = [(e.rule_id, e.quote) for e in proposal.ends] + [("new type", q) for q in unsupported_quotes]
    for what, quote in cited:
        if not quote.strip() or quote not in document.text:
            quotes.append(f"{what}: quote is not in {document.document_id}: {quote!r}")

    # Conflicts need readable settings.
    conflict = ["not checked: see schema_valid"] if schema else conflicts(result.rules) + priority_problems(result)
    gaps = ["not checked: see schema_valid"] if schema else _gaps(proposal, current, result)
    last = [f"{code} is new for this payer: placed last in the priority order" for code in new_codes(proposal, current)]
    return [
        Check.of("schema_valid", schema),
        Check.of("quote_found", quotes),
        Check.of("no_conflict", conflict),
        Check("no_gap", True, "\n".join(gaps) or None),
        Check("priority_known", True, "\n".join(last) or None),
    ]


def _gaps(proposal: RuleProposal, current: RuleSet, result: RuleSet) -> list[str]:
    """Days a replaced rule covered and none of its replacements does. Ended without a replacement: withdrawn, no gap.

    Simple: replacements for part of the claims (weekdays, weekends) count together, so a missing half is not noticed.
    """
    old = {r.rule_id: r for r in current.rules}
    found = []
    for end in proposal.ends:
        rule = old[end.rule_id]
        if not any(_overlap(rule, r) for r in proposal.adds):
            continue
        others = [r for r in result.rules if r.rule_id != rule.rule_id and _overlap(rule, r)]
        for first, last in _uncovered(end.effective_to, rule.effective_to or date.max, others):
            days = f"from {first} on" if last == date.max else f"{first} to {last}"
            found.append(f"{rule.rule_id}: no {rule.type} rule replaces it {days}")
    return found


def _overlap(a: Rule, b: Rule) -> bool:
    rule_type = RULE_TYPES[a.type]
    return a.type == b.type and rule_type.overlaps(rule_type.settings(a), rule_type.settings(b))


def _uncovered(after: date, until: date, rules: list[Rule]) -> list[tuple[date, date]]:
    """Periods in (after, until] that no rule covers."""
    gaps, covered = [], after
    for start, end in sorted((r.effective_from or date.min, r.effective_to or date.max) for r in rules):
        if covered >= until:
            break
        if start > covered + timedelta(days=1):
            gaps.append((covered + timedelta(days=1), min(start - timedelta(days=1), until)))
        covered = max(covered, end)
    if covered < until:
        gaps.append((covered + timedelta(days=1), until))
    return gaps


def _end_problems(proposal: RuleProposal, current: RuleSet) -> list[str]:
    rules = {r.rule_id: r for r in current.rules}
    ids = [e.rule_id for e in proposal.ends]
    problems = [f"{rule_id}: ended twice" for rule_id in sorted({i for i in ids if ids.count(i) > 1})]
    for end in proposal.ends:
        rule = rules.get(end.rule_id)
        if rule is None:
            problems.append(f"{end.rule_id}: no such rule to end")
        elif rule.effective_to is not None and end.effective_to >= rule.effective_to:
            problems.append(f"{end.rule_id}: already ends on {rule.effective_to}")
    return problems
