import { describe, expect, it } from "vitest";
import type { DiffBlock } from "@/api/types";
import { buildSplitRows, buildUnifiedRows, foldRows, isFold, splitLines } from "./diffRows";
import { applyMarks, highlightLines } from "./highlight";
import { loadLanguage, translate } from "@/i18n";

const blocks: DiffBlock[] = [
  { op: "equal", a0: 0, a1: 2, b0: 0, b1: 2, inline: null },
  { op: "replace", a0: 2, a1: 4, b0: 2, b1: 5, inline: [{ a: [[4, 5]], b: [[4, 5]] }, { a: [], b: [] }] },
  { op: "equal", a0: 4, a1: 5, b0: 5, b1: 6, inline: null },
];
const before = ["a", "b", "x = 1", "y", "z"];
const after = ["a", "b", "x = 2", "y2", "new", "z"];

describe("splitLines", () => {
  it("handles CRLF and the trailing newline", () => {
    expect(splitLines("a\r\nb\r\n")).toEqual(["a", "b"]);
    expect(splitLines("")).toEqual([]);
    expect(splitLines(null)).toEqual([]);
  });
});

describe("buildSplitRows", () => {
  it("pairs replaced lines and appends the surplus as additions", () => {
    const rows = buildSplitRows(blocks, before, after);
    expect(rows.map((r) => r.kind)).toEqual(["equal", "equal", "mod", "mod", "add", "equal"]);
    expect(rows[2]).toMatchObject({ oldNo: 3, newNo: 3, oldText: "x = 1", newText: "x = 2", oldMarks: [[4, 5]] });
    expect(rows[4]).toMatchObject({ oldNo: null, newNo: 5, newText: "new" });
    expect(rows[5]).toMatchObject({ oldNo: 5, newNo: 6 });
  });
});

describe("buildUnifiedRows", () => {
  it("emits deletions before additions", () => {
    const rows = buildUnifiedRows(blocks, before, after);
    expect(rows.map((r) => r.kind)).toEqual(["equal", "equal", "del", "del", "add", "add", "add", "equal"]);
    expect(rows[2]).toMatchObject({ oldNo: 3, text: "x = 1", marks: [[4, 5]] });
  });
});

describe("foldRows", () => {
  const long = Array.from({ length: 30 }, (_, i) => ({ kind: i === 15 ? "add" : "equal", n: i }));
  it("keeps context around changes and folds the rest", () => {
    const out = foldRows(long, 3);
    const folds = out.filter(isFold);
    expect(folds).toHaveLength(2);
    expect(folds[0]).toMatchObject({ from: 0, to: 12, count: 12 });
    expect(out.filter((r) => !isFold(r))).toHaveLength(7);
  });
  it("expands a fold on request and never folds tiny runs", () => {
    expect(foldRows(long, 3, new Set([0])).filter(isFold)).toHaveLength(1);
    const small = [{ kind: "equal" }, { kind: "add" }, { kind: "equal" }];
    expect(foldRows(small, 0).some(isFold)).toBe(false);
  });
});

describe("highlight", () => {
  it("splits multi-line strings across lines and keeps text intact", () => {
    const code = 'def f():\n    """doc\n    more"""\n    return 1\n';
    const lines = highlightLines(code);
    expect(lines.map((l) => l.map((t) => t.text).join(""))).toEqual(["def f():", '    """doc', '    more"""', "    return 1", ""]);
    expect(lines[0]!.some((t) => t.cls.includes("tok-keyword") && t.text === "def")).toBe(true);
    expect(lines[1]!.some((t) => t.cls.includes("tok-string"))).toBe(true);
    expect(lines[2]!.some((t) => t.cls.includes("tok-string"))).toBe(true);
  });
  it("overlays intra-line marks on tokens", () => {
    const toks = highlightLines("x = compute(1, 2)")[0]!;
    const out = applyMarks(toks, [[15, 16]]);
    expect(out.map((t) => t.text).join("")).toBe("x = compute(1, 2)");
    expect(out.filter((t) => t.mark).map((t) => t.text).join("")).toBe("2");
  });
});

describe("translate", () => {
  it("interpolates and picks plural forms", async () => {
    expect(translate("en", "unit.files", { count: 1 })).toBe("1 file");
    expect(translate("en", "unit.files", { count: 3 })).toBe("3 files");
    await loadLanguage("ar");
    expect(translate("ar", "unit.files", { count: 1 })).toBe("ملف واحد");
    expect(translate("ar", "unit.files", { count: 2 })).toBe("ملفان");
    expect(translate("ar", "unit.files", { count: 5 })).toBe("5 ملفات");
    expect(translate("ar", "unit.files", { count: 12 })).toBe("12 ملفًا");
    expect(translate("en", "does.not.exist")).toBe("does.not.exist");
  });
});
