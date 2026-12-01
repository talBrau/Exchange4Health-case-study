"""Payers, their active rules, and the documents the rules come from. `use` switches to other rules."""

from claimcheck.domain import Payer, ProposalStatus, Rule, RuleSource, SourceDocument
from claimcheck.rules import PayerRules
from claimcheck.rules.wording import rule_text
from claimcheck.service import shapes
from claimcheck.service.errors import not_found
from claimcheck.storage import ProposalStore, StoredProposal


class PayerService:
    def __init__(self, payers: list[Payer], rules: dict[str, PayerRules], proposals: ProposalStore) -> None:
        self._payers = {p.payer_id: p for p in payers}
        self._proposals = proposals
        self._rules = rules

    @property
    def rules(self) -> dict[str, PayerRules]:
        return self._rules

    def use(self, rules: dict[str, PayerRules]) -> None:
        self._rules = rules

    def ref(self, payer_id: str) -> shapes.PayerRef:
        if payer_id not in self._payers:
            raise not_found(f"Payer {payer_id}")
        return shapes.PayerRef(id=payer_id, name=self._payers[payer_id].name)

    def all(self) -> list[shapes.PayerSummary]:
        waiting = [p.proposal.payer_id for p in self._proposals.all() if p.status == ProposalStatus.PENDING]
        return [
            shapes.PayerSummary(
                id=p.payer_id,
                name=p.name,
                rule_count=len(self._rules[p.payer_id].active.rules),
                pending_count=waiting.count(p.payer_id),
            )
            for p in self._payers.values()
        ]

    def detail(self, payer_id: str) -> shapes.PayerDetail:
        ref, rules = self.ref(payer_id), self.rules_of(payer_id)
        documents = {d.document_id: d for d in rules.documents.values()}
        uploaded = {p.document.document_id: p for p in self._proposals.all() if p.proposal.payer_id == payer_id}
        documents |= {i: p.document for i, p in uploaded.items()}
        return shapes.PayerDetail(
            id=ref.id,
            name=ref.name,
            rule_set_version=rules.active.version,
            rules=[self._rule(r) for r in rules.active.rules],
            documents=[
                shapes.DocumentSummary(
                    id=d.document_id,
                    kind=d.kind,
                    title=d.title,
                    rule_count=len(self._rules_from(d)),
                    proposal=_link(uploaded.get(d.document_id)),
                )
                for d in documents.values()
            ],
            history=self._history(rules),
        )

    def rules_of(self, payer_id: str) -> PayerRules:
        self.ref(payer_id)
        if payer_id not in self._rules:
            raise not_found(f"Rules of payer {payer_id}")
        return self._rules[payer_id]

    def document(self, document_id: str) -> shapes.PayerDocument:
        document, proposal = self._document(document_id)
        return shapes.PayerDocument(
            id=document.document_id,
            payer_id=document.payer_id,
            kind=document.kind,
            title=document.title,
            text=document.text,
            rules=[self._rule(r) for r in self._rules_from(document)],
            proposal=_link(proposal),
        )

    def source(self, source: RuleSource) -> shapes.Source:
        if source.document_id is not None and source.quote is not None:
            return shapes.DocumentSource(
                document_id=source.document_id, label=self._document(source.document_id)[0].title, quote=source.quote
            )
        return shapes.HistorySource(
            label="From denial remarks", claim_count=len(source.supporting_claim_ids), remark=source.remark
        )

    def _document(self, document_id: str) -> tuple[SourceDocument, StoredProposal | None]:
        """One a rule cites, or an uploaded one, then with its proposal."""
        for uploaded in self._proposals.all():
            if uploaded.document.document_id == document_id:
                return uploaded.document, uploaded
        for rules in self._rules.values():
            if document_id in rules.documents:
                return rules.documents[document_id], None
        raise not_found(f"Document {document_id}")

    def _history(self, rules: PayerRules) -> list[shapes.RuleSetVersion]:
        """Newest first. A version may only add rules and end rules."""
        approved = {p.new_version: p for p in self._approved(rules.payer_id)}
        versions: list[shapes.RuleSetVersion] = []
        before: dict[str, Rule] = {}
        for number in sorted(n for n in rules.versions if n <= rules.active.version):
            now = {r.rule_id: r for r in rules.versions[number].rules}
            ended = [r for i, r in now.items() if i in before and r.effective_to != before[i].effective_to]
            proposal = approved.get(number)
            versions.append(
                shapes.RuleSetVersion(
                    version=number,
                    adds=[self._rule(r) for i, r in now.items() if i not in before],
                    ends=[self._rule(r) for r in ended],
                    approval=proposal and _approval(proposal),
                )
            )
            before = now
        return versions[::-1]

    def _approved(self, payer_id: str) -> list[StoredProposal]:
        stored = self._proposals.all()
        return [p for p in stored if p.proposal.payer_id == payer_id and p.status == ProposalStatus.APPROVED]

    def _rules_from(self, document: SourceDocument) -> list[Rule]:
        rules = self._rules[document.payer_id].active.rules
        return [r for r in rules if r.source.document_id == document.document_id]

    def _rule(self, rule: Rule) -> shapes.Rule:
        return shapes.Rule(
            id=rule.rule_id,
            type=rule.type,
            text=rule_text(rule),
            denial_code=rule.denial_code,
            settings=rule.settings,
            effective_from=rule.effective_from,
            effective_to=rule.effective_to,
            proposed_by_ai=any(p.document.document_id == rule.source.document_id for p in self._proposals.all()),
            source=self.source(rule.source),
        )


def _link(p: StoredProposal | None) -> shapes.ProposalLink | None:
    if p is None:
        return None
    return shapes.ProposalLink(id=p.proposal.proposal_id, status=p.status, result=p.proposal.result)


def _approval(p: StoredProposal) -> shapes.Approval | None:
    decision = shapes.Proposal.model_validate_json(p.shown).decision if p.shown else None
    if decision is None:
        return None
    return shapes.Approval(proposal_id=p.proposal.proposal_id, at=decision.at, edited=p.edited)
