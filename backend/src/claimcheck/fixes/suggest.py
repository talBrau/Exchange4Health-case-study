from collections.abc import Callable

from claimcheck.domain import Claim, Finding, Suggestion
from claimcheck.engine.context import CheckContext
from claimcheck.engine.rule_types import RULE_TYPES, Fix


def suggest(
    claim: Claim, findings: list[Finding], ctx: CheckContext, recheck: Callable[[Claim], list[Finding]]
) -> list[Suggestion]:
    """The values rule types propose for the rules the claim breaks, each tried on the claim first."""
    suggestions = []
    for finding in findings:
        rule_type = RULE_TYPES[finding.rule.type]
        fix = rule_type.fix(claim, rule_type.settings(finding.rule), ctx)
        if fix and (suggestion := _try(claim, findings, fix, recheck)):
            suggestions.append(suggestion)
    return suggestions


def _try(
    claim: Claim, findings: list[Finding], fix: Fix, recheck: Callable[[Claim], list[Finding]]
) -> Suggestion | None:
    """What the fix resolves is what disappears when the claim is checked again. One that breaks a new rule
    is not offered."""
    before = {f.finding_id for f in findings}
    after = {f.finding_id for f in recheck(apply_change(claim, fix.field, fix.value))}
    resolves = [f.finding_id for f in findings if f.finding_id not in after]
    if after - before or not resolves:
        return None
    return Suggestion(
        field=fix.field,
        current=getattr(claim, fix.field),
        proposed=fix.value,
        reason=fix.reason,
        resolves=resolves,
    )


def apply_change(claim: Claim, field: str, value: str) -> Claim:
    return Claim.model_validate(claim.model_dump() | {field: value})
