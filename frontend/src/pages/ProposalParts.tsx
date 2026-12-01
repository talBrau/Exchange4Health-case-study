import { useState, type FormEvent } from "react";
import type { ProposalFieldEdit, SettingSchema } from "../api/types";
import { Icon } from "../components/Icon";

// Pieces of a proposed rule's card.

type Settings = Record<string, unknown>;
type Dates = Record<string, string | null>;

export const Quote = ({ text }: { text: string }) => <blockquote className="proposal-quote">“{text.replaceAll("**", "")}”</blockquote>;

// What the checks cannot decide and the approver must look at.
export function Notes({ notes }: { notes: string[] }) {
  return notes.map((n) => <span key={n} className="note"><Icon name="alert" small /> {n}</span>);
}

export function Edits({ edits }: { edits: ProposalFieldEdit[] }) {
  return edits.map((e) => (
    <span key={e.field} className="edited">
      Edited {e.field.replace("_", " ")}: AI wrote <del>{e.original ?? "none"}</del> → <strong>{e.current ?? "none"}</strong>
    </span>
  ));
}

// Inputs come from the settings schema of the rule type.
export function EditForm({ schema, settings, dates, required, busy, onSave, onCancel }: {
  schema: Record<string, SettingSchema>;
  settings: Settings;
  dates: Dates;
  required?: boolean;
  busy: boolean;
  onSave: (settings: Settings, dates: Dates) => void;
  onCancel: () => void;
}) {
  const [values, setValues] = useState(() =>
    Object.fromEntries(Object.keys(schema).map((k) => [k, settings[k] === undefined ? "" : String(settings[k])])));
  const [days, setDays] = useState(dates);

  function submit(e: FormEvent) {
    e.preventDefault();
    const read = (k: string, v: string) => (schema[k]!.type === "integer" && v !== "" ? Number(v) : v);
    onSave(Object.fromEntries(Object.entries(values).map(([k, v]) => [k, read(k, v)])), days);
  }

  return (
    <form onSubmit={submit} style={{ display: "flex", flexDirection: "column", gap: 10 }}>
      <div className="edit-grid">
        {Object.entries(schema).map(([k, s]) => (
          <label key={k} className="field" title={s.description}>
            <span>{k.replace("_", " ")}</span>
            {s.enum ? (
              <select className="input" value={values[k]} onChange={(e) => setValues({ ...values, [k]: e.target.value })}>
                {!s.enum.includes(values[k]!) && <option value={values[k]}>{values[k] || "–"}</option>}
                {s.enum.map((v) => <option key={v}>{v}</option>)}
              </select>
            ) : (
              <input className="input" value={values[k]} onChange={(e) => setValues({ ...values, [k]: e.target.value })}
                {...(s.type === "integer" ? { type: "number", min: 1, max: s.maximum, step: 1 } : {})} />
            )}
          </label>
        ))}
        {Object.keys(dates).map((k) => (
          <label key={k} className="field">
            <span>{k === "effective_to" ? "last day" : "first day"}</span>
            <input className="input" type="date" required={required} value={days[k] ?? ""}
              onChange={(e) => setDays({ ...days, [k]: e.target.value || null })} />
          </label>
        ))}
      </div>
      <div className="row-actions">
        <button className="btn" disabled={busy}>{busy ? "Checking…" : "Save and check"}</button>
        <button type="button" className="btn btn-plain" onClick={onCancel}>Cancel</button>
      </div>
    </form>
  );
}
