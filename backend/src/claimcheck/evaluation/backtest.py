"""Past claims paired with our result, and the numbers computed from them."""

from collections import Counter
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import date

from claimcheck.domain import CheckResult, Claim, ClaimStatus, DenialCode, Outcome

HELD_OUT_FROM = date(2026, 10, 13)
"""Past claims submitted from this day on are scored once, at the end."""

NO_REASON_REMARKS = {"Denied - contact payer", "Under review - see payer correspondence"}


class HeldOutError(ValueError):
    pass


@dataclass(frozen=True)
class Case:
    claim: Claim
    outcome: Outcome
    result: CheckResult

    @property
    def denied(self) -> bool:
        return self.outcome.status == ClaimStatus.DENIED

    @property
    def flagged(self) -> bool:
        return self.result.predicted_status == ClaimStatus.DENIED

    @property
    def status_right(self) -> bool:
        return self.denied == self.flagged

    @property
    def code_right(self) -> bool:
        return self.result.predicted_denial_code == self.outcome.denial_code

    @property
    def no_reason(self) -> bool:
        """D99 with a remark that says nothing: no rule could predict it."""
        return self.outcome.denial_code == DenialCode.D99 and self.outcome.remark in NO_REASON_REMARKS


def make_cases(
    claims: Iterable[Claim],
    outcomes: Mapping[str, Outcome],
    results: Mapping[str, CheckResult],
    *,
    allow_held_out: bool = False,
) -> list[Case]:
    """The only way to pair results with outcomes. Refuses held-out claims unless explicitly allowed."""
    cases = [Case(c, outcomes[c.claim_id], results[c.claim_id]) for c in claims]
    held_out = sum(case.claim.submitted_date >= HELD_OUT_FROM for case in cases)
    if held_out and not allow_held_out:
        raise HeldOutError(f"{held_out} claims submitted on or after {HELD_OUT_FROM} are held out")
    return cases


@dataclass(frozen=True)
class Score:
    claims: int
    status_right: int
    flags: int
    flags_right: int
    denials: int
    no_reason: int
    code_right: int
    """Of the flags that were right, those with the right code too."""

    @classmethod
    def of(cls, cases: list[Case]) -> "Score":
        caught = [c for c in cases if c.flagged and c.denied]
        return cls(
            claims=len(cases),
            status_right=sum(c.status_right for c in cases),
            flags=sum(c.flagged for c in cases),
            flags_right=len(caught),
            denials=sum(c.denied for c in cases),
            no_reason=sum(c.no_reason for c in cases),
            code_right=sum(c.code_right for c in caught),
        )


def priority_evidence(cases: list[Case]) -> Counter[tuple[str, DenialCode, DenialCode]]:
    """(payer, reported code, other code we found): on how many denials the payer reported one over the other."""
    pairs: Counter[tuple[str, DenialCode, DenialCode]] = Counter()
    for case in cases:
        found = {f.rule.denial_code for f in case.result.findings}
        reported = case.outcome.denial_code
        if reported in found:
            pairs.update((case.claim.payer_id, reported, other) for other in found - {reported})
    return pairs


def mismatches(cases: list[Case]) -> dict[tuple[str, str, str, str], list[str]]:
    """(payer, predicted, actual, remark) → claim ids, for every wrong status or code."""
    groups: dict[tuple[str, str, str, str], list[str]] = {}
    for case in cases:
        if case.status_right and case.code_right:
            continue
        predicted = case.result.predicted_denial_code or case.result.predicted_status
        actual = case.outcome.denial_code or case.outcome.status
        key = (case.claim.payer_id, str(predicted), str(actual), case.outcome.remark or "")
        groups.setdefault(key, []).append(case.claim.claim_id)
    return groups
