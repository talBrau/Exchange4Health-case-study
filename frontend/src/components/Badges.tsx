import type { ClaimRow, ProposalResult, ProposalStatus } from "../api/types";
import { Icon, type IconName } from "./Icon";

// Every badge has text and an icon, so status never depends on color alone.
function Badge({ tone, icon, children }: { tone?: "info" | "success" | "danger" | "neutral"; icon?: IconName; children: string }) {
  return (
    <span className={`badge${tone ? ` badge-${tone}` : ""}`}>
      {icon && <Icon name={icon} small />}
      {children}
    </span>
  );
}

export function ClaimBadge({ claim }: { claim: Pick<ClaimRow, "state" | "status"> }) {
  if (claim.state === "paid") return <Badge tone="success" icon="check">Paid</Badge>;
  if (claim.state === "denied") return <Badge tone="danger" icon="x">Denied</Badge>;
  if (claim.status === "suggested_fix") return <Badge tone="info" icon="fix">Suggested fix</Badge>;
  if (claim.status === "needs_review") return <Badge icon="alert">Needs review</Badge>;
  return <Badge tone="success" icon="check">Ready</Badge>;
}

export const ResolvedBadge = () => <Badge tone="success" icon="check">Resolved</Badge>;

export function VisitBadge({ status }: { status: string }) {
  if (status === "verified") return <Badge tone="success" icon="check">Verified</Badge>;
  if (status === "rejected") return <Badge tone="danger" icon="x">Rejected</Badge>;
  return <Badge icon="alert">{status.replaceAll("_", " ")}</Badge>;
}

// Quiet on purpose: a note on the rule, not a status.
export const AiBadge = () => <span className="ai-mark" title="Proposed by AI"><Icon name="spark" small /> AI<span className="sr-only">: proposed by AI</span></span>;

export const KindBadge = ({ kind }: { kind: string }) => <Badge tone="neutral">{kind === "manual" ? "Manual" : "Bulletin"}</Badge>;

export function ProposalBadge({ status, result }: { status: ProposalStatus; result: ProposalResult }) {
  if (status === "rejected" && result !== "rule_change") return <Badge tone="neutral">Closed</Badge>;
  if (status === "approved") return <Badge tone="success" icon="check">Approved</Badge>;
  if (status === "rejected") return <Badge tone="danger" icon="x">Denied</Badge>;
  if (result === "no_change") return <Badge tone="neutral">No rule change</Badge>;
  if (result === "new_type_needed") return <Badge icon="alert">Needs a new rule type</Badge>;
  return <Badge icon="alert">Pending review</Badge>;
}
