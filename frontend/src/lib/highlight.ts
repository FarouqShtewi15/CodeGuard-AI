import { parser } from "@lezer/python";
import { classHighlighter, highlightTree } from "@lezer/highlight";

/** One styled slice of a source line. */
export interface Token {
  text: string;
  cls: string;
}

const CACHE = new Map<string, Token[][]>();
const CACHE_LIMIT = 40;

/**
 * Syntax-highlight Python source into per-line token arrays.
 *
 * The whole file is parsed once (so multi-line strings and docstrings colour correctly) and then split
 * on newlines — which is what a line-oriented diff view needs.
 */
export function highlightLines(code: string): Token[][] {
  const hit = CACHE.get(code);
  if (hit) return hit;

  const ranges: { from: number; to: number; cls: string }[] = [];
  try {
    const tree = parser.parse(code);
    highlightTree(tree, classHighlighter, (from, to, cls) => ranges.push({ from, to, cls }));
  } catch {
    /* unparsable input falls through as plain text */
  }
  ranges.sort((a, b) => a.from - b.from);

  const lines: Token[][] = [[]];
  const push = (text: string, cls: string) => {
    if (!text) return;
    const parts = text.split("\n");
    parts.forEach((part, i) => {
      if (i > 0) lines.push([]);
      if (part) lines[lines.length - 1]!.push({ text: part, cls });
    });
  };

  let pos = 0;
  for (const r of ranges) {
    if (r.from < pos) continue; // overlapping highlight — keep the first
    if (r.from > pos) push(code.slice(pos, r.from), "");
    push(code.slice(r.from, r.to), r.cls);
    pos = r.to;
  }
  if (pos < code.length) push(code.slice(pos), "");

  if (CACHE.size >= CACHE_LIMIT) CACHE.delete(CACHE.keys().next().value as string);
  CACHE.set(code, lines);
  return lines;
}

/** Overlay changed character ranges (intra-line diff) on top of syntax tokens. */
export function applyMarks(tokens: Token[], marks: number[][] | undefined): (Token & { mark: boolean })[] {
  if (!marks || marks.length === 0) return tokens.map((t) => ({ ...t, mark: false }));
  const out: (Token & { mark: boolean })[] = [];
  let offset = 0;
  for (const tok of tokens) {
    const start = offset;
    const end = offset + tok.text.length;
    offset = end;
    let cursor = start;
    for (const [ms, me] of marks) {
      if (me! <= cursor || ms! >= end) continue;
      const s = Math.max(ms!, cursor);
      const e = Math.min(me!, end);
      if (s > cursor) out.push({ text: tok.text.slice(cursor - start, s - start), cls: tok.cls, mark: false });
      out.push({ text: tok.text.slice(s - start, e - start), cls: tok.cls, mark: true });
      cursor = e;
    }
    if (cursor < end) out.push({ text: tok.text.slice(cursor - start), cls: tok.cls, mark: false });
  }
  return out;
}
