// Every shape in context/api.md. Dates are "YYYY-MM-DD", money is a string.

export type ClaimState = "open" | "submitted" | "paid" | "denied";
export type ClaimStatus = "suggested_fix" | "needs_review" | "ready";

export interface PayerRef {
  id: string;
  name: string;
}

export interface ClaimRow {
  id: string;
  agency_id: string;
  payer: PayerRef;
  patient_id: string;
  service: string;
  service_date: string;
  submitted_date: string;
  units: number;
  amount: string;
  state: ClaimState;
  status: ClaimStatus | null;
  codes: string[];
  predicted_code: string | null;
}

export type Source =
  | { kind: "document"; document_id: string; label: string; quote: string }
  | { kind: "history"; label: string; claim_count: number; remark: string | null };

export interface Finding {
  id: string;
  code: string;
  title: string;
  message: string;
  next_step: string;
  resolved: boolean;
  evidence: { claim: string; record_label: string; record: string };
  rule_id: string;
  source: Source;
}

export type SuggestionField = "units" | "modifier" | "auth_id";
export type SuggestionState = "pending" | "accepted" | "dismissed";

export interface Suggestion {
  id: string;
  field: SuggestionField;
  current: string | null;
  proposed: string;
  reason: string;
  resolves: string[];
  state: SuggestionState;
}

export type EditField = SuggestionField | "frequency_code" | "original_claim_id";

// One field that differs from what was imported.
export interface Edit {
  field: EditField;
  original: string | null;
  current: string | null;
}

// What the biller may change. Only the fields given change.
export interface ClaimEdit {
  units?: number;
  modifier?: string | null;
  auth_id?: string | null;
  frequency_code?: number;
  original_claim_id?: string | null;
}

export interface Visit {
  id: string;
  clock_in: string;
  clock_out: string;
  status: string;
}

export interface Authorization {
  id: string;
  start: string;
  end: string;
  units: number;
  units_left: number;
}

export interface Outcome {
  status: "paid" | "denied";
  paid_amount: string | null;
  code: string | null;
  remark: string | null;
}

export interface ClaimDetail extends ClaimRow {
  auth_id: string | null;
  modifier: string | null;
  frequency_code: number;
  original_claim_id: string | null;
  edits: Edit[];
  note?: string | null;
  findings: Finding[];
  suggestions: Suggestion[];
  visits: Visit[];
  authorization: Authorization | null;
  outcome: Outcome | null;
}

export interface ClaimFilters {
  state: ClaimState;
  status: ClaimStatus | "";
  payer: string;
  agency: string;
  code: string;
  q: string;
  page: number;
  page_size: number;
}

export interface ClaimPage {
  items: ClaimRow[];
  total: number;
  page: number;
  page_size: number;
  counts: Record<ClaimState, number>;
}

export type SuggestionAction = "accept" | "dismiss" | "undo";

export interface ClaimChange {
  claim: ClaimDetail;
  also_changed: string[];
}

export interface Rule {
  id: string;
  type: string;
  text: string;
  denial_code: string;
  settings: Record<string, string | number>;
  effective_from: string | null;
  effective_to: string | null;
  proposed_by_ai: boolean;
  source: Source;
}

export interface PayerSummary {
  id: string;
  name: string;
  rule_count: number;
  pending_count: number;
}

export interface DocumentSummary {
  id: string;
  kind: "manual" | "bulletin";
  title: string;
  rule_count: number;
  proposal: ProposalLink | null;
}

export interface ProposalLink {
  id: string;
  status: ProposalStatus;
  result: ProposalResult;
}

export interface RuleSetVersion {
  version: number;
  adds: Rule[];
  ends: Rule[];
  approval: { proposal_id: string; at: string; edited: boolean } | null;
}

export interface PayerDetail {
  id: string;
  name: string;
  rule_set_version: number;
  rules: Rule[];
  documents: DocumentSummary[];
  history: RuleSetVersion[];
}

export interface PayerDocument {
  id: string;
  payer_id: string;
  kind: "manual" | "bulletin";
  title: string;
  text: string;
  rules: Rule[];
  proposal: ProposalLink | null;
}

export type ProposalResult = "rule_change" | "no_change" | "new_type_needed";
export type ProposalStatus = "pending" | "approved" | "rejected";

export interface ProposalSummary {
  id: string;
  payer: PayerRef;
  document_id: string;
  title: string;
  summary: string;
  result: ProposalResult;
  status: ProposalStatus;
}

export interface Check {
  name: string;
  ok: boolean;
  message: string | null;
}

export interface AffectedClaim {
  claim_id: string;
  before: string[];
  after: string[];
  fix_before: string[];
  fix_after: string[];
}

// A value a person changed from what the AI wrote.
export interface ProposalFieldEdit {
  field: string;
  original: string | null;
  current: string | null;
}

export interface SettingSchema {
  type?: string;
  enum?: string[];
  maximum?: number;
  description?: string;
}

export interface ProposedEnd {
  id: string;
  denial_code: string | null;
  text: string;
  quote: string;
  effective_to: string;
  current_effective_to: string | null;
  edits: ProposalFieldEdit[];
}

export interface ProposedRule {
  id: string;
  denial_code: string;
  text: string;
  quote: string;
  type: string;
  settings: Record<string, unknown>;
  settings_schema: Record<string, SettingSchema>;
  effective_from: string | null;
  effective_to: string | null;
  edits: ProposalFieldEdit[];
}

export interface ChangePart {
  rule_id: string;
  kind: "new" | "stays" | "ended";
  text: string;
  label: string;
  effective_from: string | null;
  effective_to: string | null;
}

// One subject of a proposal, as a person reads it.
export interface ProposalChange {
  adds: string[];
  ends: string[];
  parts: ChangePart[];
  one_date: boolean;
  effective_from: string | null;
  gaps: string[];
  notes: { text: string; quote: string }[];
  edits: { label: string; original: string | null; current: string | null }[];
  fields: string[];
}

export interface Proposal {
  id: string;
  payer: PayerRef;
  status: ProposalStatus;
  document: { id: string; title: string; text: string };
  result: ProposalResult;
  summary: string;
  message: string | null;
  unsupported_quotes: string[];
  changes: ProposalChange[];
  effect: string | null;
  ends: ProposedEnd[];
  adds: ProposedRule[];
  checks: Check[];
  affected: AffectedClaim[] | null;
  can_approve: boolean;
  revision: number;
  decision: { at: string; reason: string | null; edited: boolean; rule_set_version: number | null } | null;
}

export interface ProposalEdit {
  adds?: { id: string; settings: Record<string, unknown>; effective_from: string | null; effective_to: string | null }[];
  ends?: { id: string; effective_to: string }[];
}

export type Decision = { action: "approve"; revision: number } | { action: "reject"; reason: string };

export interface DecisionResult {
  proposal: Proposal;
  rule_set_version: number;
  changed_claims: string[];
}

export interface NewBulletin {
  payer_id: string;
  title: string;
  text: string;
}
