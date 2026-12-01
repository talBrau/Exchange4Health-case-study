import { useState, type FormEvent } from "react";
import type { ChangePart, Check, Proposal, ProposalChange, ProposalEdit } from "../api/types";
import { Icon } from "../components/Icon";
import { dayBefore, fmtDate, settingLabel, settingValue } from "../lib/format";

const plain = (text: string) => text.replaceAll("**", "");

// One subject of the bulletin: what changes, from when, and what the approver must look at.
export function ChangeBlock({ change: c, index, proposal: p, busy, editing, onEdit, onCancel, onSave }: {
  change: ProposalChange;
  index: number;
  proposal: Proposal;
  busy: boolean;
  editing: boolean;
  onEdit?: () => void;
  onCancel: () => void;
  onSave: (edit: ProposalEdit) => void;
}) {
  const what = !c.adds.length ? "Rule ends" : c.ends.length ? "Rule change" : "New rule";
  return (
    <section className="change">
      <span className="change-kind">{what}, {c.edits.length ? "proposed by AI, edited by a person" : "proposed by AI"}</span>
      <h2>
        {c.parts.map((part) => (
          <span key={part.kind + part.rule_id} className={part.kind === "stays" ? "part stays" : "part"}>
            {part.text}<PartDates part={part} oneDate={c.one_date} />
          </span>
        ))}
      </h2>
      {c.one_date && (
        <p className="change-date">
          {c.effective_from ? <>Effective from <strong>{fmtDate(c.effective_from)}</strong></> : "Applies to all dates of service"}
        </p>
      )}
      {c.edits.map((e) => (
        <p key={e.label} className="edited">
          Edited. {e.label}: AI wrote <del>{e.original === null ? "none" : settingValue(e.original)}</del> → <strong>{e.current === null ? "none" : settingValue(e.current)}</strong>
        </p>
      ))}
      {c.gaps.map((g) => <p key={g} className="look"><Icon name="alert" /> <span><strong>{g}</strong> Is that meant?</span></p>)}
      {c.notes.map((n) => (
        <p key={n.text + n.quote} className="look">
          <Icon name="alert" /> <span>{n.text} <q>{plain(n.quote)}</q></span>
        </p>
      ))}
      {editing && <ChangeForm change={c} proposal={p} busy={busy} onCancel={onCancel} onSave={onSave} />}
      {onEdit && <button className="btn" data-edit={index} aria-label={`Edit: ${c.parts.map((x) => x.text).join(" ")}`} onClick={onEdit}>Edit</button>}
    </section>
  );
}

// The start is said once for the whole change, unless its dates do not line up.
function PartDates({ part, oneDate }: { part: ChangePart; oneDate: boolean }) {
  const dates = [];
  if (!oneDate && part.kind === "ended") dates.push(`Last day ${fmtDate(part.effective_to)}`);
  if (!oneDate && part.kind !== "ended") dates.push(part.effective_from ? `From ${fmtDate(part.effective_from)}` : "From any date");
  if (part.kind !== "ended" && part.effective_to) dates.push(`${dates.length ? "until" : "Until"} ${fmtDate(part.effective_to)}`);
  return dates.length > 0 && <span className="part-dates"> {dates.join(" ")}</span>;
}

// What the approver can do about it, in words. The check's own message has the rule ids.
const CHECK_TEXT: Record<string, [string, string]> = {
  up_to_date: ["The payer's rules changed since the AI read this. Reject it and add the bulletin again.", ""],
  schema_valid: ["A value or date is not valid. Edit it, or reject the proposal.", ""],
  quote_found: ["A source sentence is not in the bulletin. Reject the proposal and add the bulletin again.", ""],
  no_conflict: ["Two rules would apply to the same claims on the same days. Edit the dates or values.", ""],
  priority_known: ["", "A denial code is new for this payer. On a claim with several problems it counts last."],
};

// Nothing to see when all pass. `no_gap` is said by the changes' gaps.
export function Checks({ checks }: { checks: Check[] }) {
  // Against newer rules the other checks say nothing about this proposal.
  const outdated = checks.filter((c) => c.name === "up_to_date" && !c.ok);
  const invalid = checks.some((c) => c.name === "schema_valid" && !c.ok);
  const shown = outdated.length ? outdated : checks.filter((c) => (c.ok ? c.message && c.name !== "no_gap" : !(invalid && c.name === "no_conflict")));
  return shown.map((c) => (
    <div key={c.name} className="look review-check" role={c.ok ? undefined : "alert"}>
      <Icon name={c.ok ? "alert" : "x"} />
      <div>
        {!c.ok && <strong>Cannot be approved. </strong>}
        {CHECK_TEXT[c.name]?.[c.ok ? 1 : 0] || c.message || c.name}
        {c.message && CHECK_TEXT[c.name] && c.name !== "up_to_date" && <details><summary>Details</summary>{c.message}</details>}
      </div>
    </div>
  ));
}

// The values that differ, and one date that moves the old rules' last day and the new rules' start together.
// Dates that do not line up are separate inputs.
function ChangeForm({ change: c, proposal: p, busy, onCancel, onSave }: {
  change: ProposalChange;
  proposal: Proposal;
  busy: boolean;
  onCancel: () => void;
  onSave: (edit: ProposalEdit) => void;
}) {
  const adds = c.parts.flatMap((x) => p.adds.filter((r) => r.id === x.rule_id));
  const ends = p.ends.filter((r) => c.ends.includes(r.id));
  const [values, setValues] = useState(() => Object.fromEntries(adds.flatMap((r) =>
    c.fields.map((f) => [`${r.id} ${f}`, r.settings[f] === undefined ? "" : String(r.settings[f])]))));
  const [days, setDays] = useState<Record<string, string>>(() => ({
    all: c.effective_from ?? "",
    ...Object.fromEntries(adds.flatMap((r) => [[`${r.id} from`, r.effective_from ?? ""], [`${r.id} to`, r.effective_to ?? ""]])),
    ...Object.fromEntries(ends.map((r) => [`${r.id} to`, r.effective_to])),
  }));
  // A last day the AI gave or a person removed can be changed back.
  const hasLast = adds.some((r) => r.effective_to || r.edits.some((e) => e.field === "effective_to"));

  function submit(e: FormEvent) {
    e.preventDefault();
    onSave({
      adds: adds.map((r) => {
        const changed = Object.fromEntries(c.fields.filter((f) => f in r.settings_schema && values[`${r.id} ${f}`] !== String(r.settings[f]))
          .map((f) => [f, read(r.settings_schema[f]!.type, values[`${r.id} ${f}`]!)]));
        return {
          id: r.id,
          settings: { ...r.settings, ...changed },
          effective_from: (c.one_date ? days.all : days[`${r.id} from`]) || null,
          effective_to: days[`${r.id} to`] || null,
        };
      }),
      ends: ends.map((r) => ({ id: r.id, effective_to: c.one_date ? dayBefore(days.all!) : days[`${r.id} to`]! })),
    });
  }

  const date = (key: string, label: string, required = false) => (
    <label key={key} className="field">
      <span>{label}</span>
      <input className="input" type="date" min="1900-01-01" max="2999-12-31" required={required} value={days[key]} onChange={(e) => setDays({ ...days, [key]: e.target.value })} />
    </label>
  );

  return (
    <form className="change-form" onSubmit={submit} ref={focusFirst}>
      {adds.map((r) => {
        const label = c.parts.find((x) => x.rule_id === r.id)?.label ?? "";
        return (
          <fieldset key={r.id}>
            {adds.length > 1 && <legend>{label || r.text}</legend>}
            {c.fields.filter((f) => f in r.settings_schema).map((f) => {
              const schema = r.settings_schema[f]!;
              const key = `${r.id} ${f}`;
              const value = values[key]!;
              const set = (v: string) => setValues({ ...values, [key]: v });
              return (
                <label key={f} className="field" title={schema.description}>
                  <span>{settingLabel(f)}</span>
                  {schema.enum ? (
                    <select className="input" value={value} onChange={(e) => set(e.target.value)}>
                      {!schema.enum.includes(value) && <option value={value}>{value || "–"}</option>}
                      {schema.enum.map((v) => <option key={v} value={v}>{settingValue(v)}</option>)}
                    </select>
                  ) : (
                    <input className="input" value={value} onChange={(e) => set(e.target.value)}
                      {...(schema.type === "integer" ? { type: "number", min: 1, max: schema.maximum, step: 1 } : {})} />
                  )}
                </label>
              );
            })}
            {!c.one_date && date(`${r.id} from`, "First day")}
            {hasLast && date(`${r.id} to`, "Last day")}
          </fieldset>
        );
      })}
      {c.one_date
        ? <fieldset>{date("all", "Effective from", ends.length > 0)}</fieldset>
        : ends.map((r) => <fieldset key={r.id}><legend>Ends: {r.text}</legend>{date(`${r.id} to`, "Last day", true)}</fieldset>)}
      <div className="row-actions">
        <button className="btn btn-primary" disabled={busy}>{busy ? "Checking…" : "Save"}</button>
        <button type="button" className="btn" onClick={onCancel}>Cancel</button>
      </div>
    </form>
  );
}

const read = (type: string | undefined, value: string) => (type === "integer" && value !== "" ? Number(value) : value);

// Stable, so it runs when the form opens and not on every key.
const focusFirst = (form: HTMLFormElement | null) => form?.querySelector<HTMLElement>("input, select")?.focus();
