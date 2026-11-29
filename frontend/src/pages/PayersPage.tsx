import { useState } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import type { PayerDetail, Rule } from "../api/types";
import { AiBadge, KindBadge, PendingBadge } from "../components/Badges";
import { Icon } from "../components/Icon";
import { Empty, Loaded } from "../components/States";
import { useApi } from "../lib/api";
import { fmtDate, plural } from "../lib/format";
import { useLoad } from "../lib/useLoad";
import { AddBulletinDialog } from "./AddBulletinDialog";

export function PayersPage() {
  const { api, version } = useApi();
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const [adding, setAdding] = useState(false);
  const payers = useLoad(() => api.listPayers(), `payers${version}`);
  const pending = useLoad(() => api.listPendingProposals(), `pending${version}`);

  const payerId = params.get("payer") ?? payers.data?.[0]?.id ?? "";
  const tab = params.get("tab") === "documents" ? "documents" : "rules";

  const set = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    next.set(key, value);
    setParams(next, { replace: true });
  };

  return (
    <div className="page">
      <div className="page-head">
        <h1 className="page-title">Payers</h1>
        <button className="btn" onClick={() => setAdding(true)}><Icon name="plus" /> Add bulletin</button>
      </div>

      <section style={{ marginBottom: 40 }}>
        <h2 className="section-label">Pending approval</h2>
        <Loaded state={pending}>
          {(list) => list.length === 0 ? (
            <div className="list"><Empty>Nothing pending</Empty></div>
          ) : (
            <div className="list">
              {list.map((p) => (
                <div key={p.id} className="list-row">
                  <div className="grow">
                    <span className="title">{p.payer.name}</span>
                    <span className="muted">{p.summary}</span>
                  </div>
                  <Link className="btn" to={`/proposals/${p.id}`}>Review</Link>
                </div>
              ))}
            </div>
          )}
        </Loaded>
      </section>

      <Loaded state={payers}>
        {(list) => (
          <div className="seg-group" role="group" aria-label="Payer" style={{ marginBottom: 24 }}>
            {list.map((p) => (
              <button key={p.id} className="seg" aria-pressed={p.id === payerId} onClick={() => set("payer", p.id)}>
                {p.name}
                {p.pending_count > 0 && <span className="count" aria-label={`${p.pending_count} pending`}>{p.pending_count}</span>}
              </button>
            ))}
          </div>
        )}
      </Loaded>

      {payerId && <PayerSection id={payerId} tab={tab} onTab={(t) => set("tab", t)} pendingDocs={(pending.data ?? []).map((x) => x.document_id)} />}

      {adding && (
        <AddBulletinDialog
          payers={payers.data ?? []}
          defaultPayer={payerId}
          onClose={() => setAdding(false)}
          onCreated={(id) => navigate(`/proposals/${id}`)}
        />
      )}
    </div>
  );
}

function PayerSection({ id, tab, onTab, pendingDocs }: {
  id: string;
  tab: "rules" | "documents";
  onTab: (tab: "rules" | "documents") => void;
  pendingDocs: string[];
}) {
  const { api, version } = useApi();
  const payer = useLoad(() => api.getPayer(id), id + version);
  return (
    <Loaded state={payer}>
      {(p) => (
            <section>
              <div className="row-actions" style={{ marginBottom: 12, gap: 12 }}>
                <h2 style={{ fontSize: 20, fontWeight: 400, color: "var(--ink)" }}>{p.name}</h2>
                <span className="muted">Rule set v{p.rule_set_version}</span>
              </div>
              <div className="tabs" role="tablist" aria-label="Payer details" style={{ borderBottom: "1px solid var(--hairline)", marginBottom: 16 }}>
                <button role="tab" className="tab" aria-selected={tab === "rules"} onClick={() => onTab("rules")}>
                  Rules <span className="count">{p.rules.length}</span>
                </button>
                <button role="tab" className="tab" aria-selected={tab === "documents"} onClick={() => onTab("documents")}>
                  Documents <span className="count">{p.documents.length}</span>
                </button>
              </div>
              {tab === "rules" ? <RulesTable rules={p.rules} /> : <DocumentsList payer={p} pendingDocs={pendingDocs} />}
            </section>
      )}
    </Loaded>
  );
}

export function effective(r: Pick<Rule, "effective_from" | "effective_to">): string {
  if (!r.effective_from && !r.effective_to) return "Always";
  if (!r.effective_to) return `From ${fmtDate(r.effective_from)}`;
  if (!r.effective_from) return `Until ${fmtDate(r.effective_to)}`;
  return `${fmtDate(r.effective_from)} – ${fmtDate(r.effective_to)}`;
}

function RulesTable({ rules }: { rules: Rule[] }) {
  if (rules.length === 0) return <div className="table-wrap"><Empty>No rules yet</Empty></div>;
  return (
    <div className="table-wrap">
      <table className="table">
        <thead>
          <tr><th scope="col">Rule</th><th scope="col">Code</th><th scope="col">Effective</th><th scope="col">Source</th></tr>
        </thead>
        <tbody>
          {rules.map((r) => (
            <tr key={r.id}>
              <td className="wrap">
                <span className="row-actions">{r.text}{r.proposed_by_ai && <AiBadge />}</span>
              </td>
              <td><span className="code">{r.denial_code}</span></td>
              <td>{effective(r)}</td>
              <td>
                {r.source.kind === "document"
                  ? <Link to={`/documents/${r.source.document_id}?rule=${r.id}`}>{r.source.label}</Link>
                  : <span className="muted">{r.source.label} · {r.source.claim_count}</span>}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function DocumentsList({ payer, pendingDocs }: { payer: PayerDetail; pendingDocs: string[] }) {
  if (payer.documents.length === 0) return <div className="list"><Empty>No documents yet</Empty></div>;
  return (
    <div className="list">
      {payer.documents.map((d) => (
        <div key={d.id} className="list-row">
          <KindBadge kind={d.kind} />
          <div className="grow">
            <span className="title">{d.title}</span>
            <span className="muted">{plural(d.rule_count, "rule")}</span>
          </div>
          {pendingDocs.includes(d.id) && <PendingBadge />}
          <Link className="btn" to={`/documents/${d.id}`}>Open</Link>
        </div>
      ))}
    </div>
  );
}
