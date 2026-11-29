import type {
  ClaimDetail,
  ClaimFilters,
  ClaimPage,
  Decision,
  DecisionResult,
  NewBulletin,
  PayerDetail,
  PayerDocument,
  PayerSummary,
  Proposal,
  ProposalSummary,
  RuleEdit,
  SuggestionAction,
  SuggestionResult,
} from "./types";

// The one interface the screens use. Two implementations: HTTP and sample data.
export interface Api {
  listClaims(filters: ClaimFilters): Promise<ClaimPage>;
  getClaim(id: string): Promise<ClaimDetail>;
  actOnSuggestion(claimId: string, suggestionId: string, action: SuggestionAction): Promise<SuggestionResult>;
  submitClaim(id: string, confirmWithFindings: boolean): Promise<ClaimDetail>;

  listPayers(): Promise<PayerSummary[]>;
  getPayer(id: string): Promise<PayerDetail>;
  getDocument(id: string): Promise<PayerDocument>;

  addBulletin(bulletin: NewBulletin): Promise<{ proposal_id: string }>;
  listPendingProposals(): Promise<ProposalSummary[]>;
  getProposal(id: string): Promise<Proposal>;
  editProposal(id: string, adds: RuleEdit[]): Promise<Proposal>;
  decide(id: string, decision: Decision): Promise<DecisionResult>;
}

// 4xx/5xx with api.md's {"error": {"code", "message"}}.
export class ApiError extends Error {
  status: number;
  code: string;
  constructor(status: number, code: string, message: string) {
    super(message);
    this.status = status;
    this.code = code;
  }
}
