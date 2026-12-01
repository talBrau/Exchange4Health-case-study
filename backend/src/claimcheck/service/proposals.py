"""Bulletins: the AI reads one, code checks what it proposes, a person approves or denies.

Nothing goes live except in `approve`.
"""

import json
import logging
import secrets
import shutil
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from claimcheck.authoring import Check, ModelError, Reading, apply, check_proposal
from claimcheck.authoring.draft import Draft
from claimcheck.domain import DocumentKind, ProposalResult, ProposalStatus, Rule, RuleProposal, RuleSet, SourceDocument
from claimcheck.rules import PayerRules, RuleError, RuleFiles, settings_problems
from claimcheck.rules.wording import finding_title, rule_text
from claimcheck.service import shapes
from claimcheck.service.changes import changes, effect, existing
from claimcheck.service.claims import ClaimService, RuleChange
from claimcheck.service.errors import ServiceError, not_found
from claimcheck.service.payers import PayerService
from claimcheck.storage import ProposalStore, StoredProposal

# ModelError code → HTTP status and what the person can do.
MODEL_ERRORS = {
    "no_key": (503, "The AI has no API key. Set ANTHROPIC_API_KEY in the environment and start the app again."),
    "refused": (502, "The AI refused to read this text. Check that it is a payer bulletin."),
    "cut_off": (502, "The AI did not finish its answer. Try again, or add the bulletin in parts."),
    "timeout": (504, "The AI did not answer in time. Try again."),
    "unavailable": (502, "The AI could not be reached. Try again later."),
}

Load = Callable[[RuleFiles], dict[str, PayerRules]]


class ProposalService:
    def __init__(
        self,
        claims: ClaimService,
        payers: PayerService,
        store: ProposalStore,
        files: RuleFiles,
        work_dir: Path,
        load: Load,
    ) -> None:
        self._claims = claims
        self._payers = payers
        self._store = store
        self._files = files
        """The rules in use."""
        self._work_dir = work_dir
        self._load = load
        self._being_read: set[tuple[str, str]] = set()

    # --- reading a bulletin: start, then the model call (outside, nothing here waits for it), then save ---

    def start_reading(self, new: shapes.NewBulletin) -> tuple[SourceDocument, RuleSet]:
        rules, key = self._payers.rules_of(new.payer_id), (new.payer_id, new.text.strip())
        if key in self._being_read:
            raise ServiceError(409, "being_read", "This text is being read right now.")
        uploaded = [p.document for p in self._store.all() if p.status != ProposalStatus.REJECTED]
        for known in [*rules.documents.values(), *uploaded]:
            if (known.payer_id, known.text.strip()) == key:
                message = f"“{known.title}” has the same text. Open it, or deny its proposal to have it read again."
                raise ServiceError(409, "duplicate", message)
        document = SourceDocument(
            document_id=f"{new.payer_id}_{secrets.token_hex(4)}",
            kind=DocumentKind.BULLETIN,
            payer_id=new.payer_id,
            title=new.title,
            text=new.text,
        )
        self._being_read.add(key)
        return document, rules.active

    def stop_reading(self, document: SourceDocument) -> None:
        self._being_read.discard((document.payer_id, document.text.strip()))

    def save_reading(self, document: SourceDocument, given: RuleSet, reading: Reading) -> shapes.NewProposal:
        """The rules may have changed while the model was reading. `up_to_date` then fails, so nothing is lost here."""
        if reading.proposal is None:
            problems = "; ".join(c.message or c.name for c in reading.checks)
            message = f"The AI's answer could not be read ({problems}). Nothing was saved. Try again."
            raise ServiceError(502, "unreadable_answer", message)
        self._store.add(StoredProposal(document, reading.answer, given.version, reading.proposal))
        return shapes.NewProposal(proposal_id=reading.proposal.proposal_id)

    # --- looking ---

    def all(self, status: str) -> list[shapes.ProposalSummary]:
        return [
            shapes.ProposalSummary(
                id=p.proposal.proposal_id,
                payer=self._payers.ref(p.proposal.payer_id),
                document_id=p.document.document_id,
                title=p.document.title,
                summary=self._summary(p),
                result=p.proposal.result,
                status=p.status,
            )
            for p in self._store.all()
            if not status or p.status == status
        ]

    def detail(self, proposal_id: str) -> shapes.Proposal:
        """A decided proposal shows what was decided on, not what today's rules would make of it."""
        return self._show(self._find(proposal_id))

    # --- deciding ---

    def reject(self, proposal_id: str) -> shapes.DecisionResult:
        stored = self._pending(proposal_id)
        shown = self._decided(stored, ProposalStatus.REJECTED, None, self._show(stored))
        version = self._payers.rules_of(stored.proposal.payer_id).active.version
        return shapes.DecisionResult(proposal=shown, rule_set_version=version, changed_claims=[])

    def approve(self, proposal_id: str) -> shapes.DecisionResult:
        """Files first, in a new folder nothing reads yet. Then the decision in SQLite, which is what makes that
        folder the one in use. Then memory, which cannot fail. An error anywhere before leaves all as it was."""
        stored = self._pending(proposal_id)
        shown = self._show(stored)
        if not shown.can_approve:
            reasons = [c.message or c.name for c in shown.checks if not c.ok] or ["there is no rule change"]
            raise ServiceError(409, "cannot_approve", f"Cannot be approved: {'; '.join(reasons)}")
        rule_set = self._new_rule_set(stored.proposal)
        folder = self._work_dir / str(self._store.approved_count() + 1)
        try:
            files = self._files.copy_to(folder)
            files.add_version(rule_set, stored.document)
            rules = self._load(files)
            if rules[rule_set.payer_id].active != rule_set:
                raise RuleError("the rules written are not the rules approved")
            change = self._claims.preview([r.active for r in rules.values()])
            shown = self._decided(stored, ProposalStatus.APPROVED, rule_set.version, shown)
        except Exception as e:
            shutil.rmtree(folder, ignore_errors=True)
            logging.getLogger(__name__).exception("approve failed")
            raise ServiceError(500, "approve_failed", "Approving failed and nothing was changed. Try again.") from e
        self._files = files
        self._payers.use(rules)
        self._claims.use(change)
        changed = [a.claim_id for a in change.affected]
        return shapes.DecisionResult(proposal=shown, rule_set_version=rule_set.version, changed_claims=changed)

    # --- helpers ---

    def _find(self, proposal_id: str) -> StoredProposal:
        for stored in self._store.all():
            if stored.proposal.proposal_id == proposal_id:
                return stored
        raise not_found(f"Proposal {proposal_id}")

    def _pending(self, proposal_id: str) -> StoredProposal:
        stored = self._find(proposal_id)
        if stored.status != ProposalStatus.PENDING:
            raise ServiceError(409, "decided", f"This proposal was already {stored.status}.")
        return stored

    def _decided(
        self,
        stored: StoredProposal,
        status: ProposalStatus,
        version: int | None,
        shown: shapes.Proposal,
    ) -> shapes.Proposal:
        at = datetime.now(UTC).isoformat(timespec="seconds")
        decision = shapes.Decision(at=at, rule_set_version=version)
        shown = shown.model_copy(update={"status": status, "can_approve": False, "decision": decision})
        self._store.decide(stored.proposal.model_copy(update={"status": status}), version, shown.model_dump_json())
        return shown

    def _new_rule_set(self, proposal: RuleProposal) -> RuleSet:
        """`apply`, numbered after every version there is, also when an older one is in use."""
        rules = self._payers.rules_of(proposal.payer_id)
        return apply(proposal, rules.active).model_copy(update={"version": max(rules.versions) + 1})

    def _preview(self, proposal: RuleProposal) -> RuleChange:
        rule_sets = {i: r.active for i, r in self._payers.rules.items()} | {
            proposal.payer_id: self._new_rule_set(proposal)
        }
        return self._claims.preview(rule_sets.values())

    def _checks(self, stored: StoredProposal, current: RuleSet) -> list[Check]:
        checks = check_proposal(stored.proposal, current, stored.document, _unsupported(stored))
        outdated = [
            f"The payer's rules changed since the AI read this (version {stored.base_version}, now {current.version}). "
            "Deny it and add the bulletin again."
        ]
        return [Check.of("up_to_date", [] if current.version == stored.base_version else outdated), *checks]

    def _summary(self, stored: StoredProposal) -> str:
        proposal = stored.proposal
        if proposal.result == ProposalResult.NO_CHANGE:
            return "No rule change"
        if proposal.result == ProposalResult.NEW_TYPE_NEEDED:
            return "Needs a new rule type"
        current = {r.rule_id: r for r in self._payers.rules_of(proposal.payer_id).active.rules}
        ends = [_text(current[e.rule_id]) if e.rule_id in current else e.rule_id for e in proposal.ends]
        parts = [("Ends", ends), ("Adds", [_text(r) for r in proposal.adds])]
        return " ".join(f"{what}: {'; '.join(texts)}." for what, texts in parts if texts)

    def _show(self, stored: StoredProposal) -> shapes.Proposal:
        if stored.shown is not None:
            return self._decided_before(stored, json.loads(stored.shown))
        proposal = stored.proposal
        current = self._payers.rules_of(proposal.payer_id).active
        checks = self._checks(stored, current)
        failed = {c.name for c in checks if not c.ok}
        is_change = proposal.result == ProposalResult.RULE_CHANGE
        computable = is_change and not failed & {"schema_valid", "no_conflict", "up_to_date"}
        affected = self._preview(proposal).affected if computable else None
        return shapes.Proposal(
            id=proposal.proposal_id,
            payer=self._payers.ref(proposal.payer_id),
            status=proposal.status,
            document=shapes.ProposalDocument(
                id=stored.document.document_id, title=stored.document.title, text=stored.document.text
            ),
            result=proposal.result,
            summary=self._summary(stored),
            message=proposal.message,
            **self._described(stored, affected),
            checks=[shapes.Check(name=c.name, ok=c.ok, message=c.message) for c in checks],
            affected=affected,
            can_approve=is_change and not failed,
            decision=None,
        )

    def _decided_before(self, stored: StoredProposal, shown: dict[str, Any]) -> shapes.Proposal:
        """As it was shown. What that did not have yet is written from the rules the AI was given."""
        described = self._described(stored, shown["affected"])
        # Older versions of the app saved `ends` and `adds` with other fields.
        return shapes.Proposal.model_validate(described | shown | {k: described[k] for k in ("ends", "adds")})

    def _described(self, stored: StoredProposal, affected: list[Any] | None) -> dict[str, Any]:
        """The proposal in words. Of the rules the AI was given: those in use are newer if it is outdated."""
        proposal = stored.proposal
        base = self._payers.rules_of(proposal.payer_id).versions[stored.base_version]
        ended = {e.rule_id for e in proposal.ends}
        return {
            "quotes": [r.source.quote for r in proposal.adds] + [e.quote for e in proposal.ends] + _unsupported(stored),
            "changes": changes(proposal, base),
            "existing": existing(stored.document, base) if proposal.result == ProposalResult.NO_CHANGE else [],
            "ends": [_rule(r) for r in apply(proposal, base).rules if r.rule_id in ended],
            "adds": [_rule(r) for r in proposal.adds],
            "effect": None if affected is None else effect([shapes.AffectedClaim.model_validate(a) for a in affected]),
        }


def model_error(e: ModelError) -> ServiceError:
    status, message = MODEL_ERRORS[e.code]
    detail = "" if e.code == "no_key" else f" ({e})"
    return ServiceError(status, e.code, f"{message} Nothing was saved.{detail}")


def _unsupported(stored: StoredProposal) -> list[str]:
    return [u.quote for u in Draft.model_validate_json(stored.answer).unsupported]


def _text(rule: Rule) -> str:
    """Without settings if they cannot be read: the checks say what is wrong with them."""
    return rule_text(rule) if not settings_problems(rule) else finding_title(rule)


def _rule(rule: Rule) -> shapes.ProposedRule:
    return shapes.ProposedRule(
        id=rule.rule_id,
        denial_code=rule.denial_code,
        settings=rule.settings,
        effective_from=rule.effective_from,
        effective_to=rule.effective_to,
        quote=rule.source.quote,
    )
