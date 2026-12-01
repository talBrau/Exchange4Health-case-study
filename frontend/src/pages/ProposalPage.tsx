import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import type { DecisionResult, Proposal, ProposalEdit, ProposedEnd, ProposedRule } from "../api/types";
import { AiBadge, ProposalBadge } from "../components/Badges";
import { DocumentText } from "../components/DocumentText";
import { Icon } from "../components/Icon";
import { Dialog } from "../components/Overlay";
import { Empty, ErrorState, Loaded } from "../components/States";
import { useApi } from "../lib/api";
import { fmtDate, plural } from "../lib/format";
import { useLoad } from "../lib/useLoad";
import { EditForm, Edits, Notes, Quote } from "./ProposalParts";
import { effective } from "./PayersPage";

// [passed, failed] labels.
const CHECK_LABELS: Record<string, [string, string]> = {
  up_to_date: ["Rules unchanged since the AI read it", "Outdated"],
  schema_valid: ["Settings valid", "Settings not valid"],
  quote_found: ["Quotes found", "Quote not found"],
  no_conflict: ["No conflicting rules", "Conflicting rules"],
  no_gap: ["No days without a rule", "Days without a rule"],
  priority_known: ["Denial codes known", "New denial code"],
};

export function ProposalPage() {
  const { id = "" } = useParams();
  const { api, version } = useApi();
  const proposal = useLoad(() => api.getProposal(id), id + version);
  return (
    <div className="page">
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
  const [editing, setEditing] = useState<string | null>(null);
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

  const save = (changes: ProposalEdit) => run(() => api.editProposal(p.id, changes), (next) => {
    onChange(next);
    setEditing(null);
  });

  const card = (id: string) => ({
    editable: pending && !busy && (editing === null || editing === id),
    editing: editing === id,
    onEdit: (on: boolean) => setEditing(on ? id : null),
    onSave: save,
  });

  const quotes = [...p.adds, ...p.ends].map((r) => r.quote).concat(p.unsupported_quotes);

  return (
    <>
      <div className="page-head">
        <div style={{ display: "flex", flexDirection: "column", gap: 4, minWidth: 0 }}>
          <div className="row-actions" style={{ gap: 12 }}>
            <h1 className="page-title">{p.document.title}</h1>
            <ProposalBadge status={p.status} result={p.result} />
          </div>
          <span className="muted">{p.payer.name} · {p.summary}</span>
        </div>
        {pending && (
          <div className="row-actions">
            <button className="btn" disabled={busy} onClick={() => setRejecting(true)}>{isChange ? "Reject" : "Close"}</button>
            {isChange && (
              <button className="btn btn-primary" disabled={busy || editing !== null || !p.can_approve}
                onClick={() => run(() => api.decide(p.id, { action: "approve", revision: p.revision }), decided)}>
                Approve
              </button>
            )}
          </div>
        )}
      </div>

      {error && <ErrorState error={error} onRetry={() => { setError(null); onReload(); }} />}
      {p.decision && <DecisionBanner proposal={p} changed={changed} />}

      <div className="split" style={{ marginBottom: 40 }}>
        <DocumentText text={p.document.text} quotes={quotes} />
        <div className="aside">
          {p.message && (
            <div className="card warn" style={{ display: "flex", flexDirection: "column", gap: 6 }}>
              <strong>{isChange ? "Not covered by these rules" : "Needs a new rule type"}</strong>
              <span style={{ whiteSpace: "pre-line" }}>{p.message}</span>
              <span className="muted">Goes to a developer</span>
            </div>
          )}
          {p.ends.length > 0 && <h2 className="section-label" style={{ margin: 0 }}>Ends</h2>}
          {p.ends.map((r) => <EndCard key={r.id} rule={r} {...card(r.id)} />)}
          {p.adds.length > 0 && (
            <div className="row-actions" style={{ marginTop: 8 }}>
              <h2 className="section-label" style={{ margin: 0 }}>Adds</h2>
              <AiBadge />
            </div>
          )}
          {p.adds.map((r) => <AddCard key={r.id} rule={r} {...card(r.id)} />)}
          <h2 className="section-label" style={{ margin: "8px 0 0" }}>Checks</h2>
          <ul className="checks" style={{ margin: 0, padding: 0, listStyle: "none" }}>
            {p.checks.map((c) => (
              <li key={c.name} className={!c.ok ? "check fail" : c.message ? "check note" : "check ok"}>
                <Icon name={!c.ok ? "x" : c.message ? "alert" : "check"} />
                <span className="text">
                  {CHECK_LABELS[c.name]?.[c.ok && !c.message ? 0 : 1] ?? c.name}
                  {c.message && <span style={{ display: "block", whiteSpace: "pre-line" }}>{c.message}</span>}
                </span>
              </li>
            ))}
          </ul>
        </div>
      </div>

      {isChange && <Affected proposal={p} />}

      {rejecting && (
        <RejectDialog close={!isChange} onCancel={() => setRejecting(false)}
          onReject={(reason) => { setRejecting(false); run(() => api.decide(p.id, { action: "reject", reason }), decided); }} />
      )}
    </>
  );
}

function Affected({ proposal: p }: { proposal: Proposal }) {
  return (
    <section>
      <h2 className="section-label">Open claims that change {p.affected && <span className="count">{p.affected.length}</span>}</h2>
      <div className="table-wrap">
        {!p.affected?.length ? <Empty>{p.affected ? "None" : "Not known until the failed checks are solved"}</Empty> : (
          <table className="table">
            <thead><tr><th scope="col">Claim</th><th scope="col">Before</th><th scope="col">After</th></tr></thead>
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
        )}
      </div>
    </section>
  );
}

const Outcome = ({ codes, fixes }: { codes: string[]; fixes: string[] }) => (
  <span className="row-actions">
    {codes.length ? codes.map((c) => <span key={c} className="code">{c}</span>) : <><Icon name="check" small /> None</>}
    {fixes.length > 0 && <span className="muted">Fix: {fixes.join(", ")}</span>}
  </span>
);

function DecisionBanner({ proposal: p, changed }: { proposal: Proposal; changed: string[] }) {
  const { at, reason, edited, rule_set_version } = p.decision!;
  const what = p.status === "approved" ? `Approved. Rule set v${rule_set_version}` : p.result === "rule_change" ? "Rejected" : "Closed";
  return (
    <div className="banner" role="status" style={{ marginBottom: 24 }}>
      <Icon name="check" />
      <span className="grow">
        {what}{edited && p.status === "approved" && ", edited by a person"} · {fmtDate(at.slice(0, 10))}
        {reason && <> · {reason}</>}
        {changed.length > 0 && <> · {plural(changed.length, "claim")} changed</>}
      </span>
    </div>
  );
}

interface CardProps {
  editable: boolean;
  editing: boolean;
  onEdit: (on: boolean) => void;
  onSave: (changes: ProposalEdit) => void;
}

function EndCard({ rule: r, editable, editing, onEdit, onSave }: { rule: ProposedEnd } & CardProps) {
  return (
    <div className="rule-card">
      <div className="rule-card-head">
        {r.denial_code && <span className="code">{r.denial_code}</span>}
        <span className="title">{r.text}</span>
      </div>
      <dl className="settings">
        <dt>last day</dt>
        <dd><del>{r.current_effective_to ? fmtDate(r.current_effective_to) : "none"}</del> → <strong>{fmtDate(r.effective_to)}</strong></dd>
      </dl>
      <Quote text={r.quote} />
      <Notes notes={r.notes} />
      <Edits edits={r.edits} />
      {editing ? (
        <EditForm schema={{}} settings={{}} dates={{ effective_to: r.effective_to }} required busy={!editable}
          onCancel={() => onEdit(false)} onSave={(_, dates) => onSave({ ends: [{ id: r.id, effective_to: dates.effective_to! }] })} />
      ) : editable && <button className="btn" onClick={() => onEdit(true)}>Edit</button>}
    </div>
  );
}

function AddCard({ rule: r, editable, editing, onEdit, onSave }: { rule: ProposedRule } & CardProps) {
  return (
    <div className="rule-card new">
      <div className="rule-card-head">
        <span className="code">{r.denial_code}</span>
        <span className="title">{r.text}</span>
      </div>
      <dl className="settings">
        {Object.entries(r.settings).map(([k, v]) => (
          <div key={k} style={{ display: "contents" }}><dt>{k}</dt><dd><strong>{typeof v === "string" ? v : JSON.stringify(v)}</strong></dd></div>
        ))}
        <dt>effective</dt>
        <dd><strong>{effective(r)}</strong></dd>
      </dl>
      <Quote text={r.quote} />
      <Notes notes={r.notes} />
      <Edits edits={r.edits} />
      {editing ? (
        <EditForm schema={r.settings_schema} settings={r.settings} busy={!editable}
          dates={{ effective_from: r.effective_from, effective_to: r.effective_to }} onCancel={() => onEdit(false)}
          onSave={(settings, d) => onSave({ adds: [{ id: r.id, settings, effective_from: d.effective_from ?? null, effective_to: d.effective_to ?? null }] })} />
      ) : editable && <button className="btn" onClick={() => onEdit(true)}>Edit</button>}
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
