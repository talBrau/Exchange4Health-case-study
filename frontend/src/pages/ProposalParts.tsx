import type { ChangePart, Check, ProposalChange, ProposedRule } from "../api/types";
import { Icon } from "../components/Icon";
import { fmtDate, SERVICES } from "../lib/format";

// One subject of the bulletin: what changes and from when.
export function ChangeBlock({ change: c }: { change: ProposalChange }) {
  const ends = c.parts.every((part) => part.kind === "ended");
  return (
    <section className="change">
      <span className="change-kind">{ends ? "Rule ends" : "New rule"}, proposed by AI</span>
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
      {c.gaps.map((g) => <p key={g} className="look"><Icon name="alert" /> <strong>{g}</strong></p>)}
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

const FAILED: Record<string, string> = {
  up_to_date: "The payer's rules changed since the AI read this. Deny it and add the bulletin again.",
  schema_valid: "The AI's rule has a value or date that is not valid.",
  quote_found: "A source sentence is not in the bulletin.",
  no_conflict: "Two rules would apply to the same claims on the same days.",
};

// Nothing to see when all pass. Of failed checks the first is enough: each blocks.
export function Checks({ checks }: { checks: Check[] }) {
  const failed = checks.find((c) => !c.ok);
  const newCode = checks.some((c) => c.name === "priority_known" && c.message);
  if (failed) {
    return <div className="look" role="alert"><Icon name="x" /><span><strong>Cannot be approved.</strong> {FAILED[failed.name] ?? failed.name}</span></div>;
  }
  return newCode && <div className="look"><Icon name="alert" /> A denial code is new for this payer. On a claim with several problems it counts last.</div>;
}

// The rules themselves, read-only: red ends, green is added.
export function RuleCards({ ends, adds }: { ends: ProposedRule[]; adds: ProposedRule[] }) {
  return (
    <details className="rule-text">
      <summary>See the rule</summary>
      <div className="rule-cards">
        {ends.map((r) => <RuleCard key={r.id} rule={r} what="Ends" />)}
        {adds.map((r) => <RuleCard key={r.id} rule={r} what="New" />)}
      </div>
    </details>
  );
}

function RuleCard({ rule: r, what }: { rule: ProposedRule; what: "Ends" | "New" }) {
  const fields: [string, string][] = [
    ...Object.entries(r.settings).map(([k, v]): [string, string] => [LABELS[k] ?? k.replaceAll("_", " "), settingText(v)]),
    ...(r.effective_from ? [["First day", fmtDate(r.effective_from)] as [string, string]] : []),
    ...(r.effective_to ? [["Last day", fmtDate(r.effective_to)] as [string, string]] : []),
    ["Denial code", r.denial_code],
  ];
  return (
    <section className={what === "Ends" ? "rule-card ends" : "rule-card adds"} aria-label={`${what}: ${r.id}`}>
      <h3><Icon name={what === "Ends" ? "x" : "check"} /> {what}</h3>
      <dl>{fields.map(([label, value]) => <div key={label}><dt>{label}</dt><dd>{value}</dd></div>)}</dl>
      {r.quote && <blockquote>“{r.quote.replaceAll("**", "")}”</blockquote>}
    </section>
  );
}

const LABELS: Record<string, string> = { when: "Days", days: "Days to submit", max_units: "Units a day", multiple: "Units multiple of" };
const VALUES: Record<string, string> = {
  always: "Every day", weekday: "Weekdays", weekend: "Weekends", "8_minute": "8-minute rule", whole_units: "Whole units only",
};

function settingText(value: unknown) {
  const text = typeof value === "string" ? value : JSON.stringify(value);
  return VALUES[text] ?? (SERVICES[text] ? `${text} ${SERVICES[text]}` : text);
}
