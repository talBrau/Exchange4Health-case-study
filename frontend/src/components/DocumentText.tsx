import type { ReactNode } from "react";

// Renders a payer document (simple markdown: # headings, **bold**, paragraphs)
// and highlights each quote found in the raw text, as api.md says: exact match.

interface Block {
  level: number; // 0 = paragraph
  start: number; // offset of the content in `text`
  content: string;
}

function blocks(text: string): Block[] {
  return Array.from(text.matchAll(/[^\n]+(?:\n[^\n]+)*/g), (m) => {
    const heading = /^(#{1,3}) /.exec(m[0]);
    const skip = heading ? heading[0].length : 0;
    return { level: heading ? heading[1]!.length : 0, start: m.index + skip, content: m[0].slice(skip) };
  });
}

const clean = (s: string) => s.replaceAll("**", "").replaceAll("\n", " ");

export function DocumentText({ text, quotes }: { text: string; quotes: string[] }) {
  const ranges = quotes
    .map((q) => ({ from: text.indexOf(q), to: text.indexOf(q) + q.length }))
    .filter((r) => r.from >= 0);

  return (
    <article className="doc" aria-label="Document text">
      {blocks(text).map((b) => {
        const end = b.start + b.content.length;
        // Cut the block where a highlight starts or ends.
        const cuts = [b.start, end, ...ranges.flatMap((r) => [r.from, r.to])]
          .filter((n) => n >= b.start && n <= end)
          .sort((x, y) => x - y);
        const parts: ReactNode[] = [];
        for (let i = 0; i < cuts.length - 1; i++) {
          const from = cuts[i]!;
          const to = cuts[i + 1]!;
          if (from === to) continue;
          const piece = clean(text.slice(from, to));
          const marked = ranges.some((r) => r.from <= from && to <= r.to);
          parts.push(marked ? <mark key={from}>{piece}</mark> : piece);
        }
        const Tag = b.level === 1 ? "h1" : b.level > 1 ? "h2" : "p";
        return <Tag key={b.start}>{parts}</Tag>;
      })}
    </article>
  );
}
