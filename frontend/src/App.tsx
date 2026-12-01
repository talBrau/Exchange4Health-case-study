import { useState } from "react";
import { Navigate, NavLink, Route, Routes, useLocation } from "react-router-dom";
import { Assistant, AssistantButton } from "./assistant/Assistant";
import { Icon } from "./components/Icon";
import { useApi } from "./lib/api";
import { useLoad } from "./lib/useLoad";
import { ClaimsPage } from "./pages/ClaimsPage";
import { DocumentPage } from "./pages/DocumentPage";
import { PayersPage } from "./pages/PayersPage";
import { ProposalPage } from "./pages/ProposalPage";

export function App() {
  return (
    <div className="app">
      <Sidebar />
      <main className="main">
        <Routes>
          <Route path="/" element={<Navigate to="/claims" replace />} />
          <Route path="/claims" element={<ClaimsPage />} />
          <Route path="/payers" element={<PayersPage />} />
          <Route path="/documents/:id" element={<DocumentPage />} />
          <Route path="/proposals/:id" element={<ProposalPage />} />
          <Route path="*" element={<div className="page"><h1 className="page-title">Not found</h1></div>} />
        </Routes>
      </main>
      <Assistant />
    </div>
  );
}

function Sidebar() {
  const { api, version } = useApi();
  const [open, setOpen] = useState(true);
  const { pathname } = useLocation();
  const counts = useLoad(async () => {
    const [claims, pending] = await Promise.all([
      api.listClaims({ state: "open", status: "", payer: "", agency: "", code: "", q: "", page: 1, page_size: 1 }),
      api.listPendingProposals(),
    ]);
    return { open: claims.counts.open, pending: pending.length };
  }, String(version));

  return (
    <aside className={open ? "side" : "side collapsed"} aria-label="Sidebar">
      <div className="side-top">
        {open && <span className="brand">Claims check</span>}
        <button className="icon-btn" aria-label={open ? "Collapse sidebar" : "Expand sidebar"} aria-expanded={open} onClick={() => setOpen(!open)}>
          <Icon name="panel" />
        </button>
      </div>
      <nav aria-label="Main">
        <NavLink to="/claims" className={({ isActive }) => (isActive ? "side-item active" : "side-item")} aria-label={open ? undefined : "Claims"}>
          <Icon name="claims" />
          {open && <span className="label">Claims</span>}
          {open && counts.data && <span className="count" aria-label={`${counts.data.open} not submitted`}>{counts.data.open}</span>}
        </NavLink>
        <NavLink
          to="/payers"
          className={({ isActive }) => (isActive || /^\/(documents|proposals)/.test(pathname) ? "side-item active" : "side-item")}
          aria-label={open ? undefined : "Payers"}
        >
          <Icon name="payers" />
          {open && <span className="label">Payers</span>}
          {open && !!counts.data?.pending && <span className="count" aria-label={`${counts.data.pending} pending`}>{counts.data.pending}</span>}
        </NavLink>
        <AssistantButton label={open} className="side-item ask" />
      </nav>
    </aside>
  );
}
