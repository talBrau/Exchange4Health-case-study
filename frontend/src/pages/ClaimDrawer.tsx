import { useState } from "react";
import { Link } from "react-router-dom";
import { ApiError } from "../api/client";
import type { ClaimDetail, Finding, Suggestion, SuggestionAction } from "../api/types";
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
}

export function ClaimDrawer({ id, onOpen, onClose }: Props) {
  const { api, refresh } = useApi();
  const claim = useLoad(() => api.getClaim(id), id);
  const [alsoChanged, setAlsoChanged] = useState<string[]>([]);
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<Error | null>(null);
  const [confirming, setConfirming] = useState(false);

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

  async function act(s: Suggestion, action: SuggestionAction) {
    const result = await run(() => api.actOnSuggestion(id, s.id, action));
    if (!result) return;
    claim.setData(result.claim);
    setAlsoChanged(result.also_changed);
    refresh();
  }

  async function submit(withFindings: boolean) {
    try {
      setBusy(true);
      const result = await api.submitClaim(id, withFindings);
      claim.setData(result);
      setConfirming(false);
      refresh();
    } catch (e) {
      // The claim changed under us: reload it so the dialog names the real findings.
      if (e instanceof ApiError && e.code === "has_findings") claim.reload();
      else setActionError(e as Error);
      if (!(e instanceof ApiError && e.code === "has_findings")) setConfirming(false);
    } finally {
      setBusy(false);
    }
  }

  const c = claim.data?.id === id ? claim.data : undefined;

  return (
    <Drawer label={`Claim ${id}`} onClose={onClose}>
      <header className="drawer-head">
        <div style={{ flex: 1, minWidth: 0 }}>
          <div className="drawer-title">
            <h2 className="num">{id}</h2>
            {c && <ClaimBadge claim={c} />}
          </div>
          {c && (
            <p className="meta">
              {[c.payer.name, `${c.service} ${SERVICES[c.service] ?? ""}`.trim(), fmtDate(c.service_date), plural(c.units, "unit"), fmtMoney(c.amount)]
                .map((part, i) => <span key={i}>{i > 0 && <span aria-hidden="true">·&nbsp;</span>}{part}</span>)}
            </p>
          )}
        </div>
        <button className="icon-btn" aria-label="Close claim" onClick={onClose}><Icon name="close" /></button>
      </header>

      <div className="drawer-body">
        {claim.error ? (
          <ErrorState error={claim.error} onRetry={claim.reload} />
        ) : !c ? (
          <Loading />
        ) : (
          <>
            {actionError && <ErrorState error={actionError} />}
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
            <Suggestions claim={c} busy={busy} onAct={act} />
            <Findings claim={c} />
            <ClaimFacts claim={c} />
            <Visits claim={c} />
            <AuthorizationBlock claim={c} />
          </>
        )}
      </div>

      {c && c.state === "open" && (
        <footer className="drawer-foot">
          <span className="muted">{unresolved(c).length ? plural(unresolved(c).length, "open finding") : "No open findings"}</span>
          <button
            className={c.suggestions.some((s) => s.state === "pending") ? "btn" : "btn btn-primary"}
            disabled={busy}
            onClick={() => setConfirming(true)}
          >
            <Icon name="send" /> Submit to {c.payer.name}
          </button>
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

function Suggestions({ claim, busy, onAct }: { claim: ClaimDetail; busy: boolean; onAct: (s: Suggestion, a: SuggestionAction) => void }) {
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
            <dt>Claim says</dt>
            <dd>{f.evidence.claim}</dd>
            <dt>{f.evidence.record_label} says</dt>
            <dd>{f.evidence.record}</dd>
            <dt>Source</dt>
            <dd>
              {f.source.kind === "document" ? (
                <>
                  <span className="quote">“{f.source.quote.replaceAll("**", "")}”</span>
                  <br />
                  <Link to={`/documents/${f.source.document_id}?rule=${f.rule_id}`}>{f.source.label}</Link>
                </>
              ) : (
                <span>{f.source.label} · {plural(f.source.claim_count, "claim")}</span>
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
    <section className="card">
      <div className="row-actions" style={{ marginBottom: o.remark ? 8 : 0 }}>
        <ClaimBadge claim={claim} />
        {o.code && <span className="code">{o.code}</span>}
        <span className="muted" style={{ marginLeft: "auto" }}>Paid {fmtMoney(o.paid_amount)}</span>
      </div>
      {o.remark && <p style={{ color: "var(--ink)" }}>{o.remark}</p>}
    </section>
  );
}

function ClaimFacts({ claim: c }: { claim: ClaimDetail }) {
  return (
    <section>
      <h3 className="section-label">Claim</h3>
      <dl className="facts">
        <Fact label="Patient" value={c.patient_id} />
        <Fact label="Agency" value={c.agency_id} />
        <Fact label="Modifier" value={c.modifier ?? "None"} />
        <Fact label="Submitted" value={fmtDate(c.submitted_date)} />
        {c.frequency_code === 7 && <Fact label="Corrects" value={c.original_claim_id ?? "–"} />}
      </dl>
    </section>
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
