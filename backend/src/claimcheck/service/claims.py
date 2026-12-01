"""Claims: list, open, edit, accept or dismiss a suggestion, submit.

The imported claims never change. A biller's edits are kept beside them and applied before every check.
"""

from collections.abc import Iterable
from dataclasses import dataclass

from claimcheck.domain import (
    Authorization,
    CheckResult,
    Claim,
    ClaimStatus,
    Finding,
    Outcome,
    RuleSet,
    Suggestion,
    Visit,
)
from claimcheck.engine.checker import Checker, submission_order
from claimcheck.engine.context import Records
from claimcheck.engine.ledger import Ledger
from claimcheck.fixes import apply_change
from claimcheck.rules.wording import finding_title
from claimcheck.service import shapes
from claimcheck.service.errors import ServiceError, not_found
from claimcheck.service.payers import PayerService
from claimcheck.storage import Edits, Submission, WorkStore


@dataclass(frozen=True)
class Checked:
    """All claims as edited, and what follows from them. Replaced as a whole, never changed."""

    claims: dict[str, Claim]
    results: dict[str, CheckResult]
    units_left: dict[str, int]
    """Before each claim, on the authorization it quotes."""


@dataclass(frozen=True)
class RuleChange:
    """What other rules would do to the claims. Only computed, until `use` is called with it."""

    checker: Checker
    checked: Checked
    affected: list[shapes.AffectedClaim]


class ClaimService:
    def __init__(
        self,
        claims: list[Claim],
        outcomes: list[Outcome],
        visits: list[Visit],
        authorizations: list[Authorization],
        rule_sets: Iterable[RuleSet],
        payers: PayerService,
        work: WorkStore,
    ) -> None:
        self._originals = {c.claim_id: c for c in claims}
        self._outcomes = {o.claim_id: o for o in outcomes}
        self._authorizations = authorizations
        self._records = Records(visits, authorizations)
        self._checker = Checker(self._records, rule_sets)
        self._payers = payers
        self._work = work
        self._edits = work.edits()
        self._dismissed = work.dismissed()
        self._submissions = work.submissions()
        self._now = self._check({i: _apply(c, self._edits_of(i)) for i, c in self._originals.items()})

    # --- what the screens can do ---

    def agencies(self) -> list[str]:
        return sorted({c.agency_id for c in self._originals.values()})

    def page(self, filters: shapes.ClaimFilters) -> shapes.ClaimPage:
        rows = [
            self._row(c)
            for c in sorted(self._now.claims.values(), key=lambda c: (c.submitted_date, c.claim_id))
            if (not filters.payer or c.payer_id == filters.payer)
            and (not filters.agency or c.agency_id == filters.agency)
            and filters.q.strip().upper() in c.claim_id
        ]
        if filters.code:
            rows = [r for r in rows if filters.code in r.codes]
        counts: dict[shapes.ClaimState, int] = {"open": 0, "submitted": 0, "paid": 0, "denied": 0}
        for row in rows:
            counts[row.state] += 1
        rows = [r for r in rows if r.state == filters.state and (not filters.status or r.status == filters.status)]
        start = (filters.page - 1) * filters.page_size
        return shapes.ClaimPage(
            items=rows[start : start + filters.page_size],
            total=len(rows),
            page=filters.page,
            page_size=filters.page_size,
            counts=counts,
        )

    def rows(self) -> list[shapes.ClaimRow]:
        """Every claim, past ones too, in submission order."""
        return [self._row(c) for c in sorted(self._now.claims.values(), key=lambda c: (c.submitted_date, c.claim_id))]

    def authorizations(self) -> list[Authorization]:
        return self._authorizations

    def units_left(self, authorization: Authorization, claim_id: str | None = None) -> int:
        """After every claim paid or expected to be paid, or only those before `claim_id`, in submission order."""
        claim = self._find(claim_id) if claim_id else None
        if claim and claim.auth_id == authorization.auth_id and (shown := self._authorization(claim)):
            return shown.units_left
        ledger = Ledger()
        for other in sorted(self._now.claims.values(), key=submission_order):
            if other.claim_id == claim_id:
                break
            outcome, result = self._outcomes.get(other.claim_id), self._now.results.get(other.claim_id)
            status = outcome.status if outcome else result and result.predicted_status
            ledger.record(other, paid=status == ClaimStatus.PAID)
        return authorization.units_authorized - ledger.units_used(authorization.auth_id)

    def detail(self, claim_id: str) -> shapes.ClaimDetail:
        claim = self._find(claim_id)
        result, outcome = self._now.results.get(claim_id), self._outcomes.get(claim_id)
        findings: list[shapes.Finding] = []
        if result is not None:
            current = {f.finding_id for f in result.findings}
            cleared = [f for f in self._unedited(claim_id).findings if f.finding_id not in current]
            findings = [self._finding(f, resolved=False) for f in result.findings]
            findings += [self._finding(f, resolved=True) for f in cleared]
        visits = self._records.context(claim, Ledger()).visits
        return shapes.ClaimDetail(
            **self._row(claim).model_dump(),
            auth_id=claim.auth_id,
            modifier=claim.modifier,
            frequency_code=int(claim.frequency_code),
            original_claim_id=claim.original_claim_id,
            edits=[
                shapes.Edit(field=field, original=_text(self._originals[claim_id], field), current=value)
                for field, value in self._edits_of(claim_id).items()
            ],
            findings=findings,
            note=self._note(claim),
            suggestions=self._suggestions(claim_id),
            visits=[
                shapes.Visit(
                    id=v.visit_id,
                    clock_in=v.clock_in.isoformat(timespec="minutes"),
                    clock_out=v.clock_out.isoformat(timespec="minutes"),
                    status=v.verification_status,
                )
                for v in visits
            ],
            authorization=self._authorization(claim),
            outcome=outcome
            and shapes.Outcome(
                status=outcome.status,
                paid_amount=None if outcome.paid_amount is None else f"{outcome.paid_amount:.2f}",
                code=outcome.denial_code,
                remark=outcome.remark,
            ),
        )

    def edit(self, claim_id: str, changes: Edits) -> shapes.ClaimChange:
        """Changes the fields given, then re-checks every open claim. The imported value undoes an edit."""
        self._must_be_open(claim_id)
        original = self._originals[claim_id]
        wanted = self._edits_of(claim_id) | changes
        edits = {field: value for field, value in wanted.items() if value != _text(original, field)}
        if changes.keys() & {"frequency_code", "original_claim_id"}:
            self._check_correction(_apply(original, edits))
        # Checked before anything is saved, so an edit that cannot be checked leaves no trace.
        before, after = self._now, self._check(self._now.claims | {claim_id: _apply(original, edits)})
        self._work.save_edits(claim_id, edits)
        self._edits[claim_id] = edits
        self._now = after
        also_changed = [
            other
            for other, result in after.results.items()
            if other != claim_id and self._state(other) == "open" and _summary(result) != _summary(before.results[other])
        ]
        return shapes.ClaimChange(claim=self.detail(claim_id), also_changed=also_changed)

    def act(self, claim_id: str, suggestion_id: str, action: shapes.Action) -> shapes.ClaimChange:
        self._must_be_open(claim_id)
        suggestion = next((s for s in self._suggestions(claim_id) if s.id == suggestion_id), None)
        if suggestion is None:
            raise not_found(f"Suggestion {suggestion_id}")
        if (action == "undo") == (suggestion.state == "pending"):
            raise ServiceError(409, "wrong_state", f"Cannot {action} a suggestion that is {suggestion.state}.")
        field, proposed = suggestion.field, suggestion.proposed
        if action == "accept":
            return self.edit(claim_id, {field: proposed})
        if suggestion.state == "accepted":
            return self.edit(claim_id, {field: _text(self._originals[claim_id], field)})
        if action == "dismiss":
            self._work.dismiss(claim_id, field, proposed)
        else:
            self._work.undo_dismiss(claim_id, field, proposed)
        self._dismissed = self._work.dismissed()
        return shapes.ClaimChange(claim=self.detail(claim_id), also_changed=[])

    def submit(self, claim_id: str, confirm_with_findings: bool) -> shapes.ClaimDetail:
        """Simulated. The claim keeps its place for later claims, with our prediction as its outcome."""
        self._must_be_open(claim_id)
        codes = [f.rule.denial_code for f in self._now.results[claim_id].findings]
        if codes and not confirm_with_findings:
            raise ServiceError(409, "has_findings", f"Claim has unresolved findings: {', '.join(codes)}.")
        submission = Submission(
            self._now.results[claim_id], self._unedited(claim_id), self._now.units_left.get(claim_id)
        )
        self._work.submit(claim_id, submission)
        self._submissions[claim_id] = submission
        return self.detail(claim_id)

    # --- changing the rules ---

    def preview(self, rule_sets: Iterable[RuleSet]) -> RuleChange:
        """Changes nothing. Open claims only, with the biller's edits: a submitted claim keeps what was shown."""
        checker = Checker(self._records, rule_sets)
        after = self._check(self._now.claims, checker)
        affected = []
        for claim_id, result in after.results.items():
            (before_codes, before_fixes), (codes, fixes) = _outline(self._now.results[claim_id]), _outline(result)
            if self._state(claim_id) == "open" and (before_codes, before_fixes) != (codes, fixes):
                affected.append(
                    shapes.AffectedClaim(
                        claim_id=claim_id,
                        before=before_codes,
                        after=codes,
                        fix_before=before_fixes,
                        fix_after=fixes,
                    )
                )
        return RuleChange(checker, after, affected)

    def use(self, change: RuleChange) -> None:
        self._checker, self._now = change.checker, change.checked

    # --- checking ---

    def _check(self, claims: dict[str, Claim], checker: Checker | None = None) -> Checked:
        """Changes nothing here. A submitted claim is not checked again: it keeps what the biller saw, and the
        ledger takes the prediction shown then, the way it takes a past claim's outcome."""
        kept = {i: s.result for i, s in self._submissions.items() if i not in self._outcomes}
        decided = self._outcomes | {i: _as_outcome(result) for i, result in kept.items()}
        results = (checker or self._checker).check_open(claims.values(), decided) | kept
        ledger, left = Ledger(), {}
        for claim in sorted(claims.values(), key=submission_order):
            if authorization := self._records.context(claim, ledger).authorization:
                left[claim.claim_id] = authorization.units_authorized - ledger.units_used(authorization.auth_id)
            outcome = decided.get(claim.claim_id)
            status = outcome.status if outcome else results[claim.claim_id].predicted_status
            ledger.record(claim, paid=status == ClaimStatus.PAID)
        return Checked(claims, results, left)

    def _unedited(self, claim_id: str) -> CheckResult:
        """The claim's result without its own edits, all other claims as they are now."""
        if claim_id in self._submissions:
            return self._submissions[claim_id].unedited
        if not self._edits_of(claim_id):
            return self._now.results[claim_id]
        return self._check(self._now.claims | {claim_id: self._originals[claim_id]}).results[claim_id]

    # --- helpers ---

    def _find(self, claim_id: str) -> Claim:
        if claim_id not in self._now.claims:
            raise not_found(f"Claim {claim_id}")
        return self._now.claims[claim_id]

    def _edits_of(self, claim_id: str) -> Edits:
        """A past claim has none, even if it had when it was still open."""
        return {} if claim_id in self._outcomes else self._edits.get(claim_id, {})

    def _must_be_open(self, claim_id: str) -> None:
        self._find(claim_id)
        if self._state(claim_id) != "open":
            raise ServiceError(409, "not_open", f"Claim {claim_id} is no longer open.")

    def _check_correction(self, claim: Claim) -> None:
        """Frequency code 7 switches off the duplicate rule, so it must point at the claim it corrects."""
        if (claim.frequency_code == "7") != (claim.original_claim_id is not None):
            message = "A correction names the claim it corrects. A new claim names none."
            raise ServiceError(422, "invalid_edit", message)
        if claim.original_claim_id is None:
            return
        corrected = self._now.claims.get(claim.original_claim_id)
        if corrected is None or self._state(corrected.claim_id) == "open":
            raise ServiceError(422, "invalid_edit", f"{claim.original_claim_id} is not a submitted claim.")
        same = ("payer_id", "patient_id", "service_code", "date_of_service")
        if any(getattr(claim, field) != getattr(corrected, field) for field in same):
            message = f"{corrected.claim_id} is for another payer, patient, service or date."
            raise ServiceError(422, "invalid_edit", message)

    def _note(self, claim: Claim) -> str | None:
        """Allowed, as only the visit may have been corrected, but a person should look twice."""
        corrected = self._now.claims.get(claim.original_claim_id or "")
        fields = ("units", "modifier", "auth_id")
        if claim.claim_id in self._outcomes or claim.frequency_code != "7" or corrected is None:
            return None
        if any(getattr(claim, field) != getattr(corrected, field) for field in fields):
            return None
        return f"Same units, modifier and authorization as {corrected.claim_id}, the claim it corrects."

    def _state(self, claim_id: str) -> shapes.ClaimState:
        outcome = self._outcomes.get(claim_id)
        if outcome is not None:
            return "paid" if outcome.status == ClaimStatus.PAID else "denied"
        return "submitted" if claim_id in self._submissions else "open"

    def _offered(self, claim_id: str) -> list[Suggestion]:
        """A units value corrects a rounding mistake in the imported claim. Units a biller typed show no such thing."""
        edited = self._edits_of(claim_id)
        return [s for s in self._now.results[claim_id].suggestions if not (s.field == "units" and "units" in edited)]

    def _is_dismissed(self, claim_id: str, s: Suggestion) -> bool:
        return (claim_id, s.field, s.proposed) in self._dismissed

    # --- shapes ---

    def _row(self, claim: Claim) -> shapes.ClaimRow:
        claim_id = claim.claim_id
        result, outcome = self._now.results.get(claim_id), self._outcomes.get(claim_id)
        codes = [outcome.denial_code] if outcome and outcome.denial_code else []
        status: shapes.Status | None = None
        if result is not None:
            codes = list(dict.fromkeys(f.rule.denial_code for f in result.findings))
            pending = any(not self._is_dismissed(claim_id, s) for s in self._offered(claim_id))
            status = "suggested_fix" if pending else "needs_review" if codes else "ready"
        return shapes.ClaimRow(
            id=claim_id,
            agency_id=claim.agency_id,
            payer=self._payers.ref(claim.payer_id),
            patient_id=claim.patient_id,
            service=claim.service_code,
            service_date=claim.date_of_service,
            submitted_date=claim.submitted_date,
            units=claim.units,
            amount=f"{claim.billed_amount:.2f}",
            state=self._state(claim_id),
            status=status,
            codes=[str(code) for code in codes],
            predicted_code=result and result.predicted_denial_code,
        )

    def _finding(self, finding: Finding, *, resolved: bool) -> shapes.Finding:
        [evidence] = finding.evidence
        return shapes.Finding(
            id=finding.finding_id,
            code=finding.rule.denial_code,
            title=finding_title(finding.rule),
            message=finding.message,
            next_step=finding.next_step,
            resolved=resolved,
            evidence=shapes.Evidence(
                claim=evidence.claim_value, record_label=evidence.label, record=evidence.record_value
            ),
            rule_id=finding.rule.rule_id,
            source=self._payers.source(finding.rule.source),
        )

    def _suggestions(self, claim_id: str) -> list[shapes.Suggestion]:
        """Those the checker offers now, and those it would offer if the biller had not followed them."""
        if claim_id in self._outcomes:
            return []
        edits = self._edits_of(claim_id)
        accepted = [s for s in self._unedited(claim_id).suggestions if edits.get(s.field) == s.proposed]
        return [_suggestion(claim_id, s, "accepted") for s in accepted] + [
            _suggestion(claim_id, s, "dismissed" if self._is_dismissed(claim_id, s) else "pending")
            for s in self._offered(claim_id)
        ]

    def _authorization(self, claim: Claim) -> shapes.Authorization | None:
        authorization = self._records.context(claim, Ledger()).authorization
        if authorization is None:
            return None
        submission = self._submissions.get(claim.claim_id)
        kept = submission.units_left if submission and claim.claim_id not in self._outcomes else None
        left = self._now.units_left[claim.claim_id] if kept is None else kept
        return shapes.Authorization(
            id=authorization.auth_id,
            start=authorization.start_date,
            end=authorization.end_date,
            units=authorization.units_authorized,
            units_left=left,
        )


def _as_outcome(result: CheckResult) -> Outcome:
    return Outcome(
        claim_id=result.claim_id, status=result.predicted_status, paid_amount=None, denial_code=None, remark=None
    )


def _suggestion(claim_id: str, s: Suggestion, state: str) -> shapes.Suggestion:
    return shapes.Suggestion.model_validate({"id": f"{claim_id}-{s.field}", "state": state, **s.model_dump()})


def _apply(claim: Claim, edits: Edits) -> Claim:
    """The imported claim with the biller's edits. New units change the amount at the same rate."""
    for field, value in edits.items():
        if value is None:
            claim = Claim.model_validate(claim.model_dump() | {field: None})
        else:
            claim = apply_change(claim, field, value)
    return claim


def _text(claim: Claim, field: str) -> str | None:
    value = getattr(claim, field)
    return None if value is None else str(value)


def _summary(result: CheckResult) -> tuple[list[str], list[tuple[str, str]]]:
    """What a biller would notice: which findings and suggestions, not a changed number inside a message."""
    return [f.finding_id for f in result.findings], [(s.field, s.proposed) for s in result.suggestions]


def _outline(result: CheckResult) -> tuple[list[str], list[str]]:
    """Codes and suggested fixes, for before → after of a rule change. A rule with a new id is no change by itself."""
    codes = dict.fromkeys(str(f.rule.denial_code) for f in result.findings)
    return sorted(codes), [f"{s.field} {s.proposed}" for s in result.suggestions]
