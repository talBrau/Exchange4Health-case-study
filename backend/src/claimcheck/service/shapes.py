"""The JSON the screens send and receive. Contract: context/api.md."""

import unicodedata
from datetime import date
from typing import Annotated, Any, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field, JsonValue, StringConstraints

ClaimState = Literal["open", "submitted", "paid", "denied"]
Status = Literal["suggested_fix", "needs_review", "ready"]
Action = Literal["accept", "dismiss", "undo"]

# --- requests ---


class Request(BaseModel):
    model_config = ConfigDict(extra="forbid")


class ClaimFilters(Request):
    state: ClaimState = "open"
    status: Status | Literal[""] = ""
    payer: str = ""
    agency: str = ""
    code: str = ""
    q: str = ""
    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=50, ge=1, le=200)


Id = Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, min_length=1, max_length=32)]
Modifier = Annotated[str, StringConstraints(strip_whitespace=True, to_upper=True, pattern=r"^\s*[A-Za-z0-9]{2}\s*$")]


class ClaimEdit(Request):
    """Only the fields sent are changed, so the defaults here are never used."""

    # 96 units are 24 hours, and a claim is for one day.
    units: int = Field(default=1, strict=True, gt=0, le=96)
    modifier: Modifier | None = None
    auth_id: Id | None = None
    frequency_code: Literal[1, 7] = 1
    original_claim_id: Id | None = None

    def changes(self) -> dict[str, str | None]:
        sent = self.model_dump(exclude_unset=True)
        return {field: None if value is None else str(value) for field, value in sent.items()}


class SuggestionAction(Request):
    action: Action


class Submit(Request):
    confirm_with_findings: bool = False


def _plain(text: str) -> str:
    """One kind of line end, as the rule loader reads files, so a quote over two lines is found again."""
    text = text.removeprefix("\ufeff").replace("\r\n", "\n").replace("\r", "\n")
    if any(unicodedata.category(c) == "Cc" and c not in "\n\t" for c in text):
        raise ValueError("contains control characters, so it is not plain text")
    if not text.strip():
        raise ValueError("is empty")
    return text


def _one_line(text: str) -> str:
    if not text.isprintable():
        raise ValueError("must be one line of plain text")
    return text


class NewBulletin(Request):
    payer_id: str
    title: Annotated[
        str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120), AfterValidator(_one_line)
    ]
    text: Annotated[str, StringConstraints(max_length=50_000), AfterValidator(_plain)]


class ProposalFilters(Request):
    status: Literal["pending", "approved", "rejected", ""] = ""


class AddEdit(Request):
    id: str
    settings: dict[str, JsonValue]
    effective_from: date | None
    effective_to: date | None


class EndEdit(Request):
    id: str
    effective_to: date


class ProposalEdit(Request):
    adds: list[AddEdit] = []
    ends: list[EndEdit] = []


class Approve(Request):
    action: Literal["approve"]
    revision: int


class Reject(Request):
    action: Literal["reject"]
    reason: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


Decide = Annotated[Approve | Reject, Field(discriminator="action")]

# --- responses ---


class PayerRef(BaseModel):
    id: str
    name: str


class DocumentSource(BaseModel):
    kind: Literal["document"] = "document"
    document_id: str
    label: str
    quote: str


class HistorySource(BaseModel):
    kind: Literal["history"] = "history"
    label: str
    claim_count: int
    remark: str | None


Source = DocumentSource | HistorySource


class Evidence(BaseModel):
    claim: str
    record_label: str
    record: str


class Finding(BaseModel):
    id: str
    code: str
    title: str
    message: str
    next_step: str
    resolved: bool
    evidence: Evidence
    rule_id: str
    source: Source


class Suggestion(BaseModel):
    id: str
    field: str
    current: str | None
    proposed: str
    reason: str
    resolves: list[str]
    state: Literal["pending", "accepted", "dismissed"]


class Edit(BaseModel):
    field: str
    original: str | None
    current: str | None


class Visit(BaseModel):
    id: str
    clock_in: str
    clock_out: str
    status: str


class Authorization(BaseModel):
    id: str
    start: date
    end: date
    units: int
    units_left: int


class Outcome(BaseModel):
    status: str
    paid_amount: str | None
    code: str | None
    remark: str | None


class ClaimRow(BaseModel):
    id: str
    agency_id: str
    payer: PayerRef
    patient_id: str
    service: str
    service_date: date
    submitted_date: date
    units: int
    amount: str
    state: ClaimState
    status: Status | None
    codes: list[str]
    predicted_code: str | None


class ClaimDetail(ClaimRow):
    auth_id: str | None
    modifier: str | None
    frequency_code: int
    original_claim_id: str | None
    edits: list[Edit]
    findings: list[Finding]
    note: str | None
    suggestions: list[Suggestion]
    visits: list[Visit]
    authorization: Authorization | None
    outcome: Outcome | None


class ClaimPage(BaseModel):
    items: list[ClaimRow]
    total: int
    page: int
    page_size: int
    counts: dict[ClaimState, int]


class ClaimChange(BaseModel):
    claim: ClaimDetail
    also_changed: list[str]


class Rule(BaseModel):
    id: str
    type: str
    text: str
    denial_code: str
    settings: dict[str, Any]
    effective_from: date | None
    effective_to: date | None
    proposed_by_ai: bool
    source: Source


class PayerSummary(BaseModel):
    id: str
    name: str
    rule_count: int
    pending_count: int


class ProposalLink(BaseModel):
    id: str
    status: str
    result: str


class DocumentSummary(BaseModel):
    id: str
    kind: str
    title: str
    rule_count: int
    proposal: ProposalLink | None


class Approval(BaseModel):
    proposal_id: str
    at: str
    edited: bool


class RuleSetVersion(BaseModel):
    version: int
    adds: list[Rule]
    ends: list[Rule]
    approval: Approval | None


class PayerDetail(BaseModel):
    id: str
    name: str
    rule_set_version: int
    rules: list[Rule]
    documents: list[DocumentSummary]
    history: list[RuleSetVersion]


class PayerDocument(BaseModel):
    id: str
    payer_id: str
    kind: str
    title: str
    text: str
    rules: list[Rule]
    proposal: ProposalLink | None


class AffectedClaim(BaseModel):
    claim_id: str
    before: list[str]
    after: list[str]
    fix_before: list[str]
    fix_after: list[str]


class Note(BaseModel):
    text: str
    quote: str


class ChangePart(BaseModel):
    rule_id: str
    kind: Literal["new", "stays", "ended"]
    text: str
    label: str
    effective_from: date | None
    effective_to: date | None


class ChangeEdit(BaseModel):
    label: str
    original: str | None
    current: str | None


class Change(BaseModel):
    adds: list[str]
    ends: list[str]
    parts: list[ChangePart]
    one_date: bool
    effective_from: date | None
    gaps: list[str]
    notes: list[Note]
    edits: list[ChangeEdit]
    fields: list[str]


class ProposedEnd(BaseModel):
    id: str
    denial_code: str | None
    text: str
    quote: str
    effective_to: date
    current_effective_to: date | None
    edits: list[Edit]


class ProposedRule(BaseModel):
    id: str
    denial_code: str
    text: str
    quote: str
    type: str
    settings: dict[str, Any]
    settings_schema: dict[str, dict[str, Any]]
    effective_from: date | None
    effective_to: date | None
    edits: list[Edit]


class Check(BaseModel):
    name: str
    ok: bool
    message: str | None


class Decision(BaseModel):
    at: str
    reason: str | None
    edited: bool
    rule_set_version: int | None


class ProposalDocument(BaseModel):
    id: str
    title: str
    text: str


class ProposalSummary(BaseModel):
    id: str
    payer: PayerRef
    document_id: str
    title: str
    summary: str
    result: str
    status: str


class Proposal(BaseModel):
    id: str
    payer: PayerRef
    status: str
    document: ProposalDocument
    result: str
    summary: str
    message: str | None
    unsupported_quotes: list[str]
    changes: list[Change]
    effect: str | None
    ends: list[ProposedEnd]
    adds: list[ProposedRule]
    checks: list[Check]
    affected: list[AffectedClaim] | None
    can_approve: bool
    revision: int
    decision: Decision | None


class NewProposal(BaseModel):
    proposal_id: str


class DecisionResult(BaseModel):
    proposal: Proposal
    rule_set_version: int
    changed_claims: list[str]
