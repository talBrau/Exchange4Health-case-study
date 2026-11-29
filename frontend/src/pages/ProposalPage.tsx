import { useState } from "react";
import { Link, useParams } from "react-router-dom";
import type { DecisionResult, Proposal, Rule } from "../api/types";
import { AiBadge, ProposalBadge } from "../components/Badges";
import { DocumentText } from "../components/DocumentText";
import { Icon } from "../components/Icon";
import { Dialog } from "../components/Overlay";
import { Empty, ErrorState, Loaded } from "../components/States";
import { useApi } from "../lib/api";
import { plural } from "../lib/format";
import { useLoad } from "../lib/useLoad";
import { effective } from "./PayersPage";

// [passed, failed] labels.
const CHECK_LABELS: Record<string, [string, string]> = {
  schema_valid: ["Settings valid", "Settings not valid"],
  quote_found: ["Quote found", "Quote not found"],
};

export function ProposalPage() {
  const { id = "" } = useParams();
  const { api } = useApi();
  const proposal = useLoad(() => api.getProposal(id), id);
  return (
    <div className="page">
      <Link className="back" to="/payers"><Icon name="left" small /> Payers</Link>
      <Loaded state={proposal}>{(p) => <Review proposal={p} onChange={proposal.setData} />}</Loaded>
    </div>
  );
}

function Review({ proposal: p, onChange }: { proposal: Proposal; onChange: (p: Proposal) => void }) {
  const { api, refresh } = useApi();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<Error | null>(null);
  const [rejecting, setRejecting] = useState(false);
  const [decided, setDecided] = useState<DecisionResult | null>(null);
  const pending = p.status === "pending";

  async function run(action: () => Promise<Proposal | DecisionResult>) {
    setBusy(true);
    setError(null);
    try {
      const result = await action();
      if ("proposal" in result) {
        setDecided(result);
        onChange(result.proposal);
        refresh();
      } else {
        onChange(result);
      }
    } catch (e) {
      setError(e as Error);
    } finally {
      setBusy(false);
    }
  }

  const quotes = p.adds.flatMap((r) => (r.source.kind === "document" ? [r.source.quote] : []));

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
            <button className="btn" disabled={busy} onClick={() => setRejecting(true)}>Reject</button>
            <button className="btn btn-primary" disabled={busy || !p.can_approve} onClick={() => run(() => api.decide(p.id, { action: "approve" }))}>
              Approve
            </button>
          </div>
        )}
      </div>

      {error && <ErrorState error={error} />}
      {decided && <DecisionBanner result={decided} />}

      <div className="split" style={{ marginBottom: 40 }}>
        <DocumentText text={p.document.text} quotes={quotes} />
        <div className="aside">
          {p.result === "new_type_needed" && (
            <div className="card" style={{ display: "flex", flexDirection: "column", gap: 6 }}>
              <strong style={{ fontWeight: 500, color: "var(--ink)" }}>Needs a new rule type</strong>
              {p.message && <span>{p.message}</span>}
              <span className="muted">Goes to a developer</span>
            </div>
          )}
          {p.ends.length > 0 && <h2 className="section-label" style={{ margin: 0 }}>Ends</h2>}
          {p.ends.map((r) => <RuleCard key={r.id} rule={r} />)}
          {p.adds.length > 0 && (
            <div className="row-actions" style={{ marginTop: 8 }}>
              <h2 className="section-label" style={{ margin: 0 }}>Adds</h2>
              {p.adds.some((r) => r.proposed_by_ai) && <AiBadge />}
            </div>
          )}
          {p.adds.map((r) => (
            <RuleCard key={r.id} rule={r} isNew editable={pending && !busy}
              onSave={(settings, from) => run(() => api.editProposal(p.id, [{ id: r.id, settings, effective_from: from }]))} />
          ))}
          {p.checks.length > 0 && (
            <>
              <h2 className="section-label" style={{ margin: "8px 0 0" }}>Checks</h2>
              <ul className="checks" style={{ margin: 0, padding: 0, listStyle: "none" }}>
                {p.checks.map((c) => (
                  <li key={c.name} className={c.ok ? "check ok" : "check fail"}>
                    <Icon name={c.ok ? "check" : "x"} />
                    <span className="text">
                      {CHECK_LABELS[c.name]?.[c.ok ? 0 : 1] ?? `${c.name}: ${c.ok ? "ok" : "failed"}`}
                      {c.message && <span className="muted" style={{ display: "block" }}>{c.message}</span>}
                    </span>
                  </li>
                ))}
              </ul>
            </>
          )}
        </div>
      </div>

      {p.result === "rule_change" && (
        <section>
          <h2 className="section-label">Open claims that change</h2>
          {p.affected.length === 0 ? (
            <div className="table-wrap"><Empty>None</Empty></div>
          ) : (
            <div className="table-wrap">
              <table className="table">
                <thead><tr><th scope="col">Claim</th><th scope="col">Before</th><th scope="col">After</th></tr></thead>
                <tbody>
                  {p.affected.map((a) => (
                    <tr key={a.claim_id}>
                      <td><Link className="num" to={`/claims?claim=${a.claim_id}`}>{a.claim_id}</Link></td>
                      <td><Codes codes={a.before} /></td>
                      <td><Codes codes={a.after} /></td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
      )}

      {rejecting && (
        <RejectDialog busy={busy} onCancel={() => setRejecting(false)}
          onReject={(reason) => { setRejecting(false); run(() => api.decide(p.id, { action: "reject", reason })); }} />
      )}
    </>
  );
}

const Codes = ({ codes }: { codes: string[] }) =>
  codes.length ? <span className="row-actions">{codes.map((c) => <span key={c} className="code">{c}</span>)}</span>
    : <span className="row-actions"><Icon name="check" small /> None</span>;

function DecisionBanner({ result }: { result: DecisionResult }) {
  const approved = result.proposal.status === "approved";
  return (
    <div className="banner" role="status" style={{ marginBottom: 24 }}>
      <Icon name="check" />
      <span className="grow">
        {approved ? `Approved. Rule set v${result.rule_set_version}.` : "Rejected."}
        {result.changed_claims.length > 0 && <> {plural(result.changed_claims.length, "claim")} changed: </>}
        {result.changed_claims.map((id, i) => (
          <span key={id}>{i > 0 && ", "}<Link className="num" to={`/claims?claim=${id}`}>{id}</Link></span>
        ))}
      </span>
    </div>
  );
}

function RuleCard({ rule: r, isNew, editable, onSave }: {
  rule: Rule;
  isNew?: boolean;
  editable?: boolean;
  onSave?: (settings: Rule["settings"], effectiveFrom: string | null) => void;
}) {
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState<Record<string, string>>({});
  const [from, setFrom] = useState("");

  function startEdit() {
    setDraft(Object.fromEntries(Object.entries(r.settings).map(([k, v]) => [k, String(v)])));
    setFrom(r.effective_from ?? "");
    setEditing(true);
  }

  function save() {
    // Keep numbers as numbers.
    const settings = Object.fromEntries(Object.entries(draft).map(([k, v]) => [k, typeof r.settings[k] === "number" ? Number(v) : v]));
    onSave?.(settings, from || null);
    setEditing(false);
  }

  return (
    <div className={isNew ? "rule-card new" : "rule-card"}>
      <div className="rule-card-head">
        <span className="code">{r.denial_code}</span>
        <span className="title">{r.text}</span>
      </div>
      {editing ? (
        <div className="edit-grid">
          {Object.keys(draft).map((k) => (
            <label key={k} className="field">
              <span>{k}</span>
              <input className="input" value={draft[k]} onChange={(e) => setDraft({ ...draft, [k]: e.target.value })} />
            </label>
          ))}
          <label className="field">
            <span>effective from</span>
            <input className="input" value={from} placeholder="YYYY-MM-DD" onChange={(e) => setFrom(e.target.value)} />
          </label>
        </div>
      ) : (
        <dl className="settings">
          {Object.entries(r.settings).map(([k, v]) => (
            <div key={k} style={{ display: "contents" }}><dt>{k}</dt><dd>{String(v)}</dd></div>
          ))}
          <dt>effective</dt>
          <dd>{effective(r)}</dd>
        </dl>
      )}
      {editable && (
        <div className="row-actions">
          {editing ? (
            <>
              <button className="btn" onClick={save}>Save and check</button>
              <button className="btn btn-plain" onClick={() => setEditing(false)}>Cancel</button>
            </>
          ) : (
            <button className="btn" onClick={startEdit}>Edit</button>
          )}
        </div>
      )}
    </div>
  );
}

function RejectDialog({ busy, onCancel, onReject }: { busy: boolean; onCancel: () => void; onReject: (reason: string) => void }) {
  const [reason, setReason] = useState("");
  return (
    <Dialog title="Reject proposal?" onClose={onCancel}>
      <label className="field">
        <span>Reason</span>
        <textarea className="input" style={{ minHeight: 96 }} value={reason} onChange={(e) => setReason(e.target.value)} data-autofocus />
      </label>
      <div className="dialog-actions">
        <button className="btn" onClick={onCancel}>Cancel</button>
        <button className="btn btn-primary" disabled={busy || !reason.trim()} onClick={() => onReject(reason.trim())}>Reject</button>
      </div>
    </Dialog>
  );
}
