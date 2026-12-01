import { useEffect } from "react";
import { Link, useParams, useSearchParams } from "react-router-dom";
import { AiBadge, KindBadge, ProposalBadge } from "../components/Badges";
import { DocumentText } from "../components/DocumentText";
import { Icon } from "../components/Icon";
import { Loaded } from "../components/States";
import { useApi } from "../lib/api";
import { useLoad } from "../lib/useLoad";
import { effective } from "./PayersPage";

export function DocumentPage() {
  const { id = "" } = useParams();
  const { api, version } = useApi();
  const [params, setParams] = useSearchParams();
  const doc = useLoad(() => api.getDocument(id), id + version);
  const ruleId = params.get("rule");

  // Bring the highlighted sentence into view.
  useEffect(() => {
    document.querySelector("mark")?.scrollIntoView?.({ block: "center", behavior: "smooth" });
  }, [ruleId, doc.data]);

  return (
    <div className="page">
      <Loaded state={doc}>
        {(d) => {
          const selected = d.rules.find((r) => r.id === ruleId);
          const quote = selected?.source.kind === "document" ? [selected.source.quote] : [];
          return (
            <>
              <Link className="back" to={`/payers?payer=${d.payer_id}&tab=documents`}><Icon name="left" small /> Payers</Link>
              <div className="page-head" style={{ justifyContent: "flex-start" }}>
                <KindBadge kind={d.kind} />
                <h1 className="page-title">{d.title}</h1>
              </div>
              <div className="split">
                <DocumentText text={d.text} quotes={quote} />
                <aside className="aside" aria-label="Rules from this document">
                  {d.proposal && (
                    <div className="card row-actions" style={{ justifyContent: "space-between" }}>
                      <ProposalBadge {...d.proposal} />
                      <Link className="btn" to={`/proposals/${d.proposal.id}`}>{d.proposal.status === "pending" ? "Review" : "Proposal"}</Link>
                    </div>
                  )}
                  <h2 className="section-label" style={{ margin: 0 }}>Rules</h2>
                  {d.rules.length === 0 && <p className="muted">None</p>}
                  {d.rules.map((r) => (
                    <button key={r.id} className="rule-btn" aria-pressed={r.id === ruleId}
                      onClick={() => setParams(r.id === ruleId ? {} : { rule: r.id }, { replace: true })}>
                      <span className="row-actions"><span className="code">{r.denial_code}</span>{(r.effective_from || r.effective_to) && <span className="muted">{effective(r)}</span>}</span>
                      <span>{r.text}</span>
                      {r.proposed_by_ai && <AiBadge />}
                    </button>
                  ))}
                </aside>
              </div>
            </>
          );
        }}
      </Loaded>
    </div>
  );
}
