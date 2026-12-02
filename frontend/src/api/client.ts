import type {
  ClaimChange,
  ClaimDetail,
  ClaimEdit,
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
  SuggestionAction,
} from "./types";

// The one interface the screens use. Two implementations: HTTP and sample data.
export interface Api {
  listClaims(filters: ClaimFilters): Promise<ClaimPage>;
  listAgencies(): Promise<string[]>;
  getClaim(id: string): Promise<ClaimDetail>;
  editClaim(id: string, changes: ClaimEdit): Promise<ClaimChange>;
  actOnSuggestion(claimId: string, suggestionId: string, action: SuggestionAction): Promise<ClaimChange>;
  submitClaim(id: string, confirmWithFindings: boolean): Promise<ClaimDetail>;

  listPayers(): Promise<PayerSummary[]>;
  getPayer(id: string): Promise<PayerDetail>;
  getDocument(id: string): Promise<PayerDocument>;

  addBulletin(bulletin: NewBulletin): Promise<{ proposal_id: string }>;
  listPendingProposals(): Promise<ProposalSummary[]>;
  getProposal(id: string): Promise<Proposal>;
  decide(id: string, decision: Decision): Promise<DecisionResult>;

  // Demo only: back to the demo's start. 404 when the API does not run with --demo.
  resetDemo(): Promise<void>;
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
