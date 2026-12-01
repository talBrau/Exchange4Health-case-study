"""The JSON the screens send and receive. Contract: context/api.md."""

from datetime import date
from typing import Annotated, Any, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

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


class DocumentSummary(BaseModel):
    id: str
    kind: str
    title: str
    rule_count: int


class PayerDetail(BaseModel):
    id: str
    name: str
    rule_set_version: int
    rules: list[Rule]
    documents: list[DocumentSummary]


class PayerDocument(BaseModel):
    id: str
    payer_id: str
    kind: str
    title: str
    text: str
    rules: list[Rule]
    proposal_id: str | None
