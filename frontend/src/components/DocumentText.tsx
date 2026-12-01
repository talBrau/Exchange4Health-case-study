import type { ReactNode } from "react";

// Renders a payer document (simple markdown: # headings, **bold**, paragraphs)
// and highlights each quote found in the raw text, as api.md says: exact match.

interface Block {
  level: number; // 0 = paragraph
  start: number; // offset of the content in `text`
  content: string;
}

// A heading is one line. A paragraph is a run of other non-empty lines.
function blocks(text: string): Block[] {
  const out: Block[] = [];
  let paragraph: Block | null = null;
  let start = 0;
  for (const line of text.split("\n")) {
    const heading = /^(#{1,3}) /.exec(line);
    if (heading) {
      out.push({ level: heading[1]!.length, start: start + heading[0].length, content: line.slice(heading[0].length) });
      paragraph = null;
    } else if (!line.trim()) {
      paragraph = null;
    } else if (paragraph) {
      paragraph.content += `\n${line}`;
    } else {
      paragraph = { level: 0, start, content: line };
      out.push(paragraph);
    }
    start += line.length + 1;
  }
  return out;
}

const clean = (s: string) => s.replaceAll("**", "").replaceAll("\n", " ");

const rangesOf = (text: string, quotes: string[]) => quotes
  .map((q) => ({ from: text.indexOf(q), to: text.indexOf(q) + q.length }))
  .filter((r) => r.from >= 0 && r.to > r.from);

function markedBlocks(text: string, quotes: string[]) {
  const ranges = rangesOf(text, quotes);
  return blocks(text).filter((b) => ranges.some((r) => r.from < b.start + b.content.length && b.start < r.to));
}

// Is there more than what `onlyMarked` shows?
export function hasMore(text: string, quotes: string[]) {
  const marked = markedBlocks(text, quotes).length;
  return marked > 0 && marked < blocks(text).length;
}

export function DocumentText({ text, quotes, onlyMarked }: { text: string; quotes: string[]; onlyMarked?: boolean }) {
  const ranges = rangesOf(text, quotes);

  return (
    <article className="doc" aria-label="Document text">
      {(onlyMarked && hasMore(text, quotes) ? markedBlocks(text, quotes) : blocks(text)).map((b) => {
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
