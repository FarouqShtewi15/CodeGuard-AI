import { Fragment, memo, useCallback, useEffect, useId, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { motion } from "motion/react";
import { ArrowDown, ArrowUp, Check, ChevronsDownUp, ChevronsUpDown, Columns2, Copy, FileCheck2, Rows3, ShieldAlert, WrapText } from "lucide-react";
import type { ChangeType, FileDetail, Finding, Rule } from "@/api/types";
import { useRules } from "@/api/hooks";
import { Badge, SeverityBadge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Segmented } from "@/components/ui/Tabs";
import { useI18n } from "@/i18n";
import { cn } from "@/lib/cn";
import {
  buildSplitRows, buildUnifiedRows, foldRows, isFold, splitLines, type Fold, type SplitRow, type UnifiedRow,
} from "@/lib/diffRows";
import { applyMarks, highlightLines, type Token } from "@/lib/highlight";
import { reviewUrl } from "@/lib/reviewNav";
import { SEV } from "@/lib/styles";
import { useElementWidth } from "@/lib/useMediaQuery";
import { CHANGE_TEXT, SEV_RANK, changeIcon, splitPath } from "./changeHelpers";
import { InlineText } from "./InlineText";
import { localMessage } from "@/lib/localMessage";

export type DiffMode = "split" | "unified";
export interface FocusTarget {
  line: number;
  side: "before" | "after";
  nonce: number;
}

interface Props {
  reviewId: string;
  file: FileDetail;
  findings: Finding[];
  mode: DiffMode;
  onModeChange: (m: DiffMode) => void;
  canSplit: boolean;
  wrap: boolean;
  onWrapChange: (w: boolean) => void;
  focus?: FocusTarget;
}

type AnyRow = SplitRow | UnifiedRow;
const ROW_CAP = 700;
const CONTEXT = 3;
const prefersReducedMotion = () => window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;

// -------------------------------------------------------------------- cell pieces

const WORD = { add: "rounded-[3px] bg-[var(--diff-add-word)]", del: "rounded-[3px] bg-[var(--diff-del-word)]" };

const Tokens = memo(function Tokens({ tokens, marks, markCls }: { tokens: Token[] | undefined; marks?: number[][]; markCls: string }) {
  if (!tokens || tokens.length === 0) return <>{"​"}</>;
  const list = marks && marks.length ? applyMarks(tokens, marks) : tokens;
  return (
    <>
      {list.map((tok, i) => (
        <span key={i} className={cn(tok.cls, "mark" in tok && (tok as Token & { mark: boolean }).mark ? markCls : undefined)}>
          {tok.text}
        </span>
      ))}
    </>
  );
});

const TONE_BG = {
  add: "bg-[var(--diff-add-bg)]",
  del: "bg-[var(--diff-del-bg)]",
  addG: "bg-[var(--diff-add-gutter)]",
  delG: "bg-[var(--diff-del-gutter)]",
};

function Gutter({ no, tone, children, className }: { no: number | null; tone?: "add" | "del"; children?: React.ReactNode; className?: string }) {
  return (
    <div
      className={cn(
        "relative flex select-none items-start justify-end gap-1 pe-2 ps-1 text-[11.5px] leading-[1.6] tabular text-fg-subtle",
        tone === "add" && TONE_BG.addG, tone === "del" && TONE_BG.delG, className,
      )}
    >
      {children}
      <span>{no ?? ""}</span>
    </div>
  );
}

function FindingMarker({ findings, open, onToggle, line }: { findings: Finding[]; open: boolean; onToggle: (line: number) => void; line: number }) {
  const { t } = useI18n();
  const top = findings.reduce((a, b) => (SEV_RANK[b.severity] > SEV_RANK[a.severity] ? b : a));
  const tone = SEV[top.severity];
  return (
    <button
      type="button"
      onClick={() => onToggle(line)}
      aria-expanded={open}
      aria-label={t("changes.diff.findings_here", { count: findings.length })}
      title={t("changes.diff.findings_here", { count: findings.length })}
      className={cn("grid size-4 place-items-center rounded-md transition-colors hover:brightness-125", tone.bg, tone.text, open && "ring-1 ring-current")}
    >
      <ShieldAlert className="size-3" />
    </button>
  );
}

interface RowProps {
  i: number;
  uid: string;
  wrap: boolean;
  flash: boolean;
  active: boolean;
  anchor: boolean;
  findings?: Finding[];
  findingsOpen: boolean;
  onToggle: (line: number) => void;
}

const codeCell = (wrap: boolean) => cn("code min-w-0 px-3", wrap ? "whitespace-pre-wrap [overflow-wrap:anywhere]" : "whitespace-pre");
const rowState = (flash: boolean, active: boolean) =>
  cn("scroll-mt-44 transition-[box-shadow,background-color] duration-700", flash && "bg-brand/25", active && "shadow-[inset_0_0_0_1px_var(--brand)]");

const SplitRowView = memo(function SplitRowView({
  row, oldTok, newTok, i, uid, wrap, flash, active, anchor, findings, findingsOpen, onToggle,
}: RowProps & { row: SplitRow; oldTok?: Token[]; newTok?: Token[] }) {
  const oldTone = row.kind === "del" || row.kind === "mod" ? "del" : undefined;
  const newTone = row.kind === "add" || row.kind === "mod" ? "add" : undefined;
  return (
    <div
      id={`${uid}-row-${i}`}
      data-anchor={anchor ? "" : undefined}
      className={cn("grid grid-cols-[var(--gw)_minmax(0,1fr)_var(--gw)_minmax(0,1fr)]", rowState(flash, active))}
    >
      <Gutter no={row.oldNo} tone={oldTone} />
      <div className={cn(codeCell(wrap), oldTone === "del" ? TONE_BG.del : row.oldText === null && "bg-fg/[0.035]")}>
        {row.oldText !== null && <Tokens tokens={oldTok} marks={row.oldMarks} markCls={WORD.del} />}
      </div>
      <Gutter no={row.newNo} tone={newTone} className="border-s border-line">
        {findings && row.newNo !== null && <FindingMarker findings={findings} open={findingsOpen} onToggle={onToggle} line={row.newNo} />}
      </Gutter>
      <div className={cn(codeCell(wrap), newTone === "add" ? TONE_BG.add : row.newText === null && "bg-fg/[0.035]")}>
        {row.newText !== null && <Tokens tokens={newTok} marks={row.newMarks} markCls={WORD.add} />}
      </div>
    </div>
  );
});

const UnifiedRowView = memo(function UnifiedRowView({
  row, tokens, i, uid, wrap, flash, active, anchor, findings, findingsOpen, onToggle,
}: RowProps & { row: UnifiedRow; tokens?: Token[] }) {
  const tone = row.kind === "add" ? "add" : row.kind === "del" ? "del" : undefined;
  return (
    <div
      id={`${uid}-row-${i}`}
      data-anchor={anchor ? "" : undefined}
      className={cn("grid grid-cols-[var(--gw)_var(--gw)_1.25rem_minmax(0,1fr)]", tone && TONE_BG[tone], rowState(flash, active))}
    >
      <Gutter no={row.oldNo} tone={tone} />
      <Gutter no={row.newNo} tone={tone}>
        {findings && row.newNo !== null && <FindingMarker findings={findings} open={findingsOpen} onToggle={onToggle} line={row.newNo} />}
      </Gutter>
      <div className={cn("select-none text-center text-[12px] leading-[1.6]", tone === "add" ? "text-add" : tone === "del" ? "text-del" : "text-transparent")} aria-hidden>
        {tone === "add" ? "+" : tone === "del" ? "−" : " "}
      </div>
      <div className={codeCell(wrap)}>
        <Tokens tokens={tokens} marks={row.marks} markCls={row.kind === "del" ? WORD.del : WORD.add} />
      </div>
    </div>
  );
});

function FoldRow({ fold, onExpand, width }: { fold: Fold; onExpand: (from: number) => void; width: number }) {
  const { t } = useI18n();
  return (
    <button
      type="button"
      onClick={() => onExpand(fold.from)}
      style={{ width: width || "100%" }}
      className="sticky left-0 flex items-center gap-2 border-y border-line bg-[var(--diff-hunk-bg)] px-4 py-1.5 text-start font-sans text-[12px] text-fg-muted transition-colors hover:bg-brand/12 hover:text-fg"
    >
      <ChevronsUpDown className="size-3.5" aria-hidden />
      {t("changes.diff.unchanged_lines", { count: fold.count })}
    </button>
  );
}

function AnnotationRow({ findings, reviewId, width, rules }: { findings: Finding[]; reviewId: string; width: number; rules: Map<string, Rule> }) {
  const { t, lang, dir } = useI18n();
  return (
    <div
      dir={dir}
      style={{ width: width || "100%" }}
      className="sticky left-0 flex flex-col gap-2 whitespace-normal border-y border-line bg-surface-2/95 px-4 py-3 font-sans text-[13px] leading-relaxed"
    >
      {findings.map((f) => {
        const rule = rules.get(f.rule_id);
        const title = (lang === "ar" ? rule?.title_ar : rule?.title) ?? f.title;
        const tone = SEV[f.severity];
        return (
          <div key={f.id} className={cn("rounded-xl border-s-[3px] bg-bg/40 py-2.5 pe-3 ps-3.5", f.triage === "dismissed" && "opacity-60")} style={{ borderInlineStartColor: tone.css }}>
            <div className="flex flex-wrap items-center gap-x-2 gap-y-1">
              <SeverityBadge severity={f.severity} size="sm" />
              <span className="font-medium text-fg">{title}</span>
              <span className="font-mono text-[11px] text-fg-subtle" dir="ltr">{f.rule_id}</span>
              {f.cwe && <span className="font-mono text-[11px] text-fg-subtle" dir="ltr">{f.cwe}</span>}
              {f.triage !== "open" && <Badge tone={{ text: "text-fg-muted", bg: "bg-fg/6", border: "border-line-strong", dot: "bg-fg-subtle", css: "var(--fg-muted)" }} size="sm">{t(f.triage === "dismissed" ? "changes.diff.dismissed" : "changes.diff.acknowledged")}</Badge>}
              <Link to={reviewUrl(reviewId, { tab: "findings", finding: f.id })} className="ms-auto shrink-0 text-[12px] font-medium text-brand hover:underline">
                {t("changes.diff.view_finding")}
              </Link>
            </div>
            <p className="mt-1 text-fg-muted"><InlineText text={localMessage(lang, f.message, f.message_ar)} /></p>
          </div>
        );
      })}
    </div>
  );
}

// ------------------------------------------------------------------------ main

export function DiffViewer({ reviewId, file, findings, mode, onModeChange, canSplit, wrap, onWrapChange, focus }: Props) {
  const { t, fmt } = useI18n();
  const uid = useId().replace(/:/g, "");
  const { data: ruleList } = useRules();
  const rules = useMemo(() => new Map((ruleList ?? []).map((r) => [r.id, r])), [ruleList]);
  const [setScrollEl, viewW] = useElementWidth<HTMLDivElement>();

  const identical = file.change_type === "unchanged" || file.diff.hunks === 0;
  const [forceView, setForceView] = useState(false);
  const [showAllLines, setShowAllLines] = useState(false);
  const [expanded, setExpanded] = useState<ReadonlySet<number>>(new Set());
  const [limit, setLimit] = useState(ROW_CAP);
  const [flashRow, setFlashRow] = useState(-1);
  const [active, setActive] = useState(-1);
  const activeRef = useRef(-1);
  const [target, setTarget] = useState<{ row: number; flash: boolean; nonce: number; instant?: boolean } | null>(null);
  const firstFocus = useRef(true);
  const [copied, setCopied] = useState(false);

  // Whole-file additions / deletions have nothing to put side by side.
  const effMode: DiffMode = file.change_type === "added" || file.change_type === "deleted" || !canSplit ? "unified" : mode;

  const before = useMemo(() => splitLines(file.before), [file.before]);
  const after = useMemo(() => splitLines(file.after), [file.after]);
  const beforeTok = useMemo(() => highlightLines(file.before ?? ""), [file.before]);
  const afterTok = useMemo(() => highlightLines(file.after ?? ""), [file.after]);

  const rows: AnyRow[] = useMemo(
    () => (effMode === "split" ? buildSplitRows(file.diff.blocks, before, after) : buildUnifiedRows(file.diff.blocks, before, after)),
    [effMode, file.diff.blocks, before, after],
  );

  const byLine = useMemo(() => {
    const m = new Map<number, Finding[]>();
    for (const f of findings) m.set(f.line, [...(m.get(f.line) ?? []), f]);
    return m;
  }, [findings]);

  // findings are fetched separately: open the annotations of the important ones once they arrive
  const [openLines, setOpenLines] = useState<ReadonlySet<number>>(new Set());
  const initialised = useRef(false);
  useEffect(() => {
    if (initialised.current || findings.length === 0) return;
    initialised.current = true;
    const min = findings.length <= 10 ? SEV_RANK.medium : SEV_RANK.high;
    setOpenLines(new Set(findings.filter((f) => SEV_RANK[f.severity] >= min).map((f) => f.line)));
  }, [findings]);
  const toggleLine = useCallback(
    (line: number) =>
      setOpenLines((s) => {
        const n = new Set(s);
        if (n.has(line)) n.delete(line);
        else n.add(line);
        return n;
      }),
    [],
  );

  const focusRow = useMemo(() => {
    if (!focus) return -1;
    return rows.findIndex((r) => (focus.side === "before" ? r.oldNo : r.newNo) === focus.line);
  }, [rows, focus]);

  const showEverything = showAllLines || (identical && forceView);
  const items = useMemo(() => {
    if (showEverything) return rows.map((r, i) => ({ kind: r.kind as string, i }));
    const input = rows.map((r, i) => ({
      kind: r.kind !== "equal" || i === focusRow || (r.newNo !== null && byLine.has(r.newNo)) ? "x" : "equal",
      i,
    }));
    return foldRows(input, CONTEXT, expanded);
  }, [rows, showEverything, focusRow, byLine, expanded]);

  const hasFolds = useMemo(() => items.some(isFold), [items]);
  const visible = useMemo(() => {
    let n = 0;
    const out: typeof items = [];
    for (const it of items) {
      if (!isFold(it)) {
        if (n >= limit) break;
        n++;
      }
      out.push(it);
    }
    return out;
  }, [items, limit]);
  const hiddenCount = useMemo(() => items.reduce((a, it) => a + (isFold(it) ? 0 : 1), 0) - visible.reduce((a, it) => a + (isFold(it) ? 0 : 1), 0), [items, visible]);

  const anchors = useMemo(() => {
    const a: number[] = [];
    rows.forEach((r, i) => {
      if (r.kind !== "equal" && (i === 0 || rows[i - 1]!.kind === "equal")) a.push(i);
    });
    return a;
  }, [rows]);
  const anchorSet = useMemo(() => new Set(anchors), [anchors]);

  // ---- scrolling: make sure the row exists (expand folds / raise the render cap), then scroll + flash
  useEffect(() => {
    if (!target) return;
    const pos = items.findIndex((x) => !isFold(x) && x.i === target.row);
    if (pos < 0) {
      const fold = items.find((x): x is Fold => isFold(x) && target.row >= x.from && target.row < x.to);
      if (fold) setExpanded((prev) => new Set(prev).add(fold.from));
      return;
    }
    let n = 0;
    for (const x of items) {
      if (!isFold(x)) n++;
      if (!isFold(x) && x.i === target.row) break;
    }
    if (n > limit) {
      setLimit(n + 200);
      return;
    }
    const el = document.getElementById(`${uid}-row-${target.row}`);
    if (!el) return;
    el.scrollIntoView({ block: "center", behavior: target.instant || prefersReducedMotion() ? "auto" : "smooth" });
    if (target.flash) {
      setFlashRow(target.row);
      window.setTimeout(() => setFlashRow((r) => (r === target.row ? -1 : r)), 1800);
    }
    setTarget(null);
  }, [target, items, limit, uid]);

  useEffect(() => {
    if (focus && focusRow >= 0) {
      // A deep link on first load must land exactly (layout is still settling); later jumps animate.
      setTarget({ row: focusRow, flash: true, nonce: focus.nonce, instant: firstFocus.current });
      firstFocus.current = false;
    }
  }, [focus, focusRow]);

  const go = useCallback(
    (delta: number) => {
      const len = anchors.length;
      if (!len) return;
      const cur = activeRef.current;
      const next = cur < 0 ? (delta > 0 ? 0 : len - 1) : (cur + delta + len) % len;
      activeRef.current = next;
      setActive(next);
      setTarget({ row: anchors[next]!, flash: false, nonce: Date.now() });
    },
    [anchors],
  );

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.ctrlKey || e.metaKey) return;
      const el = e.target as HTMLElement | null;
      if (el?.closest("input,textarea,select,[contenteditable='true'],[role='dialog']")) return;
      if (e.altKey && (e.key === "ArrowDown" || e.key === "ArrowUp")) {
        e.preventDefault();
        go(e.key === "ArrowDown" ? 1 : -1);
      } else if (!e.altKey && (e.key === "j" || e.key === "n")) go(1);
      else if (!e.altKey && (e.key === "k" || e.key === "p")) go(-1);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [go]);

  const onExpand = useCallback((from: number) => setExpanded((prev) => new Set(prev).add(from)), []);

  const copyPath = async () => {
    try {
      await navigator.clipboard.writeText(file.path);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    } catch {
      /* clipboard unavailable */
    }
  };

  // ---- geometry: gutters and code columns are sized in `ch` so rows line up without measuring text
  const maxNo = Math.max(before.length, after.length, 1);
  const digits = String(maxNo).length;
  const longest = useMemo(() => {
    let m = 40;
    for (const l of before) if (l.length > m) m = l.length;
    for (const l of after) if (l.length > m) m = l.length;
    return Math.min(m, 220);
  }, [before, after]);
  const gw = `calc(${Math.max(digits, 2)}ch + 1.9rem)`;
  const cw = `calc(${longest}ch + 1.5rem)`;
  const naturalWidth = effMode === "split" ? `calc(2 * ${gw} + 2 * ${cw})` : `calc(2 * ${gw} + 1.25rem + ${cw})`;

  const { dir: fileDir, name: fileName } = splitPath(file.path);
  const ChangeIcon = changeIcon(file.change_type as ChangeType);
  const empty = before.length === 0 && after.length === 0;

  const header = (
    <div className="sticky top-[var(--review-sticky-top,4rem)] z-20 flex flex-wrap items-center gap-x-3 gap-y-2 rounded-t-2xl border-b border-line bg-surface/[0.97] px-4 py-2.5 backdrop-blur-xl">
      <ChangeIcon className={cn("size-4 shrink-0", CHANGE_TEXT[file.change_type as ChangeType])} aria-hidden />
      <div className="min-w-0 flex-1 basis-48 truncate font-mono text-[13px]" dir="ltr" title={file.path}>
        <span className="text-fg-subtle">{fileDir}</span>
        <span className="font-semibold text-fg">{fileName}</span>
      </div>
      <Badge tone={{ text: CHANGE_TEXT[file.change_type as ChangeType], bg: "bg-fg/6", border: "border-line-strong", dot: "bg-fg-subtle", css: "var(--fg-muted)" }} size="sm">
        {t(`change.${file.change_type}`)}
      </Badge>
      <span className="flex items-center gap-2 text-xs font-medium tabular" dir="ltr">
        <span className="text-add">+{fmt.number(file.lines_added)}</span>
        <span className="text-del">−{fmt.number(file.lines_removed)}</span>
      </span>
      <div className="flex items-center gap-1.5">
        <Button variant="ghost" size="icon-sm" onClick={copyPath} aria-label={t("changes.diff.copy_path")} title={t("changes.diff.copy_path")}>
          {copied ? <Check className="size-4 text-ok" /> : <Copy className="size-4" />}
        </Button>
        {hasFolds && (
          <Button variant="ghost" size="icon-sm" onClick={() => setShowAllLines(true)} aria-label={t("changes.diff.expand_all")} title={t("changes.diff.expand_all")}>
            <ChevronsUpDown className="size-4" />
          </Button>
        )}
        {showAllLines && !identical && (
          <Button variant="ghost" size="icon-sm" onClick={() => { setShowAllLines(false); setExpanded(new Set()); }} aria-label={t("changes.diff.collapse_all")} title={t("changes.diff.collapse_all")}>
            <ChevronsDownUp className="size-4" />
          </Button>
        )}
        <Button
          variant={wrap ? "secondary" : "ghost"} size="icon-sm" onClick={() => onWrapChange(!wrap)} aria-pressed={wrap}
          aria-label={t("changes.diff.wrap")} title={t("changes.diff.wrap")}
        >
          <WrapText className="size-4" />
        </Button>
        {canSplit && file.change_type !== "added" && file.change_type !== "deleted" && (
          <Segmented
            size="sm" ariaLabel={t("changes.diff.view_mode")} value={mode} onChange={onModeChange}
            items={[
              { value: "unified", label: <span className="hidden sm:inline">{t("changes.diff.unified")}</span>, icon: <Rows3 className="size-3.5" /> },
              { value: "split", label: <span className="hidden sm:inline">{t("changes.diff.split")}</span>, icon: <Columns2 className="size-3.5" /> },
            ]}
          />
        )}
      </div>
    </div>
  );

  if (identical && !forceView) {
    return (
      <div className="card">
        {header}
        <div className="flex flex-col items-center gap-3 px-6 py-14 text-center">
          <div className="grid size-12 place-items-center rounded-2xl border border-line bg-surface-2 text-ok"><FileCheck2 className="size-6" /></div>
          <h3 className="font-display text-lg font-semibold">{t("changes.diff.identical.title")}</h3>
          <p className="max-w-md text-sm text-fg-muted">{t("changes.diff.identical.body")}</p>
          {!empty && <Button variant="secondary" onClick={() => setForceView(true)}>{t("changes.diff.view_anyway")}</Button>}
        </div>
      </div>
    );
  }

  return (
    <>
      <div className="card">
        {header}
        {empty ? (
          <p className="px-6 py-12 text-center text-sm text-fg-muted">{t("changes.diff.empty")}</p>
        ) : (
          <div ref={setScrollEl} className="overflow-x-auto rounded-b-2xl" dir="ltr">
            <div
              className="code py-1"
              style={{ "--gw": gw, "--cw": cw, width: wrap ? "100%" : `max(100%, ${naturalWidth})` } as React.CSSProperties}
            >
              {visible.map((it) => {
                if (isFold(it)) return <FoldRow key={`f-${it.from}`} fold={it} onExpand={onExpand} width={viewW} />;
                const i = it.i;
                const row = rows[i]!;
                const fl = row.newNo !== null ? byLine.get(row.newNo) : undefined;
                const open = row.newNo !== null && openLines.has(row.newNo);
                const common: RowProps = {
                  i, uid, wrap, flash: flashRow === i, active: active >= 0 && anchors[active] === i, anchor: anchorSet.has(i),
                  findings: fl, findingsOpen: open, onToggle: toggleLine,
                };
                return (
                  <Fragment key={`r-${i}`}>
                    {effMode === "split" ? (
                      <SplitRowView
                        {...common} row={row as SplitRow}
                        oldTok={(row as SplitRow).oldNo ? beforeTok[(row as SplitRow).oldNo! - 1] : undefined}
                        newTok={(row as SplitRow).newNo ? afterTok[(row as SplitRow).newNo! - 1] : undefined}
                      />
                    ) : (
                      <UnifiedRowView
                        {...common} row={row as UnifiedRow}
                        tokens={row.kind === "del" ? beforeTok[row.oldNo! - 1] : afterTok[row.newNo! - 1]}
                      />
                    )}
                    {open && fl && <AnnotationRow findings={fl} reviewId={reviewId} width={viewW} rules={rules} />}
                  </Fragment>
                );
              })}
              {hiddenCount > 0 && (
                <button
                  type="button" onClick={() => setLimit((l) => l + ROW_CAP)} style={{ width: viewW || "100%" }}
                  className="sticky left-0 border-t border-line bg-surface-2/80 px-4 py-3 text-center font-sans text-[13px] font-medium text-brand hover:bg-brand/10"
                >
                  {t("changes.diff.show_more", { count: hiddenCount })}
                </button>
              )}
            </div>
          </div>
        )}
      </div>

      {anchors.length > 0 && !empty && (
        <motion.div
          initial={false} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.4, duration: 0.3 }}
          className="no-print pointer-events-none fixed inset-x-0 bottom-5 z-30 flex justify-center px-4"
        >
          <div className="glass pointer-events-auto flex items-center gap-1 rounded-full p-1 ps-4 text-[13px]" role="group" aria-label={t("changes.nav.label")}>
            <span className="tabular me-2 font-medium text-fg-muted">
              {active >= 0 ? t("changes.nav.counter", { current: active + 1, total: anchors.length }) : t("changes.nav.total", { count: anchors.length })}
            </span>
            <Button variant="ghost" size="icon-sm" onClick={() => go(-1)} aria-label={t("changes.nav.prev")} title={`${t("changes.nav.prev")} (K)`}><ArrowUp className="size-4" /></Button>
            <Button variant="ghost" size="icon-sm" onClick={() => go(1)} aria-label={t("changes.nav.next")} title={`${t("changes.nav.next")} (J)`}><ArrowDown className="size-4" /></Button>
          </div>
        </motion.div>
      )}
    </>
  );
}
