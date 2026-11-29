from collections import defaultdict
from collections.abc import Callable
from decimal import Decimal

from claimcheck.domain import Claim, Finding, Suggestion
from claimcheck.engine.context import CheckContext
from claimcheck.engine.rule_types import RULE_TYPES, Fix


def suggest(
    claim: Claim, findings: list[Finding], ctx: CheckContext, recheck: Callable[[Claim], list[Finding]]
) -> list[Suggestion]:
    """Each rule type proposes a value. A field with two different answers gets no suggestion."""
    fixes: dict[str, set[Fix]] = defaultdict(set)
    for finding in findings:
        rule_type = RULE_TYPES[finding.rule.type]
        fix = rule_type.fix(claim, rule_type.settings(finding.rule), ctx)
        if fix is not None:
            fixes[fix.field].add(fix)
    candidates = [options.pop() for options in fixes.values() if len(options) == 1]
    return [s for fix in candidates if (s := _try(claim, findings, fix, recheck))]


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
    current = getattr(claim, fix.field)
    return Suggestion(
        field=fix.field,
        current=None if current is None else str(current),
        proposed=str(fix.value),
        reason=fix.reason,
        resolves=resolves,
    )


def apply_change(claim: Claim, field: str, value: int | str) -> Claim:
    """The claim with one field changed. New units change the billed amount at the same rate."""
    changes: dict[str, object] = {field: value}
    if field == "units":
        changes["billed_amount"] = (claim.billed_amount / claim.units * int(value)).quantize(Decimal("0.01"))
    return Claim.model_validate(claim.model_dump() | changes)
