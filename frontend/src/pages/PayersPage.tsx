import { useState, type ReactNode } from "react";
import { Link, useNavigate, useSearchParams } from "react-router-dom";
import type { PayerDetail, Rule, RuleSetVersion } from "../api/types";
import { AiBadge, KindBadge, ProposalBadge } from "../components/Badges";
import { Icon } from "../components/Icon";
import { Empty, Loaded } from "../components/States";
import { useApi } from "../lib/api";
import { fmtDate, plural } from "../lib/format";
import { useLoad } from "../lib/useLoad";
import { AddBulletinDialog } from "./AddBulletinDialog";
import { PayerMenu } from "./PayerMenu";

type Tab = "rules" | "documents" | "history";

export function PayersPage() {
  const { api, version } = useApi();
  const navigate = useNavigate();
  const [params, setParams] = useSearchParams();
  const [adding, setAdding] = useState(false);
  const payers = useLoad(() => api.listPayers(), `payers${version}`);
  const pending = useLoad(() => api.listPendingProposals(), `pending${version}`);

  const payerId = params.get("payer") ?? payers.data?.[0]?.id ?? "";
  const wanted = params.get("tab");
  const tab: Tab = wanted === "documents" || wanted === "history" ? wanted : "rules";

  const set = (key: string, value: string) => {
    const next = new URLSearchParams(params);
    next.set(key, value);
    setParams(next, { replace: true });
  };

  return (
    <div className="page">
      <h1 className="sr-only">Payers</h1>

      {/* Nothing pending: no section. An error still shows. */}
      {(pending.error || !!pending.data?.length) && (
        <section style={{ marginBottom: 40 }}>
          <h2 className="section-label">Pending approval</h2>
          <Loaded state={pending}>
            {(list) => (
              <div className="list">
                {list.map((p) => (
                  <div key={p.id} className="list-row">
                    <div className="grow">
                      <span className="title">{p.payer.name} · {p.title}</span>
                      <span className="muted">{p.summary}</span>
                    </div>
                    <Link className="btn" to={`/proposals/${p.id}`}>Review</Link>
                  </div>
                ))}
              </div>
            )}
          </Loaded>
        </section>
      )}

      <Loaded state={payers}>
        {(list) => payerId && (
          <PayerSection id={payerId} tab={tab} onTab={(t) => set("tab", t)}
            menu={<PayerMenu payers={list} selected={payerId} onSelect={(id) => set("payer", id)} />}
            add={<button className="btn btn-primary" onClick={() => setAdding(true)}><Icon name="plus" /> Add bulletin</button>} />
        )}
      </Loaded>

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

function PayerSection({ id, tab, onTab, menu, add }: {
  id: string;
  tab: Tab;
  onTab: (tab: Tab) => void;
  menu: ReactNode;
  add: ReactNode;
}) {
  const { api, version } = useApi();
  const payer = useLoad(() => api.getPayer(id), id + version);
  return (
    <Loaded state={payer}>
      {(p) => {
        const button = (value: Tab, label: string, count: number) => (
          <button role="tab" className="tab" aria-selected={tab === value} onClick={() => onTab(value)}>
            {label} <span className="count">{count}</span>
          </button>
        );
        return (
            <section>
              <div className="payer-head">
                {menu}
              </div>
              <div className="list-bar">
                <div className="tabs" role="tablist" aria-label="Payer details">
                  {button("rules", "Rules", p.rules.length)}
                  {button("documents", "Documents", p.documents.length)}
                  {button("history", "History", p.history.length)}
                </div>
                <div className="filters">{add}</div>
              </div>
              {tab === "rules" && <RulesTable rules={p.rules} />}
              {tab === "documents" && <DocumentsList payer={p} />}
              {tab === "history" && <History versions={p.history} />}
              {tab !== "history" && <p className="rule-version" title="Rule set version">v{p.rule_set_version}</p>}
            </section>
        );
      }}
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

// Where a version without an AI proposal came from: the sources of the rules it added.
function origin(v: RuleSetVersion): string {
  const labels = [...new Set(v.adds.map((r) => (r.source.kind === "document" ? `From ${r.source.label}` : r.source.label)))];
  return labels.length ? labels.join(", ") : "Set up manually";
}

// One line per version: how many rules changed. A click shows which.
function History({ versions }: { versions: RuleSetVersion[] }) {
  const [open, setOpen] = useState<number | null>(null);
  return (
    <div className="list">
      {versions.map((v) => (
        <div key={v.version} className="list-row" style={{ alignItems: "flex-start" }}>
          <span className="code">v{v.version}</span>
          <div className="grow">
            <button className="history-toggle" aria-expanded={open === v.version} onClick={() => setOpen(open === v.version ? null : v.version)}>
              {[v.adds.length && `Added ${plural(v.adds.length, "rule")}`, v.ends.length && `Ended ${plural(v.ends.length, "rule")}`].filter(Boolean).join(", ") || "No rule changes"}
              <Icon name={open === v.version ? "down" : "right"} small />
            </button>
            {open === v.version && (
              <>
                {v.ends.map((r) => <span key={r.id}><span className="muted">Ended {fmtDate(r.effective_to)}:</span> {r.text}</span>)}
                {v.adds.map((r) => <span key={r.id}><span className="muted">Added, {effective(r)}:</span> {r.text}</span>)}
              </>
            )}
          </div>
          {v.approval ? (
            <>
              <AiBadge />
              <span className="muted">Approved {fmtDate(v.approval.at.slice(0, 10))}</span>
              <Link to={`/proposals/${v.approval.proposal_id}`}>Proposal</Link>
            </>
          ) : <span className="muted">{origin(v)}</span>}
        </div>
      ))}
    </div>
  );
}

function DocumentsList({ payer }: { payer: PayerDetail }) {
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
          {d.proposal && <ProposalBadge {...d.proposal} />}
          <Link className="btn" to={`/documents/${d.id}`}>Open</Link>
        </div>
      ))}
    </div>
  );
}
