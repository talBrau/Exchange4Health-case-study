"""Payers, their active rules, and the documents the rules come from. Read only."""

from claimcheck.domain import Payer, Rule, RuleSource, SourceDocument
from claimcheck.rules import PayerRules
from claimcheck.rules.wording import rule_text
from claimcheck.service import shapes
from claimcheck.service.errors import not_found


class PayerService:
    def __init__(self, payers: list[Payer], rules: dict[str, PayerRules]) -> None:
        self._payers = {p.payer_id: p for p in payers}
        self._rules = rules
        self._documents = {d.document_id: d for r in rules.values() for d in r.documents.values()}

    def ref(self, payer_id: str) -> shapes.PayerRef:
        if payer_id not in self._payers:
            raise not_found(f"Payer {payer_id}")
        return shapes.PayerRef(id=payer_id, name=self._payers[payer_id].name)

    def all(self) -> list[shapes.PayerSummary]:
        return [
            shapes.PayerSummary(
                id=p.payer_id, name=p.name, rule_count=len(self._rules[p.payer_id].active.rules), pending_count=0
            )
            for p in self._payers.values()
        ]

    def detail(self, payer_id: str) -> shapes.PayerDetail:
        ref, rules = self.ref(payer_id), self._rules.get(payer_id)
        if rules is None:
            raise not_found(f"Rules of payer {payer_id}")
        return shapes.PayerDetail(
            id=ref.id,
            name=ref.name,
            rule_set_version=rules.active.version,
            rules=[self._rule(r) for r in rules.active.rules],
            documents=[
                shapes.DocumentSummary(id=d.document_id, kind=d.kind, title=d.title, rule_count=len(self._rules_from(d)))
                for d in rules.documents.values()
            ],
        )

    def document(self, document_id: str) -> shapes.PayerDocument:
        document = self._documents.get(document_id)
        if document is None:
            raise not_found(f"Document {document_id}")
        return shapes.PayerDocument(
            id=document.document_id,
            payer_id=document.payer_id,
            kind=document.kind,
            title=document.title,
            text=document.text,
            rules=[self._rule(r) for r in self._rules_from(document)],
            proposal_id=None,
        )

    def source(self, source: RuleSource) -> shapes.Source:
        if source.document_id is not None and source.quote is not None:
            return shapes.DocumentSource(
                document_id=source.document_id, label=self._documents[source.document_id].title, quote=source.quote
            )
        return shapes.HistorySource(
            label="From denial remarks", claim_count=len(source.supporting_claim_ids), remark=source.remark
        )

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
            proposed_by_ai=False,
            source=self.source(rule.source),
        )
