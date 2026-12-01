import { useState } from "react";
import type { Api } from "../api/client";
import type { ClaimFilters, ClaimStatus } from "../api/types";
import { Icon } from "../components/Icon";
import { Dialog } from "../components/Overlay";
import { ErrorState } from "../components/States";
import { useApi } from "../lib/api";
import { plural } from "../lib/format";

const MAX_PAGE = 200; // api: page_size ≤ 200

// Every claim that matches the filters, across all pages, with its status now.
export async function collect(api: Api, filters: ClaimFilters): Promise<Map<string, ClaimStatus | null>> {
  const found = new Map<string, ClaimStatus | null>();
  for (let page = 1; ; page++) {
    const p = await api.listClaims({ ...filters, page, page_size: MAX_PAGE });
    p.items.forEach((c) => found.set(c.id, c.status));
    if (page * MAX_PAGE >= p.total || p.items.length === 0) return found;
  }
}

interface Check {
  ready: string[];
  fix: number;
  review: number;
}

// Demo: nothing is sent. Submit only recounts the selection and shows what would happen.
export function BulkSubmit({ filters, selected, onClear }: { filters: ClaimFilters; selected: Set<string>; onClear: () => void }) {
  const { api } = useApi();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<Error | null>(null);
  const [check, setCheck] = useState<Check | null>(null);
  const [done, setDone] = useState<number | null>(null);

  async function submit() {
    setBusy(true);
    setError(null);
    setDone(null);
    try {
      // Recount: a claim may have been edited, submitted or changed since it was selected.
      // Without the status and code filters, so a claim that no longer matches them is still found.
      const now = await collect(api, { ...filters, status: "", code: "" });
      const still = [...selected].filter((id) => now.has(id));
      if (still.length === 0) {
        setError(new Error("The selected claims are no longer open"));
        return;
      }
      const status = (id: string) => now.get(id);
      const next = {
        ready: still.filter((id) => status(id) === "ready"),
        fix: still.filter((id) => status(id) === "suggested_fix").length,
        review: still.filter((id) => status(id) === "needs_review").length,
      };
      if (next.fix + next.review === 0) finish(next.ready.length);
      else setCheck(next);
    } catch (e) {
      setError(e as Error);
    } finally {
      setBusy(false);
    }
  }

  function finish(count: number) {
    setCheck(null);
    setDone(count);
    onClear();
  }

  const all = check ? check.ready.length + check.fix + check.review : 0;
  const notReady = check ? check.fix + check.review : 0;

  return (
    <>
      {done !== null && (
        <div className="banner" role="status">
          <Icon name="check" />
          <span className="grow">{plural(done, "claim")} submitted <span className="muted demo-note">Demo: nothing was sent</span></span>
          <button className="icon-btn" aria-label="Dismiss" onClick={() => setDone(null)}><Icon name="close" /></button>
        </div>
      )}

      {selected.size > 0 && (
        <div className="bulk-bar" role="region" aria-label="Selection">
          <span className="num">{selected.size} selected</span>
          <button className="btn btn-plain" onClick={onClear}>Clear</button>
          <span style={{ flex: 1 }} />
          {error && <ErrorState error={error} />}
          <button className="btn btn-primary" disabled={busy} onClick={submit}>
            <Icon name="send" /> {busy ? "Checking…" : "Submit"}
          </button>
        </div>
      )}

      {check && (
        <Dialog title={`${notReady} of ${all} claims are not ready`} onClose={() => setCheck(null)}>
          <p>{[check.review && `${check.review} ${check.review === 1 ? "needs" : "need"} review`, check.fix && `${check.fix} ${check.fix === 1 ? "has" : "have"} a suggested fix`].filter(Boolean).join(", ")}.</p>
          <div className="dialog-actions bulk-actions">
            <button className="btn" onClick={() => setCheck(null)}>Cancel</button>
            <button className="btn" onClick={() => finish(all)}>Submit all</button>
            {check.ready.length > 0 && (
              <button className="btn btn-primary" data-autofocus onClick={() => finish(check.ready.length)}>Submit the {check.ready.length} ready</button>
            )}
          </div>
        </Dialog>
      )}
    </>
  );
}
