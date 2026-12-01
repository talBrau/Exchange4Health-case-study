"""What the assistant can look up. Reads only: there is no tool that edits, submits or approves, and no way to one.

Code counts and adds up, so the model never has to.
"""

import json
import re
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, ValidationError, model_validator

from claimcheck.domain import Authorization
from claimcheck.service import ServiceError, shapes

MAX_ROWS = 20
MAX_TEXT = 150_000
"""Characters looked up for one answer."""


@dataclass(frozen=True)
class Reads:
    """All the assistant is given. Every one of these only reads."""

    claims: Callable[[], list[shapes.ClaimRow]]
    claim: Callable[[str], shapes.ClaimDetail]
    payers: Callable[[], list[shapes.PayerSummary]]
    payer: Callable[[str], shapes.PayerDetail]
    document: Callable[[str], shapes.PayerDocument]
    proposals: Callable[[str], list[shapes.ProposalSummary]]
    authorizations: Callable[[], list[Authorization]]
    units_left: Callable[[Authorization, str | None], int]
    proposal: Callable[[str], shapes.Proposal]


class Ref(BaseModel):
    """Something the assistant looked at or names, for the screen to link to."""

    kind: Literal["claim", "rule", "document", "proposal", "authorization", "search"]
    id: str
    label: str
    payer_id: str | None = None
    document_id: str | None = None


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class SearchClaims(Input):
    """Find, count and add up claims. Gives the exact total, amounts, counts per payer, agency, code and status over
    ALL matching claims, and the first 20 of them. Use it for every count or sum. Fields left out do not filter."""

    state: Literal["open", "submitted", "paid", "denied"] | None = Field(
        default=None, description="open: not submitted yet. submitted: sent, no answer yet. paid, denied: past claims."
    )
    status: shapes.Status | None = Field(default=None, description="Open and submitted claims only.")
    prediction: Literal["paid", "denied"] | None = Field(
        default=None, description="The checker's prediction. Open and submitted claims only."
    )
    code: str | None = Field(
        default=None, description="The one denial code: predicted, or the payer's on a past claim."
    )
    finding: str | None = Field(default=None, description="Any finding with this code, also if another is predicted.")
    payer_id: str | None = None
    agency_id: str | None = None
    patient_id: str | None = None
    service: Literal["T1019", "T1005", "S5125"] | None = None
    service_from: date | None = Field(default=None, description="First date of service, included.")
    service_to: date | None = Field(default=None, description="Last date of service, included.")
    submitted_from: date | None = Field(default=None, description="First submission date, included.")
    submitted_to: date | None = Field(default=None, description="Last submission date, included.")


class GetClaim(Input):
    """One claim in full: findings with evidence, source and next step, suggested fixes, visits, authorization,
    the biller's edits, and for a past claim the payer's answer."""

    claim_id: str


class GetAuthorizations(Input):
    """Look up authorizations by number or by patient: payer, patient, service, dates, units approved and units left.
    With claim_id: also whether each one covers that claim, and the units left before it, next to the units it bills."""

    auth_id: str | None = None
    patient_id: str | None = None
    claim_id: str | None = None

    @model_validator(mode="after")
    def _something(self) -> "GetAuthorizations":
        if not ((self.auth_id or "").strip() or (self.patient_id or "").strip()):
            raise ValueError("give an auth_id or a patient_id")
        return self


class GetRules(Input):
    """The payers and their rules in plain words, with dates of service, denial code and source, and the list of
    their documents. Without payer_id: all payers."""

    payer_id: str | None = None


class GetDocument(Input):
    """The full text of one payer manual or bulletin."""

    document_id: str


class GetProposals(Input):
    """Bulletins that were uploaded and what the AI reader proposed from them: the change in plain words, the decision,
    and how many open claims would change. Only a person approves or rejects."""

    status: Literal["pending", "approved", "rejected"] | None = None


TOOLS: dict[str, type[Input]] = {
    "search_claims": SearchClaims,
    "get_claim": GetClaim,
    "get_authorizations": GetAuthorizations,
    "get_rules": GetRules,
    "get_document": GetDocument,
    "get_proposals": GetProposals,
}


def definitions() -> list[dict[str, Any]]:
    return [
        {"name": name, "description": " ".join((t.__doc__ or "").split()), "input_schema": t.model_json_schema()}
        for name, t in TOOLS.items()
    ]


class Lookups:
    """Runs the tools for one answer and remembers what was looked at."""

    def __init__(self, reads: Reads) -> None:
        self._reads = reads
        self._read_so_far = 0
        self._sources: dict[tuple[str, str], Ref] = {}
        self._rules_of: set[str] = set()

    def sources(self, text: str) -> list[Ref]:
        """What was looked at. Of a payer's whole rule list, only the rules the answer names."""
        named = {(r.kind, r.id): r for r in links(text, self._reads) if r.kind == "rule" and r.payer_id in self._rules_of}
        return list((self._sources | named).values())

    def run(self, name: str, arguments: object) -> tuple[str, bool]:
        """The result for the model, and whether it worked."""
        try:
            result = json.dumps(self._call(name, arguments), default=str, ensure_ascii=False)
        except ValidationError as e:
            problems = "; ".join(f"{'.'.join(map(str, x['loc']))}: {x['msg']}" for x in e.errors())
            return f"Unreadable input: {problems}", False
        except ServiceError as e:
            return e.message, False
        if self._read_so_far + len(result) > MAX_TEXT:
            return "Too much was looked up for one question. Answer with what you have, or ask to narrow it.", False
        self._read_so_far += len(result)
        return result, True

    def _call(self, name: str, arguments: object) -> object:
        if name not in TOOLS:
            raise ServiceError(404, "not_found", f"There is no tool {name}.")
        match TOOLS[name].model_validate(arguments):
            case SearchClaims() as search:
                return self._search(search)
            case GetClaim(claim_id=claim_id):
                return self._claim(claim_id.strip().upper())
            case GetAuthorizations() as wanted:
                return self._authorizations(wanted)
            case GetRules(payer_id=payer_id):
                return [self._payer(i) for i in ([payer_id] if payer_id else [p.id for p in self._reads.payers()])]
            case GetDocument(document_id=document_id):
                return self._document(document_id)
            case GetProposals(status=status):
                return [self._proposal(p.id) for p in self._reads.proposals(status or "")]
        raise AssertionError(name)

    def _saw(self, ref: Ref) -> None:
        self._sources[ref.kind, ref.id] = ref

    def _search(self, search: SearchClaims) -> object:
        rows = [r for r in self._reads.claims() if _matches(r, search)]
        filters = ", ".join(f"{k}={v}" for k, v in search.model_dump(exclude_none=True).items()) or "all"
        count = f"{len(rows):,} claim{'' if len(rows) == 1 else 's'}"
        self._saw(Ref(kind="search", id=filters, label=f"{count}: {filters}"))
        shown = rows[:MAX_ROWS]
        return {
            "total_claims": len(rows),
            "total_amount": _amount(rows),
            "total_units": sum(r.units for r in rows),
            "by_state": _groups(rows, lambda r: [r.state]),
            "by_status": _groups(rows, lambda r: [r.status]),
            "by_payer": _groups(rows, lambda r: [f"{r.payer.id} {r.payer.name}"]),
            "by_agency": _groups(rows, lambda r: [r.agency_id]),
            "by_service": _groups(rows, lambda r: [r.service]),
            "by_code_predicted_or_from_payer": _groups(rows, lambda r: [_code(r)]),
            "by_finding_a_claim_can_have_several": _groups(
                [r for r in rows if r.state in ("open", "submitted")], lambda r: r.codes
            ),
            "first_claims": [r.model_dump(mode="json", exclude={"payer"}) | {"payer": r.payer.name} for r in shown],
            "claims_not_listed": len(rows) - len(shown),
        }

    def _claim(self, claim_id: str) -> object:
        claim = self._reads.claim(claim_id)
        self._saw(_claim_ref(claim))
        for finding in claim.findings:
            self._saw(_rule_ref(finding.rule_id, claim.payer.id, finding.source))
        result = claim.model_dump(mode="json")
        _remarks_named([f["source"] for f in result["findings"]])
        for visit, shown in zip(claim.visits, result["visits"], strict=True):
            shown["minutes"] = _minutes(visit)
        result["verified_minutes"] = sum(_minutes(v) for v in claim.visits if v.status == "verified")
        result["days_from_service_to_submission"] = (claim.submitted_date - claim.service_date).days
        return result

    def _authorizations(self, wanted: GetAuthorizations) -> object:
        ids = [(i or "").strip().upper() for i in (wanted.auth_id, wanted.patient_id, wanted.claim_id)]
        auth_id, patient_id, claim_id = ids
        found = [
            a
            for a in self._reads.authorizations()
            if auth_id in ("", a.auth_id) and patient_id in ("", a.patient_id)
        ]
        claim = self._reads.claim(claim_id) if claim_id else None
        if claim:
            self._saw(_claim_ref(claim))
        shown = []
        for a in found[:MAX_ROWS]:
            self._saw(Ref(kind="authorization", id=a.auth_id, label=a.auth_id, payer_id=a.payer_id))
            row = a.model_dump(mode="json") | {"units_left_after_all_claims": self._reads.units_left(a, None)}
            if claim:
                row["for_claim"] = {
                    "claim_id": claim.id,
                    "same_payer": a.payer_id == claim.payer.id,
                    "same_patient": a.patient_id == claim.patient_id,
                    "same_service": a.service_code == claim.service,
                    "service_date_within_dates": a.start_date <= claim.service_date <= a.end_date,
                    "units_left_before_this_claim": self._reads.units_left(a, claim.id),
                    "units_this_claim_bills": claim.units,
                }
            shown.append(row)
        return {"total": len(found), "authorizations": shown}

    def _payer(self, payer_id: str) -> object:
        payer = self._reads.payer(payer_id)
        self._rules_of.add(payer_id)
        result = payer.model_dump(mode="json", exclude={"history"})
        _remarks_named([r["source"] for r in result["rules"]])
        return result

    def _document(self, document_id: str) -> object:
        document = self._reads.document(document_id)
        self._saw(_document_ref(document))
        return document.model_dump(mode="json", include={"id", "payer_id", "kind", "title", "text", "proposal"})

    def _proposal(self, proposal_id: str) -> object:
        proposal = self._reads.proposal(proposal_id)
        self._saw(_proposal_ref(proposal))
        rules = {"id", "denial_code", "settings", "quote", "effective_from", "effective_to"}
        shown = proposal.model_dump(
            mode="json",
            include={
                "id": True,
                "payer": True,
                "status": True,
                "result": True,
                "summary": True,
                "message": True,
                "document": {"id", "title"},
                "changes": True,
                "existing": True,
                "adds": {"__all__": rules},
                "ends": {"__all__": rules},
                "decision": True,
            },
        )
        affected = proposal.affected
        shown["open_claims_that_would_change"] = None if affected is None else len(affected)
        shown["claims_per_code_gained"] = _per_code([set(a.after) - set(a.before) for a in affected or []])
        shown["claims_per_code_lost"] = _per_code([set(a.before) - set(a.after) for a in affected or []])
        shown["by_change"] = _changes(affected or [])
        return shown


def links(text: str, reads: Reads) -> list[Ref]:
    """The claims, rules, documents and proposals the text names. An id that does not exist gets no link."""
    words = set(re.findall(r"[\w-]+", text))
    found = [_claim_ref(r) for r in reads.claims() if r.id in words]
    for payer in (reads.payer(p.id) for p in reads.payers()):
        found += [_rule_ref(r.id, payer.id, r.source) for r in payer.rules if r.id in words]
        for d in payer.documents:
            if d.id in words or d.title in text:
                found.append(Ref(kind="document", id=d.id, label=d.title, payer_id=payer.id, document_id=d.id))
    found += [_proposal_ref(reads.proposal(p.id)) for p in reads.proposals("") if p.id in words]
    return found


def _matches(row: shapes.ClaimRow, s: SearchClaims) -> bool:
    undecided = row.state in ("open", "submitted")
    return (
        s.state in (None, row.state)
        and s.status in (None, row.status)
        and (s.prediction is None or (undecided and (s.prediction == "denied") == (row.predicted_code is not None)))
        and (s.code is None or s.code == _code(row))
        and (s.finding is None or (undecided and s.finding in row.codes))
        and s.payer_id in (None, row.payer.id)
        and s.agency_id in (None, row.agency_id)
        and s.patient_id in (None, row.patient_id)
        and s.service in (None, row.service)
        and (s.service_from or row.service_date) <= row.service_date <= (s.service_to or row.service_date)
        and (s.submitted_from or row.submitted_date) <= row.submitted_date <= (s.submitted_to or row.submitted_date)
    )


def _code(row: shapes.ClaimRow) -> str | None:
    return row.codes[0] if row.state == "denied" and row.codes else row.predicted_code


def _groups(rows: list[shapes.ClaimRow], keys: Callable[[shapes.ClaimRow], list[Any]]) -> dict[str, object]:
    groups: dict[str, list[shapes.ClaimRow]] = {}
    for row in rows:
        for key in keys(row):
            if key is not None:
                groups.setdefault(key, []).append(row)
    ordered = sorted(groups.items(), key=lambda g: (-len(g[1]), g[0]))
    return {key: {"claims": len(group), "amount": _amount(group)} for key, group in ordered}


def _changes(affected: list[shapes.AffectedClaim]) -> list[dict[str, object]]:
    """Counted here, with the claims that change in the same way together."""
    groups: dict[tuple[tuple[str, ...], ...], list[str]] = {}
    for a in affected:
        groups.setdefault((tuple(a.before), tuple(a.after)), []).append(a.claim_id)
    return [
        {"codes_before": before, "codes_after": after, "claims": len(ids), "examples": ids[:MAX_ROWS]}
        for (before, after), ids in groups.items()
    ]


def _per_code(codes: list[set[str]]) -> dict[str, int]:
    return dict(Counter(code for one in codes for code in sorted(one)))


def _remarks_named(sources: list[dict[str, Any]]) -> None:
    """Only some of the denials a history source counts have this remark. The name has to say so."""
    for source in sources:
        if source["kind"] == "history":
            source["remark_on_some_of_them"] = source.pop("remark")


def _amount(rows: list[shapes.ClaimRow]) -> str:
    return f"{sum((Decimal(r.amount) for r in rows), Decimal()):.2f}"


def _minutes(visit: shapes.Visit) -> int:
    return int((datetime.fromisoformat(visit.clock_out) - datetime.fromisoformat(visit.clock_in)).total_seconds() // 60)


def _claim_ref(claim: shapes.ClaimRow) -> Ref:
    return Ref(kind="claim", id=claim.id, label=claim.id, payer_id=claim.payer.id)


def _rule_ref(rule_id: str, payer_id: str, source: shapes.Source) -> Ref:
    document_id = source.document_id if isinstance(source, shapes.DocumentSource) else None
    return Ref(kind="rule", id=rule_id, label=rule_id, payer_id=payer_id, document_id=document_id)


def _document_ref(d: shapes.PayerDocument) -> Ref:
    return Ref(kind="document", id=d.id, label=d.title, payer_id=d.payer_id, document_id=d.id)


def _proposal_ref(p: shapes.Proposal) -> Ref:
    return Ref(kind="proposal", id=p.id, label=f"Proposal: {p.document.title}", payer_id=p.payer.id, document_id=p.document.id)
