import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import type { DecisionResult, Proposal } from "../api/types";
import { ProposalBadge } from "../components/Badges";
import { DocumentText, hasMore } from "../components/DocumentText";
import { Icon } from "../components/Icon";
import { ErrorState, Loaded } from "../components/States";
import { useApi } from "../lib/api";
import { fmtDate, plural } from "../lib/format";
import { useLoad } from "../lib/useLoad";
import { ChangeBlock, Checks } from "./ProposalParts";

export function ProposalPage() {
  const { id = "" } = useParams();
  const { api, version } = useApi();
  const proposal = useLoad(() => api.getProposal(id), id + version);
  return (
    <div className="page review">
      <Link className="back" to="/payers"><Icon name="left" small /> Payers</Link>
      <Loaded state={proposal}>{(p) => <Review key={p.id} proposal={p} onChange={proposal.setData} onReload={proposal.reload} />}</Loaded>
    </div>
  );
}

function Review({ proposal: p, onChange, onReload }: { proposal: Proposal; onChange: (p: Proposal) => void; onReload: () => void }) {
  const { api, refresh } = useApi();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<Error | null>(null);
  const [changed, setChanged] = useState<string[]>([]);
  const pending = p.status === "pending";
  const isChange = p.result === "rule_change";

  async function run<T>(action: () => Promise<T>, done: (result: T) => void) {
    setBusy(true);
    setError(null);
    try {
      done(await action());
    } catch (e) {
      setError(e as Error);
    } finally {
      setBusy(false);
    }
  }

  const decided = (result: DecisionResult) => {
    setChanged(result.changed_claims);
    onChange(result.proposal);
    refresh();
  };

  return (
    <>
      <header className="review-head">
        <h1>{p.payer.name}, {p.document.title}</h1>
        {!(pending && isChange) && <ProposalBadge status={p.status} result={p.result} />}
      </header>

      {p.decision && <DecisionBanner proposal={p} changed={changed} />}

      {p.changes.map((c, i) => <ChangeBlock key={i} change={c} />)}

      {p.result === "no_change" && <p className="review-none">The AI found no rule change in this bulletin.</p>}
      {p.message && (
        <div className="card warn review-section">
          <strong>{isChange ? "Not covered by these rules" : "Needs a new rule type"}</strong>
          <span style={{ whiteSpace: "pre-line" }}>{p.message}</span>
          <span className="muted">Goes to a developer</span>
        </div>
      )}

      {isChange && <Checks checks={p.checks} />}
      <Bulletin proposal={p} />
      {isChange && <Effect proposal={p} />}
      {isChange && <RuleText yaml={p.rule_yaml} />}

      {error && <ErrorState error={error} onRetry={() => { setError(null); onReload(); }} />}
      {pending && (
        <div className="review-actions">
          {isChange && (
            <button className="btn btn-primary" disabled={busy || !p.can_approve}
              onClick={() => run(() => api.decide(p.id, { action: "approve" }), decided)}>
              Approve
            </button>
          )}
          <button className="btn" disabled={busy} onClick={() => run(() => api.decide(p.id, { action: "reject" }), decided)}>
            {isChange ? "Deny" : "Close"}
          </button>
        </div>
      )}

    </>
  );
}

// Only the paragraphs with a source sentence, and the rest on request.
function Bulletin({ proposal: p }: { proposal: Proposal }) {
  const [whole, setWhole] = useState(false);
  return (
    <section className="review-section">
      <h2>What the bulletin says</h2>
      <DocumentText text={p.document.text} quotes={p.quotes} onlyMarked={!whole} />
      {hasMore(p.document.text, p.quotes) && (
        <button className="link-btn" aria-expanded={whole} onClick={() => setWhole(!whole)}>{whole ? "Show less" : "Show the whole bulletin"}</button>
      )}
    </section>
  );
}

function Effect({ proposal: p }: { proposal: Proposal }) {
  const [open, setOpen] = useState(false);
  return (
    <section className="review-section">
      <h2>What it changes</h2>
      <p>
        {p.effect ?? "Not known."}{" "}
        {!!p.affected?.length && (
          <button className="link-btn" aria-expanded={open} onClick={() => setOpen(!open)}>{open ? "Hide the claims" : "See the claims"}</button>
        )}
      </p>
      {open && p.affected && (
        <div className="table-wrap">
          <table className="table">
            <thead><tr><th scope="col">Claim</th><th scope="col">Now</th><th scope="col">With this rule</th></tr></thead>
            <tbody>
              {p.affected.map((a) => (
                <tr key={a.claim_id}>
                  <td><Link className="num" to={`/claims?claim=${a.claim_id}`}>{a.claim_id}</Link></td>
                  <td><Outcome codes={a.before} fixes={a.fix_before} /></td>
                  <td><Outcome codes={a.after} fixes={a.fix_after} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

const Outcome = ({ codes, fixes }: { codes: string[]; fixes: string[] }) => (
  <span className="row-actions">
    {codes.length ? codes.map((c) => <span key={c} className="code">{c}</span>) : <><Icon name="check" small /> Ready</>}
    {fixes.length > 0 && <span className="muted">Fix: {fixes.join(", ")}</span>}
  </span>
);

// As it would be written to the payer's rule file.
function RuleText({ yaml }: { yaml: Proposal["rule_yaml"] }) {
  return (
    <details className="rule-text">
      <summary>See the rule</summary>
      {yaml.ends && <><h2>Ends</h2><pre>{yaml.ends}</pre></>}
      {yaml.adds && <><h2>Adds</h2><pre>{yaml.adds}</pre></>}
    </details>
  );
}

function DecisionBanner({ proposal: p, changed }: { proposal: Proposal; changed: string[] }) {
  const { at, rule_set_version } = p.decision!;
  const what = p.status === "approved" ? `Approved. Rule set v${rule_set_version}` : p.result === "rule_change" ? "Denied. Nothing changed" : "Closed";
  return (
    <div className="banner" role="status" ref={showIt}>
      <Icon name="check" />
      <span className="grow">
        {what} · {fmtDate(at.slice(0, 10))}
        {changed.length > 0 && <> · {plural(changed.length, "claim")} changed</>}
      </span>
    </div>
  );
}

// The buttons are at the bottom, the answer is at the top.
const showIt = (el: HTMLElement | null) => el?.scrollIntoView?.({ block: "center" });
