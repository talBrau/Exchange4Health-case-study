"""Bulletins: the AI reads one, code checks what it proposes, a person edits, approves or rejects.

Nothing goes live except in `approve`.
"""

import json
import logging
import secrets
import shutil
from collections.abc import Callable, Sequence
from dataclasses import replace
from datetime import UTC, date, datetime
from pathlib import Path
from typing import Any

from claimcheck.authoring import Check, ModelError, Reading, apply, check_proposal
from claimcheck.authoring.draft import Draft
from claimcheck.domain import DocumentKind, ProposalResult, ProposalStatus, Rule, RuleProposal, RuleSet, SourceDocument
from claimcheck.engine.rule_types import RULE_TYPES
from claimcheck.rules import PayerRules, RuleError, RuleFiles, settings_problems
from claimcheck.rules.describe import settings_schema
from claimcheck.rules.wording import finding_title, rule_text
from claimcheck.service import shapes
from claimcheck.service.changes import changes, effect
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
                message = f"“{known.title}” has the same text. Open it, or reject its proposal to have it read again."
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
        self._store.add(StoredProposal(document, reading.answer, given.version, reading.proposal, reading.proposal))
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

    def edit(self, proposal_id: str, body: shapes.ProposalEdit) -> shapes.Proposal:
        proposal = self._pending(proposal_id).proposal
        adds = {r.rule_id: r for r in proposal.adds}
        for add in body.adds:
            if add.id not in adds:
                raise ServiceError(422, "invalid_request", f"This proposal does not add {add.id}.")
            changes = add.model_dump(exclude={"id"})
            adds[add.id] = adds[add.id].model_copy(update=changes)
        last_days = {e.id: e.effective_to for e in body.ends}
        if unknown := last_days.keys() - {e.rule_id for e in proposal.ends}:
            raise ServiceError(422, "invalid_request", f"This proposal does not end {', '.join(sorted(unknown))}.")
        ends = [
            e.model_copy(update={"effective_to": last_days.get(e.rule_id, e.effective_to)}) for e in proposal.ends
        ]
        self._store.edit(proposal.model_copy(update={"adds": list(adds.values()), "ends": ends}))
        return self.detail(proposal_id)

    def reject(self, proposal_id: str, reason: str) -> shapes.DecisionResult:
        stored = self._pending(proposal_id)
        shown = self._decided(stored, ProposalStatus.REJECTED, reason, None, self._show(stored))
        version = self._payers.rules_of(stored.proposal.payer_id).active.version
        return shapes.DecisionResult(proposal=shown, rule_set_version=version, changed_claims=[])

    def approve(self, proposal_id: str, revision: int) -> shapes.DecisionResult:
        """Files first, in a new folder nothing reads yet. Then the decision in SQLite, which is what makes that
        folder the one in use. Then memory, which cannot fail. An error anywhere before leaves all as it was."""
        stored = self._pending(proposal_id)
        if stored.revision != revision:
            raise ServiceError(409, "changed", "The proposal was edited since you opened it. Look at it again.")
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
            shown = self._decided(stored, ProposalStatus.APPROVED, None, rule_set.version, shown)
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
        reason: str | None,
        version: int | None,
        shown: shapes.Proposal,
    ) -> shapes.Proposal:
        at = datetime.now(UTC).isoformat(timespec="seconds")
        decision = shapes.Decision(at=at, reason=reason, edited=stored.edited, rule_set_version=version)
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
            "Reject it and add the bulletin again."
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
        proposal, by_ai = stored.proposal, stored.by_ai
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
            unsupported_quotes=_unsupported(stored),
            changes=changes(proposal, by_ai, self._base(stored)),
            effect=None if affected is None else effect(affected),
            ends=_ends(proposal, by_ai, current),
            adds=[_add(r, o) for r, o in zip(proposal.adds, by_ai.adds, strict=True)],
            checks=[shapes.Check(name=c.name, ok=c.ok, message=c.message) for c in checks],
            affected=affected,
            can_approve=is_change and not failed,
            revision=stored.revision,
            decision=None,
        )

    def _base(self, stored: StoredProposal) -> RuleSet:
        """The rules the AI was given. Older than those in use if the proposal is outdated."""
        return self._payers.rules_of(stored.proposal.payer_id).versions[stored.base_version]

    def _decided_before(self, stored: StoredProposal, shown: dict[str, Any]) -> shapes.Proposal:
        """Decided before `changes` existed: written from the rules the AI was given, and the claims shown then."""
        if "changes" not in shown:
            shown["changes"] = changes(stored.proposal, stored.by_ai, self._base(stored))
            affected = shown["affected"]
            claims = None if affected is None else [shapes.AffectedClaim.model_validate(a) for a in affected]
            shown["effect"] = None if claims is None else effect(claims)
        return shapes.Proposal.model_validate(shown)


def model_error(e: ModelError) -> ServiceError:
    status, message = MODEL_ERRORS[e.code]
    detail = "" if e.code == "no_key" else f" ({e})"
    return ServiceError(status, e.code, f"{message} Nothing was saved.{detail}")


def _unsupported(stored: StoredProposal) -> list[str]:
    return [u.quote for u in Draft.model_validate_json(stored.answer).unsupported]


def _text(rule: Rule) -> str:
    """Without settings if they cannot be read: the checks say what is wrong with them."""
    return rule_text(rule) if not settings_problems(rule) else finding_title(rule)


def _edits(before: dict[str, object], now: dict[str, object]) -> list[shapes.Edit]:
    def text(value: object) -> str | None:
        return None if value is None else str(value)

    return [
        shapes.Edit(field=field, original=text(before.get(field)), current=text(now.get(field)))
        for field in dict.fromkeys([*before, *now])
        if before.get(field) != now.get(field)
    ]


def _values(rule: Rule) -> dict[str, object]:
    return {**rule.settings, "effective_from": rule.effective_from, "effective_to": rule.effective_to}


def _add(rule: Rule, by_ai: Rule) -> shapes.ProposedRule:
    return shapes.ProposedRule(
        id=rule.rule_id,
        denial_code=rule.denial_code,
        text=_text(rule),
        quote=rule.source.quote or "",
        type=rule.type,
        settings=rule.settings,
        settings_schema=settings_schema(RULE_TYPES[rule.type]),
        effective_from=rule.effective_from,
        effective_to=rule.effective_to,
        edits=_edits(_values(by_ai), _values(rule)),
    )


def _ends(proposal: RuleProposal, by_ai: RuleProposal, current: RuleSet) -> list[shapes.ProposedEnd]:
    """A rule the AI made up has no text or code; `schema_valid` fails for it."""
    rules = {r.rule_id: r for r in current.rules}
    shown = []
    for end, original in zip(proposal.ends, by_ai.ends, strict=True):
        rule = rules.get(end.rule_id)
        shown.append(
            shapes.ProposedEnd(
                id=end.rule_id,
                denial_code=rule and rule.denial_code,
                text=_text(rule) if rule else end.rule_id,
                quote=end.quote,
                effective_to=end.effective_to,
                current_effective_to=rule and rule.effective_to,
                edits=_edits({"effective_to": original.effective_to}, {"effective_to": end.effective_to}),
            )
        )
    return shown
