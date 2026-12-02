import { useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { AssistantButton } from "../assistant/Assistant";
import type { ClaimChange, ClaimDetail, ClaimEdit, Edit, Finding, Suggestion, SuggestionAction } from "../api/types";
import { ClaimBadge, ResolvedBadge, VisitBadge } from "../components/Badges";
import { Icon } from "../components/Icon";
import { Dialog, Drawer } from "../components/Overlay";
import { ErrorState, Loading } from "../components/States";
import { useApi } from "../lib/api";
import { FIELD_LABELS, SERVICES, fmtDate, fmtMoney, fmtTime, minutesBetween, plural } from "../lib/format";
import { useLoad } from "../lib/useLoad";

interface Props {
  id: string;
  onOpen: (id: string) => void;
  onClose: () => void;
  // Demo: before Validate, an open claim shows only the claim and its records.
  hideResults?: boolean;
}

export function ClaimDrawer({ id, onOpen, onClose, hideResults = false }: Props) {
  const { api, refresh } = useApi();
  const claim = useLoad(() => api.getClaim(id), id);
  const [alsoChanged, setAlsoChanged] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<Error | null>(null);
  const [confirming, setConfirming] = useState(false);
  const [editing, setEditing] = useState(false);

  function startOrStopEditing(on: boolean) {
    setActionError(null);
    setEditing(on);
  }

  async function run<T>(action: () => Promise<T>): Promise<T | undefined> {
    setBusy(true);
    setActionError(null);
    try {
      return await action();
    } catch (e) {
      setActionError(e as Error);
    } finally {
      setBusy(false);
    }
  }

  // True when it worked, so the edit form knows it may close.
  async function change(action: () => Promise<ClaimChange>): Promise<boolean> {
    const result = await run(action);
    if (!result) return false;
    claim.setData(result.claim);
    setAlsoChanged(result.also_changed);
    refresh();
    return true;
  }

  const act = (s: Suggestion, action: SuggestionAction) => change(() => api.actOnSuggestion(id, s.id, action));
  const edit = (changes: ClaimEdit) => change(() => api.editClaim(id, changes));

  async function submit(withFindings: boolean) {
    setConfirming(false);
    const result = await run(() => api.submitClaim(id, withFindings));
    if (result) {
      claim.setData(result);
      refresh();
    } else {
      // e.g. 409 has_findings: the claim changed since it was loaded. Show it as it is now.
      claim.reload();
    }
  }

  const c = claim.data?.id === id ? claim.data : undefined;
  // Before Predict (demo) the results stay hidden until the biller predicts this claim.
  const [checked, setChecked] = useState(false);
  const hide = hideResults && c?.state === "open" && !checked;

  return (
    <Drawer label={`Claim ${id}`} onClose={onClose}>
      <header className="drawer-head">
        <div style={{ flex: 1, minWidth: 0 }}>
          <div className="drawer-title">
            <h2 className="num">{id}</h2>
            {c && !hide && <ClaimBadge claim={c} />}
          </div>
          {c && (
            <p className="meta">
              {[c.payer.name, `${c.service} ${SERVICES[c.service] ?? ""}`.trim(), fmtDate(c.service_date), plural(c.units, "unit"), fmtMoney(c.amount)]
                .map((part, i) => <span key={i}>{i > 0 && <span aria-hidden="true">·&nbsp;</span>}{part}</span>)}
            </p>
          )}
        </div>
        <AssistantButton />
        <button className="icon-btn" aria-label="Close claim" onClick={onClose}><Icon name="close" /></button>
      </header>

      <div className="drawer-body">
        {claim.error ? (
          <ErrorState error={claim.error} onRetry={claim.reload} />
        ) : !c ? (
          <Loading />
        ) : (
          <>
            {alsoChanged.length > 0 && (
              <div className="banner banner-info" role="status">
                <Icon name="alert" />
                <span className="grow">
                  Also changed:{" "}
                  {alsoChanged.map((other, i) => (
                    <span key={other}>{i > 0 && ", "}<button className="link-btn num" onClick={() => { setAlsoChanged([]); onOpen(other); }}>{other}</button></span>
                  ))}
                </span>
                <button className="icon-btn" aria-label="Dismiss" onClick={() => setAlsoChanged([])}><Icon name="close" /></button>
              </div>
            )}
            {c.outcome && <OutcomeBlock claim={c} />}
            {!hide && <Suggestions claim={c} busy={busy} onAct={act} />}
            {!hide && <Findings claim={c} />}
            <ClaimFacts claim={c} busy={busy} editing={editing} setEditing={startOrStopEditing} onEdit={edit} readOnly={hide} />
            <Visits claim={c} />
            <AuthorizationBlock claim={c} />
          </>
        )}
      </div>

      {actionError && <div className="drawer-error"><ErrorState error={actionError} /></div>}

      {c && c.state === "open" && !hide && (
        <footer className="drawer-foot">
          <span className="muted">{unresolved(c).length ? `${plural(unresolved(c).length, "open finding")} · Predicted ${c.predicted_code}` : "No open findings"}</span>
          <button
            className={c.suggestions.some((s) => s.state === "pending") ? "btn" : "btn btn-primary"}
            disabled={busy || editing}
            onClick={() => { setActionError(null); setConfirming(true); }}
          >
            <Icon name="send" /> Submit to {c.payer.name}
          </button>
        </footer>
      )}
      {c && c.state === "open" && hide && (
        <footer className="drawer-foot">
          <span className="muted">Not checked yet</span>
          <span className="row-actions">
            <button className="btn btn-primary" onClick={() => setChecked(true)}>Predict</button>
            <button className="btn" disabled={busy || editing} onClick={() => { setActionError(null); setConfirming(true); }}>
              <Icon name="send" /> Submit to {c.payer.name}
            </button>
          </span>
        </footer>
      )}
      {c && c.state === "submitted" && (
        <footer className="drawer-foot">
          <span className="row-actions"><Icon name="check" /> Submitted {fmtDate(c.submitted_date)}</span>
        </footer>
      )}

      {confirming && c && <SubmitDialog claim={c} busy={busy} onCancel={() => setConfirming(false)} onConfirm={submit} />}
    </Drawer>
  );
}

const unresolved = (c: ClaimDetail) => c.findings.filter((f) => !f.resolved);

function SubmitDialog({ claim, busy, onCancel, onConfirm }: {
  claim: ClaimDetail;
  busy: boolean;
  onCancel: () => void;
  onConfirm: (withFindings: boolean) => void;
}) {
  const open = unresolved(claim);
  if (open.length === 0) {
    return (
      <Dialog title={`Submit ${claim.id} to ${claim.payer.name}?`} onClose={onCancel}>
        <p className="muted">This cannot be undone.</p>
        <div className="dialog-actions">
          <button className="btn" onClick={onCancel}>Cancel</button>
          <button className="btn btn-primary" disabled={busy} onClick={() => onConfirm(false)}>Submit</button>
        </div>
      </Dialog>
    );
  }
  return (
    <Dialog title={`Submit with ${plural(open.length, "open finding")}?`} onClose={onCancel}>
      <ul className="checks" style={{ margin: 0, paddingLeft: 0, listStyle: "none" }}>
        {open.map((f) => (
          <li key={f.id} className="row-actions"><span className="code">{f.code}</span><span style={{ color: "var(--ink)" }}>{f.title}</span></li>
        ))}
      </ul>
      <p className="muted">The payer will likely deny it. This cannot be undone.</p>
      <div className="dialog-actions">
        <button className="btn" onClick={onCancel}>Cancel</button>
        <button className="btn btn-primary" disabled={busy} onClick={() => onConfirm(true)}>Submit anyway</button>
      </div>
    </Dialog>
  );
}

function Suggestions({ claim, busy, onAct }: { claim: ClaimDetail; busy: boolean; onAct: (s: Suggestion, a: SuggestionAction) => unknown }) {
  if (claim.suggestions.length === 0) return null;
  const editable = claim.state === "open";
  const firstPending = claim.suggestions.find((s) => s.state === "pending");
  const codesOf = (s: Suggestion) => claim.findings.filter((f) => s.resolves.includes(f.id)).map((f) => f.code).join(", ");

  return (
    <section aria-label="Suggested fixes" style={{ display: "flex", flexDirection: "column", gap: 8 }}>
      {claim.suggestions.map((s) => {
        const change = (
          <span className="fix-change">
            {FIELD_LABELS[s.field]} <del>{s.current ?? "none"}</del> → <strong style={{ fontWeight: 500 }}>{s.proposed}</strong>
          </span>
        );
        if (s.state === "pending") {
          return (
            <div key={s.id} className="card card-info fix">
              <div className="fix-text">
                <span className="section-label" style={{ margin: 0, color: "var(--info)" }}>Suggested fix</span>
                {change}
                <span>{s.reason}</span>
                <span className="muted">Clears {codesOf(s)}</span>
              </div>
              {editable && (
                <div className="row-actions">
                  <button className={s === firstPending ? "btn btn-primary" : "btn"} disabled={busy} onClick={() => onAct(s, "accept")}>Accept</button>
                  <button className="btn" disabled={busy} onClick={() => onAct(s, "dismiss")}>Dismiss</button>
                </div>
              )}
            </div>
          );
        }
        return (
          <div key={s.id} className="fix-done">
            <Icon name={s.state === "accepted" ? "check" : "close"} />
            <span style={{ flex: 1 }}>{change} <span className="muted">· {s.state === "accepted" ? "Accepted" : "Dismissed"}</span></span>
            {editable && <button className="btn btn-plain" disabled={busy} onClick={() => onAct(s, "undo")}>Undo</button>}
          </div>
        );
      })}
    </section>
  );
}

function Findings({ claim }: { claim: ClaimDetail }) {
  const sorted = [...claim.findings].sort((a, b) => Number(a.resolved) - Number(b.resolved));
  const [openId, setOpenId] = useState<string | null>(sorted.find((f) => !f.resolved)?.id ?? null);

  if (claim.findings.length === 0) {
    if (claim.outcome) return null;
    return (
      <div className="banner" role="status">
        <Icon name="check" /> <span className="grow">No findings</span>
      </div>
    );
  }
  return (
    <section>
      <h3 className="section-label">Findings</h3>
      <div className="acc">
        {sorted.map((f) => (
          <FindingItem key={f.id} finding={f} open={openId === f.id} onToggle={() => setOpenId(openId === f.id ? null : f.id)} />
        ))}
      </div>
    </section>
  );
}

function FindingItem({ finding: f, open, onToggle }: { finding: Finding; open: boolean; onToggle: () => void }) {
  const bodyId = `${f.id}-body`;
  return (
    <div className={f.resolved ? "acc-item resolved" : "acc-item"}>
      <button className="acc-head" aria-expanded={open} aria-controls={bodyId} onClick={onToggle}>
        <span className="code">{f.code}</span>
        <span className="title">{f.title}</span>
        {f.resolved && <ResolvedBadge />}
        <Icon name={open ? "down" : "right"} />
      </button>
      {open && (
        <div className="acc-body" id={bodyId}>
          <dl className="evidence">
            <dt>Why</dt>
            <dd>{f.message}</dd>
            <dt>Claim</dt>
            <dd>{f.evidence.claim}</dd>
            <dt>{f.evidence.record_label}</dt>
            <dd>{f.evidence.record}</dd>
            <dt>Next step</dt>
            <dd>{f.next_step}</dd>
            <dt>Source</dt>
            <dd>
              {f.source.kind === "document" ? (
                <>
                  <span className="quote">“{f.source.quote.replaceAll("**", "")}”</span>
                  <br />
                  <Link to={`/documents/${f.source.document_id}?rule=${f.rule_id}`}>{f.source.label}</Link>
                </>
              ) : (
                <>
                  {f.source.remark && <>e.g. <span className="quote">“{f.source.remark}”</span><br /></>}
                  {f.source.label} · {plural(f.source.claim_count, "claim")}
                </>
              )}
            </dd>
          </dl>
        </div>
      )}
    </div>
  );
}

function OutcomeBlock({ claim }: { claim: ClaimDetail }) {
  const o = claim.outcome!;
  return (
    <section>
      <h3 className="section-label">Payer answer</h3>
      <div className="card row-actions" style={{ gap: 12 }}>
        {o.code && <span className="code">{o.code}</span>}
        <span style={{ flex: 1, color: "var(--ink)" }}>{o.remark ?? (o.status === "paid" ? "Paid" : "Denied")}</span>
        {o.paid_amount && <span className="muted nowrap">Paid {fmtMoney(o.paid_amount)}</span>}
      </div>
    </section>
  );
}

function ClaimFacts({ claim: c, busy, editing, setEditing, onEdit, readOnly }: {
  claim: ClaimDetail;
  readOnly: boolean;
  busy: boolean;
  editing: boolean;
  setEditing: (editing: boolean) => void;
  onEdit: (changes: ClaimEdit) => Promise<boolean>;
}) {
  const editable = c.state === "open" && !readOnly;
  // An accepted suggestion already shows its change, with its own undo.
  const shown = c.edits.filter((e) => !c.suggestions.some((s) => s.state === "accepted" && s.field === e.field));

  return (
    <section>
      <div className="section-head">
        <h3 className="section-label">Claim</h3>
        {editable && !editing && <button className="link-btn" onClick={() => setEditing(true)}>Edit</button>}
      </div>
      {editable && editing ? (
        <EditForm claim={c} busy={busy} onCancel={() => setEditing(false)}
          onSave={async (changes) => { if (await onEdit(changes)) setEditing(false); }} />
      ) : (
        <dl className="facts">
          <Fact label="Patient" value={c.patient_id} />
          <Fact label="Agency" value={c.agency_id} />
          <Fact label="Modifier" value={c.modifier ?? "None"} />
          <Fact label="Submission date" value={fmtDate(c.submitted_date)} />
          {c.frequency_code === 7 && <Fact label="Corrects" value={c.original_claim_id ?? "–"} />}
        </dl>
      )}
      {c.note && <p className="row-actions" style={{ marginTop: 12 }}><Icon name="alert" /> {c.note}</p>}
      {!editing && shown.map((e) => (
        <div key={e.field} className="fix-done">
          <Icon name="fix" />
          <span style={{ flex: 1 }}>
            <span className="fix-change">{FIELD_LABELS[e.field]} <del>{editText(e, e.original)}</del> → <strong style={{ fontWeight: 500 }}>{editText(e, e.current)}</strong></span>
            <span className="muted"> · Edited</span>
          </span>
          {editable && <button className="btn btn-plain" disabled={busy} onClick={() => onEdit(undo(e, c.edits))}>Undo</button>}
        </div>
      ))}
    </section>
  );
}

const TYPES: Record<string, string> = { "1": "New", "7": "Correction" };
const editText = (e: Edit, value: string | null) => (e.field === "frequency_code" ? TYPES[value ?? ""] : value) ?? "none";

// A claim's type and the claim it corrects only make sense together, so they go back together.
function undo(edit: Edit, all: Edit[]): ClaimEdit {
  const pair = ["frequency_code", "original_claim_id"];
  const edits = pair.includes(edit.field) ? all.filter((e) => pair.includes(e.field)) : [edit];
  const numeric = ["units", "frequency_code"];
  return Object.fromEntries(edits.map((e) => [e.field, numeric.includes(e.field) ? Number(e.original) : e.original]));
}

function EditForm({ claim: c, busy, onCancel, onSave }: {
  claim: ClaimDetail;
  busy: boolean;
  onCancel: () => void;
  onSave: (changes: ClaimEdit) => void;
}) {
  const [units, setUnits] = useState(String(c.units));
  const [modifier, setModifier] = useState(c.modifier ?? "");
  const [authId, setAuthId] = useState(c.auth_id ?? "");
  const [type, setType] = useState(c.frequency_code);
  const [corrects, setCorrects] = useState(c.original_claim_id ?? "");

  function save(e: FormEvent) {
    e.preventDefault();
    const next = {
      units: Number(units),
      modifier: modifier.trim() || null,
      auth_id: authId.trim() || null,
      frequency_code: type,
      original_claim_id: type === 7 ? corrects.trim() || null : null,
    };
    // Send only what the biller changed.
    const changes = Object.fromEntries(Object.entries(next).filter(([k, v]) => v !== c[k as keyof typeof next]));
    if (Object.keys(changes).length) onSave(changes);
    else onCancel();
  }

  return (
    <form onSubmit={save} style={{ display: "flex", flexDirection: "column", gap: 12 }}>
      <div className="edit-grid">
        <label className="field"><span>Units</span><input className="input" type="number" min={1} step={1} required value={units} onChange={(e) => setUnits(e.target.value)} /></label>
        <label className="field"><span>Modifier</span><input className="input" maxLength={2} value={modifier} onChange={(e) => setModifier(e.target.value)} /></label>
        <label className="field"><span>Authorization</span><input className="input" value={authId} onChange={(e) => setAuthId(e.target.value)} /></label>
        <label className="field">
          <span>Type</span>
          <select className="input" value={type} onChange={(e) => setType(Number(e.target.value))}>
            <option value={1}>New</option>
            <option value={7}>Correction</option>
          </select>
        </label>
        {type === 7 && <label className="field"><span>Corrects claim</span><input className="input" required value={corrects} onChange={(e) => setCorrects(e.target.value)} /></label>}
      </div>
      <div className="row-actions">
        <button type="submit" className="btn" disabled={busy}>Save and check</button>
        <button type="button" className="btn btn-plain" onClick={onCancel}>Cancel</button>
      </div>
    </form>
  );
}

const Fact = ({ label, value }: { label: string; value: string }) => (
  <div><dt>{label}</dt><dd className="num">{value}</dd></div>
);

function Visits({ claim }: { claim: ClaimDetail }) {
  return (
    <section>
      <h3 className="section-label">Visits</h3>
      {claim.visits.length === 0 ? (
        <p className="muted">No visits that day</p>
      ) : (
        <div className="table-wrap">
          <table className="table">
            <thead>
              <tr><th scope="col">Visit</th><th scope="col">In</th><th scope="col">Out</th><th scope="col" className="right">Minutes</th><th scope="col">Status</th></tr>
            </thead>
            <tbody>
              {claim.visits.map((v) => (
                <tr key={v.id}>
                  <td className="num">{v.id}</td>
                  <td className="num">{fmtTime(v.clock_in)}</td>
                  <td className="num">{fmtTime(v.clock_out)}</td>
                  <td className="right num">{minutesBetween(v.clock_in, v.clock_out)}</td>
                  <td><VisitBadge status={v.status} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

function AuthorizationBlock({ claim }: { claim: ClaimDetail }) {
  const a = claim.authorization;
  return (
    <section>
      <h3 className="section-label">Authorization</h3>
      {!a ? (
        <p className="muted">None on the claim</p>
      ) : (
        <dl className="facts">
          <Fact label="Number" value={a.id} />
          <Fact label="Dates" value={`${fmtDate(a.start).replace(/, \d+$/, "")} – ${fmtDate(a.end)}`} />
          <Fact label="Units" value={String(a.units)} />
          <Fact label="Left before claim" value={String(a.units_left)} />
        </dl>
      )}
    </section>
  );
}
