import { useSearchParams } from "react-router-dom";
import type { ClaimFilters, ClaimState, ClaimStatus } from "../api/types";
import { ClaimBadge } from "../components/Badges";
import { Empty, ErrorState, Loading } from "../components/States";
import { useApi } from "../lib/api";
import { DENIAL_CODES, fmtDate, fmtMoney } from "../lib/format";
import { useLoad } from "../lib/useLoad";
import { ClaimDrawer } from "./ClaimDrawer";

export const PAGE_SIZE = 20;

const TABS: { state: ClaimState; label: string }[] = [
  { state: "open", label: "Not submitted" },
  { state: "submitted", label: "Submitted" },
  { state: "paid", label: "Paid" },
  { state: "denied", label: "Denied" },
];

const STATUSES: { value: ClaimStatus | ""; label: string }[] = [
  { value: "", label: "All" },
  { value: "suggested_fix", label: "Suggested fix" },
  { value: "needs_review", label: "Needs review" },
  { value: "ready", label: "Ready" },
];

// Every filter lives in the URL, so a reload or a shared link keeps it.
function readFilters(params: URLSearchParams): ClaimFilters {
  const state = (params.get("tab") ?? "open") as ClaimState;
  return {
    state: TABS.some((t) => t.state === state) ? state : "open",
    status: (params.get("status") ?? "") as ClaimStatus | "",
    payer: params.get("payer") ?? "",
    agency: params.get("agency") ?? "",
    code: params.get("code") ?? "",
    q: params.get("q") ?? "",
    page: Math.max(1, Number(params.get("page")) || 1),
    page_size: PAGE_SIZE,
  };
}

export function ClaimsPage() {
  const { api, version } = useApi();
  const [params, setParams] = useSearchParams();
  const filters = readFilters(params);
  const openId = params.get("claim");
  const hasStatus = filters.state === "open" || filters.state === "submitted";

  const list = useLoad(() => api.listClaims(filters), JSON.stringify(filters) + version);
  const payers = useLoad(() => api.listPayers(), "payers");
  const agencies = useLoad(() => api.listAgencies(), "agencies");

  // Change one or more URL params. Any filter change goes back to page 1.
  function set(changes: Record<string, string>, keepPage = false) {
    const next = new URLSearchParams(params);
    for (const [key, value] of Object.entries(changes)) {
      if (value) next.set(key, value);
      else next.delete(key);
    }
    if (!keepPage) next.delete("page");
    setParams(next, { replace: "q" in changes });
  }

  const page = list.data;
  const pages = page ? Math.max(1, Math.ceil(page.total / page.page_size)) : 1;

  return (
    <div className="page">
      <div className="page-head">
        <h1 className="page-title">Claims</h1>
        <label className="field">
          <span className="sr-only">Search claim ID</span>
          <input className="input" type="search" placeholder="Claim ID" value={filters.q}
            onChange={(e) => set({ q: e.target.value })} style={{ width: 200 }} />
        </label>
      </div>

      <div className="list-bar">
        <div className="tabs" role="tablist" aria-label="Claim state">
          {TABS.map((t) => (
            <button key={t.state} role="tab" className="tab" aria-selected={filters.state === t.state}
              onClick={() => set({ tab: t.state === "open" ? "" : t.state, status: "" })}>
              {t.label}
              {page && <span className="count">{page.counts[t.state]}</span>}
            </button>
          ))}
        </div>
      </div>

      <div className="sub-bar">
        {hasStatus ? (
          <div className="seg-group" role="group" aria-label="Status">
            {STATUSES.map((s) => (
              <button key={s.value} className="seg" aria-pressed={filters.status === s.value} onClick={() => set({ status: s.value })}>
                {s.label}
              </button>
            ))}
          </div>
        ) : <span />}
        <div className="filters">
          <Select label="Payer" value={filters.payer} onChange={(v) => set({ payer: v })}
            options={[["", "All payers"], ...(payers.data ?? []).map((p): [string, string] => [p.id, p.name])]} />
          <Select label="Agency" value={filters.agency} onChange={(v) => set({ agency: v })}
            options={[["", "All agencies"], ...(agencies.data ?? []).map((a): [string, string] => [a, a])]} />
          <Select label="Code" value={filters.code} onChange={(v) => set({ code: v })}
            options={[["", "All codes"], ...DENIAL_CODES.map((c): [string, string] => [c, c])]} />
        </div>
      </div>

      {list.error ? (
        <ErrorState error={list.error} onRetry={list.reload} />
      ) : !page ? (
        <Loading />
      ) : page.items.length === 0 ? (
        <div className="table-wrap"><Empty>No claims match these filters.</Empty></div>
      ) : (
        <div className="table-wrap" aria-busy={list.loading}>
          <table className="table">
            <thead>
              <tr>
                <th scope="col">Claim</th>
                <th scope="col">Payer</th>
                <th scope="col">Agency</th>
                <th scope="col">Service</th>
                <th scope="col">Service date</th>
                <th scope="col" className="right">Units</th>
                <th scope="col" className="right">Amount</th>
                <th scope="col">{hasStatus ? "Status" : "Outcome"}</th>
              </tr>
            </thead>
            <tbody>
              {page.items.map((c) => (
                <tr key={c.id} className={c.id === openId ? "selected" : undefined}>
                  <td>
                    <button className="link-btn num" onClick={() => set({ claim: c.id }, true)} aria-label={`Open claim ${c.id}`}>{c.id}</button>
                  </td>
                  <td>{c.payer.name}</td>
                  <td>{c.agency_id}</td>
                  <td>{c.service}</td>
                  <td>{fmtDate(c.service_date)}</td>
                  <td className="right num">{c.units}</td>
                  <td className="right num">{fmtMoney(c.amount)}</td>
                  <td>
                    <span className="row-actions">
                      <ClaimBadge claim={c} />
                      <span className="codes">{c.codes.join(" ")}</span>
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}

      {page && page.total > 0 && (
        <nav className="pager" aria-label="Pages">
          <span className="muted num" style={{ marginRight: "auto" }}>
            {(page.page - 1) * page.page_size + 1}–{Math.min(page.page * page.page_size, page.total)} of {page.total}
          </span>
          {pages > 1 && (
            <>
              <button className="btn" disabled={page.page <= 1} onClick={() => set({ page: String(page.page - 1) }, true)}>Previous</button>
              <button className="btn" disabled={page.page >= pages} onClick={() => set({ page: String(page.page + 1) }, true)}>Next</button>
            </>
          )}
        </nav>
      )}

      {openId && <ClaimDrawer key={openId} id={openId} onOpen={(id) => set({ claim: id }, true)} onClose={() => set({ claim: "" }, true)} />}
    </div>
  );
}

function Select({ label, value, options, onChange }: {
  label: string;
  value: string;
  options: [string, string][];
  onChange: (value: string) => void;
}) {
  return (
    <label>
      <span className="sr-only">{label}</span>
      <select className="input" value={value} onChange={(e) => onChange(e.target.value)}>
        {options.map(([v, text]) => <option key={v} value={v}>{text}</option>)}
      </select>
    </label>
  );
}
