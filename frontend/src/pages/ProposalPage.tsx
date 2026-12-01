import { useEffect, useRef, useState } from "react";
import { Link, useParams } from "react-router-dom";
import type { DecisionResult, Proposal, ProposalEdit } from "../api/types";
import { ProposalBadge } from "../components/Badges";
import { DocumentText, hasMore } from "../components/DocumentText";
import { Icon } from "../components/Icon";
import { Dialog } from "../components/Overlay";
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
  const [rejecting, setRejecting] = useState(false);
  const [editing, setEditing] = useState<number | null>(null);
  const [changed, setChanged] = useState<string[]>([]);
  const pending = p.status === "pending";
  const isChange = p.result === "rule_change";
  const editable = pending && !p.checks.some((c) => c.name === "up_to_date" && !c.ok);
  const single = p.changes.length === 1;

  // A closed form gives the keyboard back to its button.
  const lastEdited = useRef<number | null>(null);
  useEffect(() => {
    if (editing === null && lastEdited.current !== null) {
      document.querySelector<HTMLElement>(`[data-edit="${lastEdited.current}"]`)?.focus();
    }
    lastEdited.current = editing;
  }, [editing]);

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

  const save = (changes: ProposalEdit) => run(() => api.editProposal(p.id, changes), (next) => {
    onChange(next);
    setEditing(null);
  });

  return (
    <>
      <header className="review-head">
        <h1>{p.payer.name}, {p.document.title}</h1>
        {!(pending && isChange) && <ProposalBadge status={p.status} result={p.result} />}
      </header>

      {p.decision && <DecisionBanner proposal={p} changed={changed} />}

      {p.changes.map((c, i) => (
        <ChangeBlock key={[...c.adds, ...c.ends].join()} change={c} index={i} proposal={p} busy={busy} editing={editing === i}
          onEdit={editable && !single && editing === null ? () => setEditing(i) : undefined}
          onCancel={() => setEditing(null)} onSave={save} />
      ))}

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

      {error && <ErrorState error={error} onRetry={() => { setError(null); onReload(); }} />}
      {pending && (
        <div className="review-actions">
          {isChange && (
            <button className="btn btn-primary" disabled={busy || editing !== null || !p.can_approve}
              onClick={() => run(() => api.decide(p.id, { action: "approve", revision: p.revision }), decided)}>
              Approve
            </button>
          )}
          {editable && single && <button className="btn" data-edit={0} disabled={busy || editing !== null} onClick={() => setEditing(0)}>Edit</button>}
          <button className="btn" disabled={busy} onClick={() => setRejecting(true)}>{isChange ? "Reject" : "Close"}</button>
        </div>
      )}

      {rejecting && (
        <RejectDialog close={!isChange} onCancel={() => setRejecting(false)}
          onReject={(reason) => { setRejecting(false); run(() => api.decide(p.id, { action: "reject", reason }), decided); }} />
      )}
    </>
  );
}

// Only the paragraphs with a source sentence, and the rest on request.
function Bulletin({ proposal: p }: { proposal: Proposal }) {
  const [whole, setWhole] = useState(false);
  const quotes = [...p.adds, ...p.ends].map((r) => r.quote).concat(p.unsupported_quotes);
  return (
    <section className="review-section">
      <h2>What the bulletin says</h2>
      <DocumentText text={p.document.text} quotes={quotes} onlyMarked={!whole} />
      {hasMore(p.document.text, quotes) && (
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

function DecisionBanner({ proposal: p, changed }: { proposal: Proposal; changed: string[] }) {
  const { at, reason, edited, rule_set_version } = p.decision!;
  const what = p.status === "approved" ? `Approved. Rule set v${rule_set_version}` : p.result === "rule_change" ? "Rejected" : "Closed";
  return (
    <div className="banner" role="status">
      <Icon name="check" />
      <span className="grow">
        {what}{edited && p.status === "approved" && ", edited by a person"} · {fmtDate(at.slice(0, 10))}
        {reason && <> · {reason}</>}
        {changed.length > 0 && <> · {plural(changed.length, "claim")} changed</>}
      </span>
    </div>
  );
}

function RejectDialog({ close, onCancel, onReject }: { close: boolean; onCancel: () => void; onReject: (reason: string) => void }) {
  const [reason, setReason] = useState("");
  return (
    <Dialog title={close ? "Close proposal?" : "Reject proposal?"} onClose={onCancel}>
      <label className="field">
        <span>Reason</span>
        <textarea className="input" style={{ minHeight: 96 }} value={reason} maxLength={500} onChange={(e) => setReason(e.target.value)} data-autofocus />
      </label>
      <div className="dialog-actions">
        <button className="btn" onClick={onCancel}>Cancel</button>
        <button className="btn btn-primary" disabled={!reason.trim()} onClick={() => onReject(reason.trim())}>{close ? "Close" : "Reject"}</button>
      </div>
    </Dialog>
  );
}
