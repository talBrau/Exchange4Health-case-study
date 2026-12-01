import { useEffect, useRef, useState } from "react";
import type { Api } from "../api/client";
import type { ClaimFilters, ClaimStatus } from "../api/types";
import { Icon } from "../components/Icon";
import { ErrorState } from "../components/States";
import { useApi } from "../lib/api";
import { reducedMotion, setValidated } from "../lib/demo";
import { useLoad } from "../lib/useLoad";

const DURATION_MS = 4000;

const ALL_OPEN: ClaimFilters = { state: "open", status: "", payer: "", agency: "", code: "", q: "", page: 1, page_size: 1 };

export const RESULTS: { status: ClaimStatus; label: string }[] = [
  { status: "ready", label: "Ready" },
  { status: "suggested_fix", label: "Suggested fix" },
  { status: "needs_review", label: "Needs review" },
];

type Totals = Record<ClaimStatus, number>;

// The real counts: one small request per status, reading only `total`.
async function totals(api: Api): Promise<Totals> {
  const [ready, fix, review] = await Promise.all(
    RESULTS.map((r) => api.listClaims({ ...ALL_OPEN, status: r.status }).then((p) => p.total)),
  );
  return { ready: ready!, suggested_fix: fix!, needs_review: review! };
}

// Counts shown when `done` of `total` claims are checked. Each status gets its share of the
// cumulative total, so the three always add up to `done`, and at done = total they are exactly `final`.
function partial(final: Totals, done: number, total: number): Totals {
  const out = { ready: 0, suggested_fix: 0, needs_review: 0 };
  let before = 0;
  let cumulative = 0;
  for (const { status } of RESULTS) {
    cumulative += final[status];
    const upTo = total ? Math.round((cumulative * done) / total) : 0;
    out[status] = upTo - before;
    before = upTo;
  }
  return out;
}

// Demo: the checker already ran on the server. Validate fetches its real results and only
// paces how they appear. The end values are the API's totals exactly.
export function ValidatePanel() {
  const { api } = useApi();
  const open = useLoad(() => api.listClaims(ALL_OPEN).then((p) => p.total), "validate-total");
  const [run, setRun] = useState<{ final: Totals; done: number; total: number } | null>(null);
  const [error, setError] = useState<Error | null>(null);
  const [starting, setStarting] = useState(false);
  const timer = useRef(0);

  useEffect(() => () => cancelAnimationFrame(timer.current), []);

  async function start() {
    setError(null);
    setStarting(true);
    let final: Totals;
    try {
      final = await totals(api);
    } catch (e) {
      setError(e as Error);
      setStarting(false);
      return;
    }
    setStarting(false);
    const total = final.ready + final.suggested_fix + final.needs_review;
    if (reducedMotion() || total === 0) {
      setValidated(true);
      return;
    }
    const began = performance.now();
    const step = (now: number) => {
      const t = Math.min(1, (now - began) / DURATION_MS);
      const eased = 1 - (1 - t) ** 2;
      setRun({ final, total, done: Math.round(eased * total) });
      if (t < 1) timer.current = requestAnimationFrame(step);
      else setTimeout(() => setValidated(true), 400);
    };
    setRun({ final, total, done: 0 });
    timer.current = requestAnimationFrame(step);
  }

  if (run) {
    const counts = partial(run.final, run.done, run.total);
    const finished = run.done === run.total;
    return (
      <section className="validate card" aria-label="Validating">
        <div className="validate-head">
          <strong>{finished ? "Validated" : "Validating…"}</strong>
          <span className="muted num">{run.done} of {run.total}</span>
        </div>
        <div className="validate-bar" role="progressbar" aria-label="Claims checked"
          aria-valuemin={0} aria-valuemax={run.total} aria-valuenow={run.done}>
          {RESULTS.map((r) => (
            <span key={r.status} className={`validate-seg seg-${r.status}`} style={{ width: `${(counts[r.status] / run.total) * 100}%` }} />
          ))}
        </div>
        <ul className="validate-counts">
          {RESULTS.map((r) => (
            <li key={r.status}><span className={`dot seg-${r.status}`} aria-hidden="true" />{r.label} <span className="num">{counts[r.status]}</span></li>
          ))}
        </ul>
        {/* Screen readers hear the result once, not every frame. */}
        <p className="sr-only" role="status">
          {finished ? RESULTS.map((r) => `${r.label} ${counts[r.status]}`).join(", ") : "Validating claims"}
        </p>
      </section>
    );
  }

  return (
    <section className="validate card validate-start" aria-label="Validate">
      <button className="btn btn-primary" disabled={!open.data || starting} onClick={start}>
        <Icon name="check" /> {open.data === undefined ? "Validate claims" : `Validate ${open.data} claims`}
      </button>
      {open.error && <ErrorState error={open.error} onRetry={open.reload} />}
      {error && <ErrorState error={error} />}
    </section>
  );
}
