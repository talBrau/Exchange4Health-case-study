import type { ChangePart, Check, ProposalChange } from "../api/types";
import { Icon } from "../components/Icon";
import { fmtDate } from "../lib/format";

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
