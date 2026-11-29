import { useState, type FormEvent } from "react";
import type { PayerSummary } from "../api/types";
import { Dialog } from "../components/Overlay";
import { ErrorState } from "../components/States";
import { useApi } from "../lib/api";

export function AddBulletinDialog({ payers, defaultPayer, onClose, onCreated }: {
  payers: PayerSummary[];
  defaultPayer: string;
  onClose: () => void;
  onCreated: (proposalId: string) => void;
}) {
  const { api, refresh } = useApi();
  const [payerId, setPayerId] = useState(defaultPayer || payers[0]?.id || "");
  const [title, setTitle] = useState("");
  const [text, setText] = useState("");
  const [reading, setReading] = useState(false);
  const [error, setError] = useState<Error | null>(null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setReading(true);
    setError(null);
    try {
      const { proposal_id } = await api.addBulletin({ payer_id: payerId, title: title.trim(), text });
      refresh();
      onCreated(proposal_id);
    } catch (err) {
      setError(err as Error);
      setReading(false);
    }
  }

  return (
    <Dialog title="Add bulletin" onClose={() => !reading && onClose()} wide>
      <form onSubmit={submit} style={{ display: "flex", flexDirection: "column", gap: 14 }}>
        <fieldset disabled={reading} style={{ border: 0, padding: 0, margin: 0, display: "flex", flexDirection: "column", gap: 14 }}>
          <div className="edit-grid">
            <label className="field">
              <span>Payer</span>
              <select className="input" value={payerId} onChange={(e) => setPayerId(e.target.value)}>
                {payers.map((p) => <option key={p.id} value={p.id}>{p.name}</option>)}
              </select>
            </label>
            <label className="field">
              <span>Title</span>
              <input className="input" value={title} onChange={(e) => setTitle(e.target.value)} placeholder="Provider Notice 2026-11" required />
            </label>
          </div>
          <label className="field">
            <span>Text</span>
            <textarea className="input" value={text} onChange={(e) => setText(e.target.value)} required />
          </label>
        </fieldset>
        {error && <ErrorState error={error} />}
        <div className="dialog-actions">
          {reading ? (
            <span className="row-actions muted" role="status"><span className="spinner" aria-hidden="true" /> Reading bulletin…</span>
          ) : (
            <>
              <button type="button" className="btn" onClick={onClose}>Cancel</button>
              <button type="submit" className="btn btn-primary" disabled={!text.trim() || !title.trim()}>Read bulletin</button>
            </>
          )}
        </div>
      </form>
    </Dialog>
  );
}
