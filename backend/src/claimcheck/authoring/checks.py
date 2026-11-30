"""Code's checks on a proposal, before a person sees it. They report problems and never change the proposal."""

from collections.abc import Sequence
from dataclasses import dataclass

from claimcheck.domain import RuleProposal, RuleSet, SourceDocument
from claimcheck.rules import conflicts, priority_problems, settings_problems, source_problems


@dataclass(frozen=True)
class Check:
    name: str
    ok: bool
    message: str | None = None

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
    return current.model_copy(update={"version": current.version + 1, "rules": [*kept, *proposal.adds]})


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
    return [Check.of("schema_valid", schema), Check.of("quote_found", quotes), Check.of("no_conflict", conflict)]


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
