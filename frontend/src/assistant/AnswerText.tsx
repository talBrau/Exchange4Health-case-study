import type { ReactNode } from "react";
import { Link, useLocation } from "react-router-dom";
import type { Ref } from "./ask";

const enc = encodeURIComponent;

export function RefLink({ to, onFollow, children }: { to: Ref; onFollow: () => void; children?: ReactNode }) {
  const { pathname, search } = useLocation();
  return <Link to={href(to, pathname === "/claims" ? search : "")} onClick={onFollow}>{children ?? to.label}</Link>;
}

// A claim opens in the drawer, with the list's filters kept.
function href(ref: Ref, claimsSearch: string): string {
  if (ref.kind === "claim") {
    const params = new URLSearchParams(claimsSearch);
    params.set("claim", ref.id);
    return `/claims?${params}`;
  }
  if (ref.kind === "proposal") return `/proposals/${enc(ref.id)}`;
  if (ref.document_id) return `/documents/${enc(ref.document_id)}${ref.kind === "rule" ? `?rule=${enc(ref.id)}` : ""}`;
  return `/payers?payer=${enc(ref.payer_id ?? "")}`;
}

const escape = (s: string) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

// The model's text is only ever shown as text: list lines, **bold**, and the ids the server says exist as links.
export function AnswerText({ text, links, onFollow }: { text: string; links: Ref[]; onFollow: () => void }) {
  const byName = new Map(links.flatMap((r) => [[r.id, r], [r.label, r]] as const));
  const names = [...byName.keys()].sort((a, b) => b.length - a.length).map(escape);
  const pattern = new RegExp(`\\*\\*${names.length ? `|(?<![\\w-])(?:${names.join("|")})(?![\\w-])` : ""}`, "g");

  // The line's number is the key: an answer never changes.
  const blocks: { list: boolean; lines: string[] }[] = [];
  for (const line of text.split("\n")) {
    const item = /^\s*[-•]\s+/.exec(line);
    const last = blocks[blocks.length - 1];
    if (!line.trim()) blocks.push({ list: false, lines: [] });
    else if (item && last?.list) last.lines.push(line.slice(item[0].length));
    else blocks.push({ list: !!item, lines: [line.slice(item?.[0].length ?? 0)] });
  }

  const inline = (line: string): ReactNode[] => {
    const out: ReactNode[] = [];
    let at = 0;
    let bold = false;
    const add = (node: ReactNode) => node && out.push(bold ? <strong key={out.length}>{node}</strong> : <span key={out.length}>{node}</span>);
    for (const m of line.matchAll(pattern)) {
      add(line.slice(at, m.index));
      at = m.index + m[0].length;
      const ref = byName.get(m[0]);
      if (ref) add(<RefLink to={ref} onFollow={onFollow}>{m[0]}</RefLink>);
      else bold = !bold;
    }
    add(line.slice(at));
    return out;
  };

  return (
    <>
      {blocks.filter((b) => b.lines.length > 0).map((b, i) =>
        b.list
          ? <ul key={i}>{b.lines.map((line, j) => <li key={j}>{inline(line)}</li>)}</ul>
          : <p key={i}>{inline(b.lines[0]!)}</p>,
      )}
    </>
  );
}
