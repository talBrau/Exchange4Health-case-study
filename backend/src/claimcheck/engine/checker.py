"""Runs the payers' rules over the claims, in the order the payers receive them."""

from collections.abc import Iterable, Mapping
from datetime import date

from claimcheck.domain import CheckResult, Claim, ClaimStatus, Finding, Outcome, RuleSet
from claimcheck.engine.context import CheckContext, Records
from claimcheck.engine.ledger import Ledger, LedgerView
from claimcheck.engine.rule_types import RULE_TYPES
from claimcheck.fixes import suggest


def submission_order(claim: Claim) -> tuple[date, date, str]:
    return claim.submitted_date, claim.date_of_service, claim.claim_id


class Checker:
    """Same inputs, same results: nothing is kept between calls."""

    def __init__(self, records: Records, rule_sets: Iterable[RuleSet]) -> None:
        self._records = records
        self._rule_sets = {rule_set.payer_id: rule_set for rule_set in rule_sets}

    def check_all(self, claims: Iterable[Claim], outcomes: Mapping[str, Outcome]) -> dict[str, CheckResult]:
        """A result per claim, past and open. Each past claim is judged as if it were still open."""
        return self._run(claims, outcomes, open_only=False)

    def check_open(self, claims: Iterable[Claim], outcomes: Mapping[str, Outcome]) -> dict[str, CheckResult]:
        """A result per open claim (no outcome). Re-check after a fix or a rule change: pass the edited
        claims and the new rule sets. All claims are needed, since earlier ones affect later ones."""
        return self._run(claims, outcomes, open_only=True)

    def _run(
        self, claims: Iterable[Claim], outcomes: Mapping[str, Outcome], *, open_only: bool
    ) -> dict[str, CheckResult]:
        ledger = Ledger()
        results: dict[str, CheckResult] = {}
        for claim in sorted(claims, key=submission_order):
            outcome = outcomes.get(claim.claim_id)
            if outcome is None or not open_only:
                results[claim.claim_id] = self.check(claim, ledger)
            # The only place an outcome is read, and only after the claim was checked.
            status = outcome.status if outcome else results[claim.claim_id].predicted_status
            ledger.record(claim, paid=status == ClaimStatus.PAID)
        return results

    def check(self, claim: Claim, ledger: LedgerView) -> CheckResult:
        rule_set = self._rule_sets[claim.payer_id]
        ctx = self._records.context(claim, ledger)
        findings = self._findings(claim, ctx)
        suggestions = suggest(
            claim, findings, ctx, recheck=lambda edited: self._findings(edited, self._records.context(edited, ledger))
        )
        codes = {f.rule.denial_code for f in findings}
        return CheckResult(
            claim_id=claim.claim_id,
            findings=findings,
            suggestions=suggestions,
            predicted_status=ClaimStatus.DENIED if findings else ClaimStatus.PAID,
            predicted_denial_code=min(codes, key=rule_set.priority.index, default=None),
        )

    def _findings(self, claim: Claim, ctx: CheckContext) -> list[Finding]:
        """Every rule the claim breaks, never only the first."""
        rules = self._rule_sets[claim.payer_id].active_on(claim.date_of_service)
        found = [RULE_TYPES[rule.type].check(claim, rule, ctx) for rule in rules]
        return [finding for finding in found if finding is not None]
