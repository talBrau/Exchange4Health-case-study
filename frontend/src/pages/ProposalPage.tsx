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
import { tally } from "../lib/tally";
import { Checks, Policy } from "./ProposalParts";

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
  const [showClaims, setShowClaims] = useState(false);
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
        <div>
          <span className="muted">{p.payer.name}</span>
          <h1>{p.document.title}</h1>
        </div>
        {pending ? (
          <div className="review-actions">
            <button className="btn" disabled={busy} onClick={() => run(() => api.decide(p.id, { action: "reject" }), decided)}>
              {isChange ? "Deny" : "Close"}
            </button>
            {isChange && (
              <button className="btn btn-primary" disabled={busy || !p.can_approve}
                onClick={() => run(() => api.decide(p.id, { action: "approve" }), decided)}>
                Approve
              </button>
            )}
          </div>
        ) : (
          <div className="row-actions">
            {p.status === "approved" && p.decision && (
              <span className="muted" role="status">
                v{p.decision.rule_set_version} · {fmtDate(p.decision.at.slice(0, 10))}
                {changed.length > 0 && <> · {plural(changed.length, "claim")} changed</>}
              </span>
            )}
            <ProposalBadge status={p.status} result={p.result} />
          </div>
        )}
      </header>

      {error && <ErrorState error={error} onRetry={() => { setError(null); onReload(); }} />}
      {p.decision && p.status !== "approved" && <DecisionBanner proposal={p} changed={changed} />}
      {isChange && <Checks checks={p.checks} />}

      {isChange && <Policy proposal={p} />}
      {p.result === "no_change" && (
        <section className="panel">
          <h2 className="panel-title">{!p.existing.length ? "Result" : p.existing.length === 1 ? "This rule already exists" : "These rules already exist"}</h2>
          {p.existing.length ? p.existing.map((text) => <p key={text} className="policy-text">{text}</p>) : <p className="policy-text">No rule change found in this bulletin.</p>}
        </section>
      )}
      {p.message && (
        <section className="panel warn">
          <h2 className="panel-title">{isChange ? "Not covered by these rules" : "Needs a new rule type"}</h2>
          <p style={{ whiteSpace: "pre-line" }}>{p.message}</p>
          <p className="muted">Goes to a developer</p>
        </section>
      )}

      <div className={isChange ? "review-grid" : undefined}>
        <Bulletin proposal={p} />
        {isChange && <Impact proposal={p} open={showClaims} onOpen={setShowClaims} />}
      </div>
      {showClaims && <AffectedClaims proposal={p} />}
    </>
  );
}

// Only the paragraphs with a source sentence, and the rest on request.
function Bulletin({ proposal: p }: { proposal: Proposal }) {
  const [whole, setWhole] = useState(false);
  return (
    <section className="panel">
      <h2 className="panel-title">What the bulletin says</h2>
      <DocumentText text={p.document.text} quotes={p.quotes} onlyMarked={!whole} />
      {hasMore(p.document.text, p.quotes) && (
        <button className="link-btn" aria-expanded={whole} onClick={() => setWhole(!whole)}>{whole ? "Show less" : "Show the whole bulletin"}</button>
      )}
    </section>
  );
}

function Impact({ proposal: p, open, onOpen }: { proposal: Proposal; open: boolean; onOpen: (open: boolean) => void }) {
  return (
    <section className="panel">
      <h2 className="panel-title">Open claims affected</h2>
      {!p.affected ? <p className="muted">Not known while it cannot be approved</p> : (
        <>
          <p className="impact-total num">{p.affected.length}</p>
          <ul className="impact">
            {tally(p.affected).map(({ n, label, tone }) => (
              <li key={label}><span className={`impact-n num ${tone}`}>{n}</span> {label}</li>
            ))}
          </ul>
        </>
      )}
      {!!p.affected?.length && (
        <button className="link-btn" aria-expanded={open} onClick={() => onOpen(!open)}>{open ? "Hide the claims" : "See the claims"}</button>
      )}
    </section>
  );
}

function AffectedClaims({ proposal: p }: { proposal: Proposal }) {
  return (
    <div className="table-wrap">
      <table className="table">
        <thead><tr><th scope="col">Claim</th><th scope="col">Now</th><th scope="col">With this rule</th></tr></thead>
        <tbody>
          {p.affected?.map((a) => (
            <tr key={a.claim_id}>
              <td><Link className="num" to={`/claims?claim=${a.claim_id}`}>{a.claim_id}</Link></td>
              <td><Outcome codes={a.before} fixes={a.fix_before} /></td>
              <td><Outcome codes={a.after} fixes={a.fix_after} /></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

const Outcome = ({ codes, fixes }: { codes: string[]; fixes: string[] }) => (
  <span className="row-actions">
    {codes.length ? codes.map((c) => <span key={c} className="code">{c}</span>) : <><Icon name="check" small /> Ready</>}
    {fixes.length > 0 && <span className="muted">Fix: {fixes.join(", ")}</span>}
  </span>
);

function DecisionBanner({ proposal: p, changed }: { proposal: Proposal; changed: string[] }) {
  const { at } = p.decision!;
  const what = p.result === "rule_change" ? "Denied. Nothing changed" : "Closed";
  return (
    <div className="banner" role="status">
      <Icon name="check" />
      <span className="grow">
        {what} · {fmtDate(at.slice(0, 10))}
        {changed.length > 0 && <> · {plural(changed.length, "claim")} changed</>}
      </span>
    </div>
  );
}
