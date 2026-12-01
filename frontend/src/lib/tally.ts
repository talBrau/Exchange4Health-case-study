import type { AffectedClaim } from "../api/types";

// Every claim is counted once. Worse goes before better: a new problem counts, also if another one is gone.
export function tally(affected: AffectedClaim[]) {
  const groups = [
    { label: "become ready", tone: "good", n: 0 },
    { label: "were ready, now have a problem", tone: "bad", n: 0 },
    { label: "get a new problem", tone: "bad", n: 0 },
    { label: "keep another problem", tone: "", n: 0 },
    { label: "get a different suggested fix", tone: "", n: 0 },
  ];
  for (const { before, after } of affected) {
    const isNew = after.some((c) => !before.includes(c));
    const gone = before.some((c) => !after.includes(c));
    groups[isNew ? (before.length ? 2 : 1) : !gone ? 4 : after.length ? 3 : 0]!.n += 1;
  }
  return groups.filter((g) => g.n > 0);
}
