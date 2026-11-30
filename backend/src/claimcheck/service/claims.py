"""Claims: list, open, edit, accept or dismiss a suggestion, submit.

The imported claims never change. A biller's edits are kept beside them and applied before every check.
"""

from claimcheck.domain import Authorization, CheckResult, Claim, ClaimStatus, Finding, Outcome, Suggestion, Visit
from claimcheck.engine.checker import Checker, submission_order
from claimcheck.engine.context import Records
from claimcheck.engine.ledger import Ledger
from claimcheck.fixes import apply_change
from claimcheck.rules import PayerRules
from claimcheck.rules.wording import finding_title
from claimcheck.service import shapes
from claimcheck.service.errors import ServiceError, not_found
from claimcheck.service.payers import PayerService
from claimcheck.storage import Edits, WorkStore


class ClaimService:
    def __init__(
        self,
        claims: list[Claim],
        outcomes: list[Outcome],
        visits: list[Visit],
        authorizations: list[Authorization],
        rules: dict[str, PayerRules],
        payers: PayerService,
        work: WorkStore,
    ) -> None:
        self._originals = {c.claim_id: c for c in claims}
        self._outcomes = {o.claim_id: o for o in outcomes}
        self._records = Records(visits, authorizations)
        self._checker = Checker(self._records, [r.active for r in rules.values()])
        self._payers = payers
        self._work = work
        self._edits = work.edits()
        self._dismissed = work.dismissed()
        self._submitted = work.submitted()
        self._recheck()

    # --- what the screens can do ---

    def agencies(self) -> list[str]:
        return sorted({c.agency_id for c in self._originals.values()})

    def page(self, filters: shapes.ClaimFilters) -> shapes.ClaimPage:
        rows = [
            self._row(c)
            for c in sorted(self._claims.values(), key=lambda c: (c.submitted_date, c.claim_id))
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

    def detail(self, claim_id: str) -> shapes.ClaimDetail:
        claim = self._find(claim_id)
        result, outcome = self._results.get(claim_id), self._outcomes.get(claim_id)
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
        before = self._results
        self._work.save_edits(claim_id, edits)
        self._edits[claim_id] = edits
        self._recheck()
        also_changed = [
            other
            for other, result in self._results.items()
            if other != claim_id and self._state(other) == "open" and _summary(result) != _summary(before[other])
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
        codes = [f.rule.denial_code for f in self._results[claim_id].findings]
        if codes and not confirm_with_findings:
            raise ServiceError(409, "has_findings", f"Claim has unresolved findings: {', '.join(codes)}.")
        self._work.submit(claim_id)
        self._submitted.add(claim_id)
        return self.detail(claim_id)

    # --- checking ---

    def _recheck(self) -> None:
        self._claims = {i: _apply(c, self._edits_of(i)) for i, c in self._originals.items()}
        self._results = self._checker.check_open(self._claims.values(), self._outcomes)
        self._units_left = self._replay_units_left()

    def _unedited(self, claim_id: str) -> CheckResult:
        """The claim's result without its own edits, all other claims as they are now."""
        if not self._edits_of(claim_id):
            return self._results[claim_id]
        claims = self._claims | {claim_id: self._originals[claim_id]}
        return self._checker.check_open(claims.values(), self._outcomes)[claim_id]

    def _replay_units_left(self) -> dict[str, int]:
        """Claim → units left on its authorization before it, in the order the checker uses."""
        ledger, left = Ledger(), {}
        for claim in sorted(self._claims.values(), key=submission_order):
            if authorization := self._records.context(claim, ledger).authorization:
                left[claim.claim_id] = authorization.units_authorized - ledger.units_used(authorization.auth_id)
            outcome = self._outcomes.get(claim.claim_id)
            status = outcome.status if outcome else self._results[claim.claim_id].predicted_status
            ledger.record(claim, paid=status == ClaimStatus.PAID)
        return left

    # --- helpers ---

    def _find(self, claim_id: str) -> Claim:
        if claim_id not in self._claims:
            raise not_found(f"Claim {claim_id}")
        return self._claims[claim_id]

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
        corrected = self._claims.get(claim.original_claim_id)
        if corrected is None or self._state(corrected.claim_id) == "open":
            raise ServiceError(422, "invalid_edit", f"{claim.original_claim_id} is not a submitted claim.")
        same = ("payer_id", "patient_id", "service_code", "date_of_service")
        if any(getattr(claim, field) != getattr(corrected, field) for field in same):
            message = f"{corrected.claim_id} is for another payer, patient, service or date."
            raise ServiceError(422, "invalid_edit", message)

    def _state(self, claim_id: str) -> shapes.ClaimState:
        outcome = self._outcomes.get(claim_id)
        if outcome is not None:
            return "paid" if outcome.status == ClaimStatus.PAID else "denied"
        return "submitted" if claim_id in self._submitted else "open"

    def _offered(self, claim_id: str) -> list[Suggestion]:
        """A units value corrects a rounding mistake in the imported claim. Units a biller typed show no such thing."""
        edited = self._edits_of(claim_id)
        return [s for s in self._results[claim_id].suggestions if not (s.field == "units" and "units" in edited)]

    def _is_dismissed(self, claim_id: str, s: Suggestion) -> bool:
        return (claim_id, s.field, s.proposed) in self._dismissed

    # --- shapes ---

    def _row(self, claim: Claim) -> shapes.ClaimRow:
        claim_id = claim.claim_id
        result, outcome = self._results.get(claim_id), self._outcomes.get(claim_id)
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
        return shapes.Authorization(
            id=authorization.auth_id,
            start=authorization.start_date,
            end=authorization.end_date,
            units=authorization.units_authorized,
            units_left=self._units_left[claim.claim_id],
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
