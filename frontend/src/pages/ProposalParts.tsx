import type { ChangePart, Check, Proposal, ProposalChange, ProposedRule } from "../api/types";
import { Icon } from "../components/Icon";
import { fmtDate, SERVICES } from "../lib/format";

// The change in a sentence, then the rules before and after.
export function Policy({ proposal: p }: { proposal: Proposal }) {
  const stays = new Set(p.changes.flatMap((c) => c.parts.filter((x) => x.kind === "stays").map((x) => x.rule_id)));
  return (
    <section className="panel">
      <h2 className="panel-title">{p.adds.length ? "New policy" : "Rule ends"}, proposed by AI</h2>
      {p.changes.map((c, i) => <Change key={i} change={c} />)}
      <div className="compare">
        <div>
          <h3 className="compare-head">Before</h3>
          {p.ends.map((r) => <RuleTile key={r.id} rule={r} tone="ends" />)}
          {!p.ends.length && <p className="rule-tile empty">No rule</p>}
        </div>
        <span className="compare-arrow"><Icon name="right" /></span>
        <div>
          <h3 className="compare-head">After</h3>
          {p.adds.map((r) => <RuleTile key={r.id} rule={r} tone={stays.has(r.id) ? "stays" : "adds"} />)}
          {!p.adds.length && <p className="rule-tile empty">No rule</p>}
        </div>
      </div>
    </section>
  );
}

function Change({ change: c }: { change: ProposalChange }) {
  return (
    <div className="policy">
      <div className="policy-row">
        <p className="policy-text">
          {c.parts.map((part) => (
            <span key={part.kind + part.rule_id} className={part.kind === "stays" ? "part stays" : "part"}>
              {part.text}<PartDates part={part} oneDate={c.one_date} />
            </span>
          ))}
        </p>
        {c.one_date && <span className="date-pill">{c.effective_from ? `From ${fmtDate(c.effective_from)}` : "All dates of service"}</span>}
      </div>
      {c.gaps.map((g) => <p key={g} className="look"><Icon name="alert" /> <strong>{g}</strong></p>)}
    </div>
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

// Read-only: red ends, green is new, grey stays. What the rule asks for is the big value.
function RuleTile({ rule: r, tone }: { rule: ProposedRule; tone: "ends" | "adds" | "stays" }) {
  const word = { ends: "Ends", adds: "New", stays: "Stays" }[tone];
  const { service, when, ...asks } = r.settings;
  const value = Object.entries(asks).map(([k, v]) => VALUE_OF[k]?.(settingText(v)) ?? settingText(v)).join(", ");
  const scope = [service, when].filter((v) => v !== undefined).map(settingText).join(" · ");
  return (
    <section className={`rule-tile ${tone}`} aria-label={`${word}: ${r.id}`}>
      <span className="rule-word"><Icon name={tone === "ends" ? "x" : "check"} small /> {word}</span>
      <strong className="rule-value">{value || TITLES[r.denial_code] || r.denial_code}</strong>
      {scope && <span>{scope}</span>}
      <span className="rule-dates">
        {r.effective_from && <span>From {fmtDate(r.effective_from)}</span>}
        {r.effective_to && <span>Last day {fmtDate(r.effective_to)}</span>}
        <span className="code">{r.denial_code}</span>
      </span>
    </section>
  );
}

const VALUE_OF: Record<string, (v: string) => string> = {
  days: (v) => `${v} days to submit`,
  max_units: (v) => `${v} units a day`,
  multiple: (v) => `Multiple of ${v} units`,
  modifier: (v) => `Modifier ${v}`,
};

// Rule types without settings.
const TITLES: Record<string, string> = {
  D01: "Verified visit", D02: "Authorized units", D05: "No duplicates", D07: "Authorization number", D08: "Authorization matches",
};
const VALUES: Record<string, string> = {
  always: "Every day", weekday: "Weekdays", weekend: "Weekends", "8_minute": "8-minute rule", whole_units: "Whole units only",
};

function settingText(value: unknown) {
  const text = typeof value === "string" ? value : JSON.stringify(value);
  return VALUES[text] ?? (SERVICES[text] ? `${text} ${SERVICES[text]}` : text);
}
