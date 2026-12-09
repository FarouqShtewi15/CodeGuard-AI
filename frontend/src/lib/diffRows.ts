import type { DiffBlock } from "@/api/types";

export type RowKind = "equal" | "add" | "del" | "mod";

export interface SplitRow {
  kind: RowKind;
  oldNo: number | null;
  newNo: number | null;
  oldText: string | null;
  newText: string | null;
  oldMarks?: number[][];
  newMarks?: number[][];
}

export interface UnifiedRow {
  kind: "equal" | "add" | "del";
  oldNo: number | null;
  newNo: number | null;
  text: string;
  marks?: number[][];
}

export interface Fold {
  kind: "fold";
  /** index of the first hidden row in the source row array (inclusive) */
  from: number;
  /** index after the last hidden row (exclusive) */
  to: number;
  count: number;
}

/** Split text into lines the same way the backend does (CRLF-safe, no phantom trailing line). */
export function splitLines(text: string | null | undefined): string[] {
  if (!text) return [];
  const lines = text.replace(/\r\n?/g, "\n").split("\n");
  if (lines.length && lines[lines.length - 1] === "") lines.pop();
  return lines;
}

export function buildSplitRows(blocks: DiffBlock[], before: string[], after: string[]): SplitRow[] {
  const rows: SplitRow[] = [];
  for (const b of blocks) {
    if (b.op === "equal") {
      for (let k = 0; k < b.a1 - b.a0; k++) {
        rows.push({ kind: "equal", oldNo: b.a0 + k + 1, newNo: b.b0 + k + 1, oldText: before[b.a0 + k] ?? "", newText: after[b.b0 + k] ?? "" });
      }
    } else if (b.op === "delete") {
      for (let i = b.a0; i < b.a1; i++) rows.push({ kind: "del", oldNo: i + 1, newNo: null, oldText: before[i] ?? "", newText: null });
    } else if (b.op === "insert") {
      for (let j = b.b0; j < b.b1; j++) rows.push({ kind: "add", oldNo: null, newNo: j + 1, oldText: null, newText: after[j] ?? "" });
    } else {
      const na = b.a1 - b.a0;
      const nb = b.b1 - b.b0;
      const paired = Math.min(na, nb);
      for (let k = 0; k < paired; k++) {
        const marks = b.inline?.[k];
        rows.push({
          kind: "mod",
          oldNo: b.a0 + k + 1,
          newNo: b.b0 + k + 1,
          oldText: before[b.a0 + k] ?? "",
          newText: after[b.b0 + k] ?? "",
          oldMarks: marks?.a,
          newMarks: marks?.b,
        });
      }
      for (let i = b.a0 + paired; i < b.a1; i++) rows.push({ kind: "del", oldNo: i + 1, newNo: null, oldText: before[i] ?? "", newText: null });
      for (let j = b.b0 + paired; j < b.b1; j++) rows.push({ kind: "add", oldNo: null, newNo: j + 1, oldText: null, newText: after[j] ?? "" });
    }
  }
  return rows;
}

export function buildUnifiedRows(blocks: DiffBlock[], before: string[], after: string[]): UnifiedRow[] {
  const rows: UnifiedRow[] = [];
  for (const b of blocks) {
    if (b.op === "equal") {
      for (let k = 0; k < b.a1 - b.a0; k++) rows.push({ kind: "equal", oldNo: b.a0 + k + 1, newNo: b.b0 + k + 1, text: after[b.b0 + k] ?? "" });
    } else {
      const na = b.a1 - b.a0;
      const nb = b.b1 - b.b0;
      const paired = b.op === "replace" ? Math.min(na, nb) : 0;
      for (let i = 0; i < na; i++) {
        rows.push({ kind: "del", oldNo: b.a0 + i + 1, newNo: null, text: before[b.a0 + i] ?? "", marks: i < paired ? b.inline?.[i]?.a : undefined });
      }
      for (let j = 0; j < nb; j++) {
        rows.push({ kind: "add", oldNo: null, newNo: b.b0 + j + 1, text: after[b.b0 + j] ?? "", marks: j < paired ? b.inline?.[j]?.b : undefined });
      }
    }
  }
  return rows;
}

/**
 * Hide long runs of unchanged rows, keeping `context` rows around every change.
 * `expanded` holds the `from` index of folds the user opened.
 */
export function foldRows<T extends { kind: string }>(rows: T[], context = 3, expanded: ReadonlySet<number> = new Set()): (T | Fold)[] {
  const keep = new Array<boolean>(rows.length).fill(false);
  rows.forEach((r, i) => {
    if (r.kind !== "equal") {
      for (let k = Math.max(0, i - context); k <= Math.min(rows.length - 1, i + context); k++) keep[k] = true;
    }
  });
  const out: (T | Fold)[] = [];
  let i = 0;
  while (i < rows.length) {
    if (keep[i]) {
      out.push(rows[i]!);
      i++;
      continue;
    }
    let j = i;
    while (j < rows.length && !keep[j]) j++;
    // Folding fewer than 4 rows would hide less than the fold button itself costs.
    if (j - i <= 3 || expanded.has(i)) {
      for (let k = i; k < j; k++) out.push(rows[k]!);
    } else {
      out.push({ kind: "fold", from: i, to: j, count: j - i });
    }
    i = j;
  }
  return out;
}

export const isFold = (r: { kind: string }): r is Fold => r.kind === "fold";
