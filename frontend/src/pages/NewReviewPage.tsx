import { Suspense, lazy, useCallback, useEffect, useMemo, useRef, useState, type DragEvent } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";
import { AnimatePresence, motion } from "motion/react";
import { Check, FilePlus2, FileUp, FolderUp, FlaskConical, GitBranch, GitCommitHorizontal, Loader2, Plus, RotateCcw, ScanSearch, TextCursorInput, Trash2, UploadCloud, X } from "lucide-react";
import { api } from "@/api/client";
import { useConfig, useCreateReview, useGitReview } from "@/api/hooks";
import { GIT_WORKING, type SampleSummary } from "@/api/types";
import { PageHeader } from "@/components/layout/PageHeader";
import { DemoScenarios } from "@/components/DemoScenarios";
import { GitImport, type GitSelection } from "@/components/GitImport";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card } from "@/components/ui/Card";
import { Chip, Input, Label, Textarea } from "@/components/ui/Field";
import { Kbd, Skeleton, errorMessage } from "@/components/ui/Feedback";
import { Tabs } from "@/components/ui/Tabs";
import { useToast } from "@/components/ui/Toast";
import { useI18n } from "@/i18n";
import { cn } from "@/lib/cn";
import { readDataTransfer, readFileList, type UploadedFile } from "@/lib/uploads";
import { BRAND, NEUTRAL, RISK, SEV, type Tone } from "@/lib/styles";

const CodeEditor = lazy(() => import("@/components/CodeEditor"));

// ------------------------------------------------------------------------- model
interface Pair {
  id: string;
  path: string;
  before: string;
  after: string;
  hasBefore: boolean;
  hasAfter: boolean;
}
type PairStatus = "added" | "deleted" | "modified" | "unchanged" | "empty";

const DRAFT_KEY = "cg.draft.v1";
const TAB_KEY = "cg.new.tab";
type NewTab = "editor" | "upload" | "demo" | "git";
let seq = 0;
const newId = () => `f${Date.now().toString(36)}${(seq++).toString(36)}`;
const blankPair = (path = "example.py"): Pair => ({ id: newId(), path, before: "", after: "", hasBefore: true, hasAfter: true });

const statusOf = (p: Pair): PairStatus => {
  if (!p.hasBefore && !p.hasAfter) return "empty";
  if (!p.hasBefore) return p.after.trim() ? "added" : "empty";
  if (!p.hasAfter) return p.before.trim() ? "deleted" : "empty";
  if (!p.before.trim() && !p.after.trim()) return "empty";
  return p.before === p.after ? "unchanged" : "modified";
};

const STATUS_TONE: Record<PairStatus, Tone> = { added: RISK.low, deleted: SEV.critical, modified: SEV.medium, unchanged: NEUTRAL, empty: NEUTRAL };
const lineCount = (s: string) => (s ? s.replace(/\r\n?/g, "\n").replace(/\n$/, "").split("\n").length : 0);

/** An "Edit & re-run" draft remembers which review it started from, so the comparison survives leaving the page. */
type Previous = { id: string; title: string };
type Draft = { title: string; description: string; files: Pair[]; previous?: Previous | null };

function loadDraft(): Draft | null {
  try {
    const raw = localStorage.getItem(DRAFT_KEY);
    if (!raw) return null;
    const d = JSON.parse(raw);
    if (!Array.isArray(d.files) || d.files.length === 0) return null;
    const meaningful = d.files.some((f: Pair) => (f.before ?? "").trim() || (f.after ?? "").trim());
    if (!meaningful) return null;
    const p = d.previous;
    return { ...d, previous: p && typeof p.id === "string" && typeof p.title === "string" ? { id: p.id, title: p.title } : null };
  } catch {
    return null;
  }
}

// ---------------------------------------------------------------------- dropzone
function DropZone({
  side, count, onFiles, maxBytes,
}: { side: "before" | "after"; count: number; onFiles: (side: "before" | "after", files: UploadedFile[], skipped: number) => void; maxBytes: number }) {
  const { t } = useI18n();
  const [over, setOver] = useState(false);
  const [busy, setBusy] = useState(false);
  const filesInput = useRef<HTMLInputElement>(null);
  const dirInput = useRef<HTMLInputElement>(null);

  const handle = async (task: Promise<{ files: UploadedFile[]; skipped: number }>) => {
    setBusy(true);
    try {
      const r = await task;
      onFiles(side, r.files, r.skipped);
    } finally {
      setBusy(false);
    }
  };
  const onDrop = (e: DragEvent) => {
    e.preventDefault();
    setOver(false);
    void handle(readDataTransfer(e.dataTransfer, maxBytes));
  };

  return (
    <div
      onDragOver={(e) => { e.preventDefault(); setOver(true); }}
      onDragLeave={() => setOver(false)}
      onDrop={onDrop}
      className={cn(
        "relative flex min-h-48 flex-col items-center justify-center gap-3 rounded-2xl border-2 border-dashed p-6 text-center transition-colors",
        over ? "border-brand bg-brand/10" : "border-line-strong bg-surface-2/40 hover:border-fg-subtle/60",
      )}
    >
      <div className="flex items-center gap-2">
        <Badge tone={side === "before" ? SEV.high : RISK.low} dot>{t(`new.upload.${side}`)}</Badge>
        {count > 0 && <span className="text-xs text-fg-muted">{t("new.upload.loaded", { count })}</span>}
      </div>
      <span className={cn("grid size-12 place-items-center rounded-2xl border border-line bg-surface-2 text-brand transition-transform", over && "scale-110")}>
        {busy ? <Loader2 className="size-6 animate-spin" /> : <UploadCloud className="size-6" />}
      </span>
      <p className="text-sm text-fg-muted">{t("new.upload.drop")}</p>
      <div className="flex flex-wrap items-center justify-center gap-2">
        <Button size="sm" variant="secondary" icon={<FileUp className="size-4" />} onClick={() => filesInput.current?.click()}>{t("new.upload.files")}</Button>
        <span className="text-xs text-fg-subtle">{t("new.upload.or")}</span>
        <Button size="sm" variant="secondary" icon={<FolderUp className="size-4" />} onClick={() => dirInput.current?.click()}>{t("new.upload.folder")}</Button>
      </div>
      <input ref={filesInput} type="file" multiple hidden onChange={(e) => { if (e.target.files) void handle(readFileList(e.target.files, maxBytes)); e.target.value = ""; }} />
      <input
        ref={(el) => { dirInput.current = el; if (el) el.setAttribute("webkitdirectory", ""); }}
        type="file" hidden multiple
        onChange={(e) => { if (e.target.files) void handle(readFileList(e.target.files, maxBytes)); e.target.value = ""; }}
      />
    </div>
  );
}

// ----------------------------------------------------------------- analysing overlay
const STEPS = ["compare", "parse", "graph", "scan", "score"] as const;

const GIT_STATUS: Record<string, PairStatus> = { A: "added", D: "deleted", M: "modified" };

/** Right-column summary for the Git tab: which two versions, and which files will be analysed. */
function GitSummary({ sel }: { sel: GitSelection | null }) {
  const { t } = useI18n();
  const ref = (r: string) =>
    r === GIT_WORKING ? (
      <span className="font-sans" dir="auto">{t("new.git.working.short")}</span>
    ) : /^pr\/\d+\/head$/.test(r) ? `#${r.split("/")[1]}` : /^[0-9a-f]{40}$/i.test(r) ? r.slice(0, 7) : r;
  const changed = sel?.preview.files.filter((f) => f.role === "changed") ?? [];
  return (
    <>
      <div className="flex items-center justify-between gap-2">
        <h3 className="inline-flex items-center gap-2 font-display text-[15px] font-semibold"><GitBranch className="size-4 text-brand" />{t("new.git.summary")}</h3>
        {sel && <span className="tabular text-xs text-fg-muted">{t("unit.files", { count: sel.preview.files.length })}</span>}
      </div>
      {!sel ? (
        <p className="mt-3 text-[13px] text-fg-subtle">{t("new.git.summary.empty")}</p>
      ) : (
        <>
          <div className="mt-3 flex items-center gap-2 rounded-xl border border-line bg-surface-2/50 px-3 py-2 font-mono text-[12px]" dir="ltr">
            <span className="size-2 shrink-0 rounded-full bg-high" />
            <span className="min-w-0 truncate" title={sel.base}>{ref(sel.base)}</span>
            <GitCommitHorizontal className="size-3.5 shrink-0 text-fg-subtle" />
            <span className="size-2 shrink-0 rounded-full bg-ok" />
            <span className="min-w-0 truncate" title={sel.head}>{ref(sel.head)}</span>
          </div>
          <ul className="mt-3 grid gap-1.5">
            {changed.slice(0, 8).map((f) => (
              <li key={f.path} className="flex items-center gap-2 px-2 py-1 text-[13px]">
                <span className={cn("size-2 shrink-0 rounded-full", STATUS_TONE[GIT_STATUS[f.status] ?? "modified"].dot)} />
                <span className="min-w-0 truncate font-mono text-xs" dir="ltr" title={f.path}>{f.path}</span>
              </li>
            ))}
            {changed.length > 8 && <li className="px-2 text-xs text-fg-subtle">+{changed.length - 8}</li>}
            {sel.preview.counts.context > 0 && (
              <li className="px-2 pt-1 text-xs text-fg-subtle" title={t("new.git.context.hint")}>{t("new.git.context", { count: sel.preview.counts.context })}</li>
            )}
          </ul>
        </>
      )}
    </>
  );
}

function AnalyzingOverlay({ show }: { show: boolean }) {
  const { t } = useI18n();
  const [step, setStep] = useState(0);
  useEffect(() => {
    if (!show) {
      setStep(0);
      return;
    }
    const id = window.setInterval(() => setStep((s) => Math.min(STEPS.length - 1, s + 1)), 650);
    return () => window.clearInterval(id);
  }, [show]);
  return (
    <AnimatePresence>
      {show && (
        <motion.div
          className="fixed inset-0 z-[150] grid place-items-center bg-black/45 px-4"
          initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}
          role="alertdialog" aria-live="polite" aria-label={t("new.progress.title")}
        >
          <motion.div initial={{ scale: 0.94, y: 12 }} animate={{ scale: 1, y: 0 }} className="glass w-full max-w-sm rounded-3xl p-7">
            <div className="relative mx-auto mb-5 grid size-16 place-items-center">
              <ScanIcon />
            </div>
            <h2 className="text-center font-display text-lg font-semibold">{t("new.progress.title")}</h2>
            <p className="mt-1 text-center text-sm text-fg-muted">{t("new.progress.sub")}</p>
            <ul className="mt-6 grid gap-2.5">
              {STEPS.map((s, i) => (
                <li key={s} className={cn("flex items-center gap-3 text-sm transition-colors", i <= step ? "text-fg" : "text-fg-subtle")}>
                  <span className={cn("grid size-5 place-items-center rounded-full border", i < step ? "border-ok/50 bg-ok/15 text-ok" : i === step ? "border-brand/60 text-brand" : "border-line-strong")}>
                    {i < step ? <Check className="size-3" /> : i === step ? <Loader2 className="size-3 animate-spin" /> : null}
                  </span>
                  {t(`new.step.${s}`)}
                </li>
              ))}
            </ul>
          </motion.div>
        </motion.div>
      )}
    </AnimatePresence>
  );
}

function ScanIcon() {
  return (
    <svg viewBox="0 0 64 64" className="size-9" aria-hidden>
      <path d="M32 7 52 15v14c0 12-8 21-20 26C20 50 12 41 12 29V15L32 7Z" fill="none" stroke="var(--brand)" strokeWidth="3.2" strokeLinejoin="round" />
      <path d="m25.5 25-6.5 7 6.5 7M38.5 25l6.5 7-6.5 7" fill="none" stroke="var(--brand)" strokeWidth="3.6" strokeLinecap="round" strokeLinejoin="round" />
    </svg>
  );
}

// -------------------------------------------------------------------------- page
export default function NewReviewPage() {
  const { t, fmt } = useI18n();
  const toast = useToast();
  const navigate = useNavigate();
  const { data: config } = useConfig();
  const create = useCreateReview();
  const gitCreate = useGitReview();
  const busy = create.isPending || gitCreate.isPending;

  const [params, setParams] = useSearchParams();
  const fromId = params.get("from");
  const draft = useMemo(() => (fromId ? null : loadDraft()), [fromId]);
  const [previous, setPrevious] = useState<Previous | null>(draft?.previous ?? null);
  const [title, setTitle] = useState(draft?.title ?? "");
  const [description, setDescription] = useState(draft?.description ?? "");
  const [files, setFiles] = useState<Pair[]>(draft?.files ?? [blankPair()]);
  const [activeId, setActiveId] = useState<string>((draft?.files ?? files)[0]!.id);
  const [tab, setTabState] = useState<NewTab>(() => {
    try {
      const v = sessionStorage.getItem(TAB_KEY);
      return !fromId && (v === "upload" || v === "git" || v === "demo") ? v : "editor";
    } catch {
      return "editor";
    }
  });
  const setTab = useCallback((v: NewTab) => {
    setTabState(v);
    try {
      sessionStorage.setItem(TAB_KEY, v);
    } catch {
      /* storage unavailable */
    }
  }, []);
  const [gitSel, setGitSel] = useState<GitSelection | null>(null);
  const [draftRestored, setDraftRestored] = useState(!!draft);
  const [error, setError] = useState<string | null>(null);
  const [showOverlay, setShowOverlay] = useState(false);
  const [skipped, setSkipped] = useState(0);

  const active = files.find((f) => f.id === activeId) ?? files[0]!;
  const maxBytes = config?.limits.max_file_bytes ?? 400_000;
  const maxFiles = config?.limits.max_files ?? 60;

  // -- draft persistence (debounced)
  useEffect(() => {
    const id = window.setTimeout(() => {
      try {
        const meaningful = files.some((f) => f.before.trim() || f.after.trim());
        if (meaningful || title || description) localStorage.setItem(DRAFT_KEY, JSON.stringify({ title, description, files, previous } satisfies Draft));
        else localStorage.removeItem(DRAFT_KEY);
      } catch {
        /* storage full / unavailable */
      }
    }, 500);
    return () => window.clearTimeout(id);
  }, [title, description, files, previous]);

  const update = useCallback((id: string, patch: Partial<Pair>) => {
    setError(null);
    setFiles((l) => l.map((f) => (f.id === id ? { ...f, ...patch } : f)));
  }, []);

  const addFile = () => {
    if (files.length >= maxFiles) return;
    const p = blankPair(`module_${files.length + 1}.py`);
    setFiles((l) => [...l, p]);
    setActiveId(p.id);
    setTab("editor");
  };

  const removeFile = (id: string) => {
    setFiles((l) => {
      const next = l.filter((f) => f.id !== id);
      if (next.length === 0) {
        const b = blankPair();
        setActiveId(b.id);
        return [b];
      }
      if (id === activeId) setActiveId(next[0]!.id);
      return next;
    });
  };

  const resetAll = () => {
    const b = blankPair();
    setFiles([b]);
    setActiveId(b.id);
    setTitle("");
    setDescription("");
    setDraftRestored(false);
    setSkipped(0);
    setError(null);
    setPrevious(null);
    if (fromId) setParams({}, { replace: true });
    try {
      localStorage.removeItem(DRAFT_KEY);
    } catch {
      /* ignore */
    }
  };

  const onUploaded = (side: "before" | "after", uploaded: UploadedFile[], skip: number) => {
    setSkipped((s) => s + skip);
    setError(null);
    setFiles((current) => {
      // Drop the untouched placeholder file the page starts with.
      const base = current.length === 1 && !current[0]!.before.trim() && !current[0]!.after.trim() ? [] : [...current];
      for (const u of uploaded) {
        const hit = base.find((f) => f.path === u.path);
        if (hit) {
          if (side === "before") { hit.before = u.text; hit.hasBefore = true; } else { hit.after = u.text; hit.hasAfter = true; }
        } else {
          base.push({ id: newId(), path: u.path, before: side === "before" ? u.text : "", after: side === "after" ? u.text : "", hasBefore: side === "before", hasAfter: side === "after" });
        }
      }
      const out = base.map((f) => ({ ...f }));
      if (out.length && !out.some((f) => f.id === activeId)) setActiveId(out[0]!.id);
      return out.length ? out : current;
    });
  };

  const loadSample = async (s: SampleSummary) => {
    try {
      const d = await api.sample(s.id);
      const pairs: Pair[] = d.files.map((f) => ({ id: newId(), path: f.path, before: f.before ?? "", after: f.after ?? "", hasBefore: f.before !== null, hasAfter: f.after !== null }));
      setFiles(pairs);
      setActiveId(pairs[0]!.id);
      setTitle(s.title);
      setDescription("");
      setPrevious(null);
      if (fromId) setParams({}, { replace: true });
      setDraftRestored(false);
      setTab("editor");
    } catch (e) {
      toast({ tone: "error", title: t("demo.failed"), description: errorMessage(e, t) });
    }
  };

  const meaningful = useMemo(() => files.filter((f) => statusOf(f) !== "empty"), [files]);
  const changed = meaningful.filter((f) => statusOf(f) !== "unchanged");

  /** A review title in the UI's language, e.g. "shop: main → uncommitted" or "shop · pull request #12". */
  const gitTitle = useCallback((sel: GitSelection) => {
    const pr = sel.head.match(/^pr\/(\d+)\/head$/);
    if (pr) return t("new.git.title.pr", { name: sel.name, n: pr[1]! });
    const label = (r: string) => (r === GIT_WORKING ? t("new.git.working.short") : /^[0-9a-f]{40}$/i.test(r) ? r.slice(0, 8) : r);
    return t("new.git.title.auto", { name: sel.name, base: label(sel.base), head: label(sel.head) }).slice(0, 200);
  }, [t]);

  // "Edit & re-run": load an earlier review's code into the editor and compare the next analysis with it.
  useEffect(() => {
    if (!fromId) return;
    let live = true;
    api.reviewInputs(fromId).then(
      (inp) => {
        if (!live) return;
        const pairs: Pair[] = inp.files.map((f) => ({ id: newId(), path: f.path, before: f.before ?? "", after: f.after ?? "", hasBefore: f.before !== null, hasAfter: f.after !== null }));
        if (pairs.length) {
          setFiles(pairs);
          setActiveId(pairs[0]!.id);
        }
        setTitle(inp.title);
        setDescription(inp.description ?? "");
        setPrevious({ id: fromId, title: inp.title });
        setDraftRestored(false);
        setTab("editor");
      },
      (e) => live && toast({ tone: "error", title: t("new.error.failed"), description: errorMessage(e, t) }),
    );
    return () => {
      live = false;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [fromId]);

  const submit = useCallback(async () => {
    if (busy) return;
    const fromGit = tab === "git";
    if (fromGit) {
      if (!gitSel) return setError(t("new.git.need"));
    } else {
      if (meaningful.length === 0) return setError(t("new.error.empty"));
      if (changed.length === 0) return setError(t("new.error.identical"));
    }
    setError(null);
    const timer = window.setTimeout(() => setShowOverlay(true), 350);
    try {
      const meta = { title: title.trim() || undefined, description: description.trim() || undefined };
      const review = fromGit && gitSel
        ? await gitCreate.mutateAsync({ path: gitSel.path, base: gitSel.base, head: gitSel.head, ...meta, title: meta.title ?? gitTitle(gitSel) })
        : await create.mutateAsync({
            ...meta,
            previous_id: previous?.id,
            files: meaningful.map((f) => ({ path: f.path.trim() || "untitled.py", before: f.hasBefore ? f.before : null, after: f.hasAfter ? f.after : null })),
          });
      if (!fromGit) {
        try { localStorage.removeItem(DRAFT_KEY); } catch { /* ignore */ }
      }
      navigate(`/reviews/${review.id}`);
    } catch (e) {
      setError(errorMessage(e, t));
      toast({ tone: "error", title: t("new.error.failed"), description: errorMessage(e, t) });
    } finally {
      window.clearTimeout(timer);
      setShowOverlay(false);
    }
  }, [busy, tab, gitSel, gitTitle, previous, create, gitCreate, meaningful, changed.length, title, description, navigate, t, toast]);

  // Ctrl/Cmd + Enter anywhere on the page
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
        e.preventDefault();
        void submit();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [submit]);

  const status = statusOf(active);
  const barSummary =
    tab === "git"
      ? gitSel
        ? `${t("new.git.changed", { count: gitSel.preview.counts.changed })}${gitSel.preview.counts.context ? ` · ${t("new.git.context", { count: gitSel.preview.counts.context })}` : ""}`
        : t("new.git.summary.empty")
      : meaningful.length
        ? t("unit.files", { count: meaningful.length })
        : t("new.error.empty");

  return (
    <div>
      <PageHeader
        title={t("new.title")}
        subtitle={t("new.subtitle")}
        actions={
          draftRestored && !previous ? (
            <button type="button" onClick={resetAll} className="inline-flex items-center gap-2 rounded-xl border border-line bg-surface-2/60 px-3 py-1.5 text-[13px] text-fg-muted transition-colors hover:text-fg">
              <RotateCcw className="size-3.5" /> {t("new.draft.restored")} · <span className="text-brand">{t("new.draft.discard")}</span>
            </button>
          ) : undefined
        }
      />

      {(fromId || previous) && (
        <div className="mb-5 flex flex-wrap items-center gap-3 rounded-2xl border border-brand/30 bg-brand/8 px-4 py-3 text-[13.5px]" role="status">
          <RotateCcw className="size-4 shrink-0 text-brand" aria-hidden />
          <span className="min-w-0 flex-1" dir="auto">{previous ? t("new.rerun.banner", { title: previous.title }) : t("new.rerun.loading")}</span>
          <Button variant="ghost" size="sm" onClick={resetAll}>{t("new.rerun.cancel")}</Button>
        </div>
      )}

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1fr)_320px]">
        <div className="grid min-w-0 gap-5">
          <Card className="grid gap-4 p-5 md:grid-cols-[1fr_1.4fr]">
            <div>
              <Label htmlFor="rv-title">{t("new.field.title")}</Label>
              <Input id="rv-title" dir="auto" value={title} maxLength={200} onChange={(e) => setTitle(e.target.value)} placeholder={t("new.field.title.placeholder")} />
            </div>
            <div>
              <Label htmlFor="rv-desc">{t("new.field.description")}</Label>
              <Textarea id="rv-desc" rows={1} value={description} maxLength={4000} onChange={(e) => setDescription(e.target.value)} placeholder={t("new.field.description.placeholder")} className="min-h-10 py-2" />
            </div>
          </Card>

          <Card className="overflow-hidden">
            <Tabs
              className="px-3"
              value={tab}
              onChange={setTab}
              items={[
                { value: "editor", label: t("new.tab.editor"), icon: <TextCursorInput className="size-4" /> },
                { value: "upload", label: t("new.tab.upload"), icon: <UploadCloud className="size-4" /> },
                { value: "git", label: t("new.tab.git"), icon: <GitBranch className="size-4" /> },
                { value: "demo", label: t("new.tab.demo"), icon: <FlaskConical className="size-4" /> },
              ]}
            />

            {tab === "editor" && (
              <div className="p-4 sm:p-5">
                {/* file strip */}
                <div className="mb-4 flex items-center gap-2 overflow-x-auto pb-1">
                  {files.map((f) => {
                    const st = statusOf(f);
                    const on = f.id === active.id;
                    return (
                      <div key={f.id} className={cn("group flex shrink-0 items-center rounded-xl border text-[13px] transition-colors", on ? "border-brand/50 bg-brand/10" : "border-line bg-surface-2/50 hover:bg-surface-3")}>
                        <button type="button" onClick={() => setActiveId(f.id)} className="flex max-w-56 items-center gap-2 py-1.5 ps-3 pe-1.5">
                          <span className={cn("size-2 shrink-0 rounded-full", STATUS_TONE[st].dot)} aria-hidden />
                          <span className="truncate font-mono text-xs" dir="ltr">{f.path.split("/").pop() || "untitled.py"}</span>
                        </button>
                        <button type="button" onClick={() => removeFile(f.id)} aria-label={t("new.file.remove")} className="me-1.5 grid size-5 place-items-center rounded-md text-fg-subtle hover:bg-fg/10 hover:text-fg">
                          <X className="size-3" />
                        </button>
                      </div>
                    );
                  })}
                  <Button size="sm" variant="ghost" onClick={addFile} disabled={files.length >= maxFiles} icon={<Plus className="size-4" />}>{t("new.file.add")}</Button>
                </div>

                {/* path + existence */}
                <div className="mb-4 flex flex-wrap items-end gap-3">
                  <div className="min-w-60 flex-1">
                    <Label htmlFor="rv-path">{t("new.file.path")}</Label>
                    <Input id="rv-path" dir="ltr" className="font-mono text-[13px]" value={active.path} onChange={(e) => update(active.id, { path: e.target.value })} spellCheck={false} />
                  </div>
                  <div className="flex flex-wrap items-center gap-2 pb-0.5">
                    <Chip active={!active.hasBefore} onClick={() => update(active.id, { hasBefore: !active.hasBefore })}>{t("new.file.is_new")}</Chip>
                    <Chip active={!active.hasAfter} onClick={() => update(active.id, { hasAfter: !active.hasAfter })}>{t("new.file.is_deleted")}</Chip>
                    <Badge tone={STATUS_TONE[status]} dot>{t(`new.file.status.${status}`)}</Badge>
                  </div>
                </div>

                {/* editors */}
                <div className="grid gap-4 lg:grid-cols-2">
                  {(["before", "after"] as const).map((side) => {
                    const exists = side === "before" ? active.hasBefore : active.hasAfter;
                    const value = side === "before" ? active.before : active.after;
                    return (
                      <div key={side} className="flex min-w-0 flex-col overflow-hidden rounded-2xl border border-line-strong bg-surface/60">
                        <div className="flex items-center justify-between border-b border-line bg-surface-2/60 px-4 py-2.5">
                          <div className="flex items-center gap-2.5">
                            <span className={cn("size-2 rounded-full", side === "before" ? "bg-high" : "bg-ok")} />
                            <span className="text-sm font-semibold">{t(`new.${side}`)}</span>
                            <span className="text-xs text-fg-subtle">{t(`new.${side}.hint`)}</span>
                          </div>
                          <div className="flex items-center gap-2 text-xs text-fg-subtle">
                            <span className="tabular">{t("unit.lines", { count: lineCount(value) })}</span>
                            {value && (
                              <button type="button" onClick={() => update(active.id, side === "before" ? { before: "" } : { after: "" })} aria-label={t("action.clear")} className="grid size-6 place-items-center rounded-md hover:bg-fg/10 hover:text-fg">
                                <Trash2 className="size-3.5" />
                              </button>
                            )}
                          </div>
                        </div>
                        <div className={cn("relative h-[min(56vh,460px)] min-h-72", !exists && "pointer-events-none opacity-40")} dir="ltr">
                          <Suspense fallback={<Skeleton className="m-3 h-[calc(100%-1.5rem)] rounded-xl" />}>
                            <CodeEditor
                              key={`${active.id}-${side}`}
                              value={value}
                              onChange={(v) => update(active.id, side === "before" ? { before: v } : { after: v })}
                              placeholder={t(`new.placeholder.${side}`)}
                              readOnly={!exists}
                              onSubmit={() => void submit()}
                              ariaLabel={`${t(`new.${side}`)} — ${active.path}`}
                            />
                          </Suspense>
                          {!exists && <div className="absolute inset-0 grid place-items-center text-sm text-fg-muted">{side === "before" ? t("new.file.is_new") : t("new.file.is_deleted")}</div>}
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            )}

            {tab === "upload" && (
              <div className="p-4 sm:p-5">
                <div className="grid gap-4 md:grid-cols-2">
                  <DropZone side="before" maxBytes={maxBytes} count={files.filter((f) => f.hasBefore && f.before).length} onFiles={onUploaded} />
                  <DropZone side="after" maxBytes={maxBytes} count={files.filter((f) => f.hasAfter && f.after).length} onFiles={onUploaded} />
                </div>
                {skipped > 0 && <p className="mt-3 text-[13px] text-medium">{t("new.upload.skipped", { count: skipped })}</p>}
                <div className="mt-6">
                  <div className="mb-1 flex items-center justify-between">
                    <h3 className="font-display text-[15px] font-semibold">{t("new.upload.pairs")}</h3>
                    {meaningful.length > 0 && <Button size="sm" variant="ghost" onClick={resetAll}>{t("new.upload.clear")}</Button>}
                  </div>
                  <p className="mb-3 text-[13px] text-fg-muted">{t("new.upload.pairs.hint")}</p>
                  {meaningful.length === 0 ? (
                    <p className="rounded-xl border border-dashed border-line-strong py-8 text-center text-sm text-fg-subtle">{t("new.upload.empty")}</p>
                  ) : (
                    <ul className="divide-y divide-line overflow-hidden rounded-xl border border-line">
                      {meaningful.map((f) => {
                        const st = statusOf(f);
                        return (
                          <li key={f.id} className="flex items-center gap-3 bg-surface-2/30 px-4 py-2.5">
                            <span className="min-w-0 flex-1 truncate font-mono text-[12.5px]" dir="ltr">{f.path}</span>
                            <span className="hidden text-xs text-fg-subtle sm:inline">{fmt.bytes(new Blob([f.after || f.before]).size)}</span>
                            <Badge tone={STATUS_TONE[st]} dot size="sm">{t(`new.file.status.${st}`)}</Badge>
                            <button type="button" onClick={() => removeFile(f.id)} aria-label={t("new.file.remove")} className="grid size-6 place-items-center rounded-md text-fg-subtle hover:bg-fg/10 hover:text-fg"><X className="size-3.5" /></button>
                          </li>
                        );
                      })}
                    </ul>
                  )}
                  {meaningful.length > 0 && (
                    <div className="mt-4"><Button variant="secondary" size="sm" onClick={() => setTab("editor")} icon={<TextCursorInput className="size-4" />}>{t("new.upload.use")}</Button></div>
                  )}
                </div>
              </div>
            )}

            {tab === "demo" && (
              <div className="p-4 sm:p-5">
                <DemoScenarios columns={2} onPick={(s) => void loadSample(s)} pickLabel={t("new.demo.load")} />
              </div>
            )}

            {/* Kept mounted so switching tabs doesn't lose the chosen repository. */}
            <div className={cn("p-4 sm:p-5", tab !== "git" && "hidden")}>
              {config && !config.git_import && !config.git_remote ? (
                <div className="rounded-2xl border border-line bg-surface-2/40 px-4 py-6 text-center">
                  <GitBranch className="mx-auto size-6 text-fg-subtle" />
                  <p className="mt-2 font-medium">{t("new.git.disabled")}</p>
                  <p className="mt-1 text-[13px] text-fg-muted">{t("new.git.disabled.hint")}</p>
                </div>
              ) : (
                <GitImport
                  localEnabled={config?.git_import ?? true} remoteEnabled={config?.git_remote ?? true}
                  onChange={(sel) => { setGitSel(sel); setError(null); }}
                />
              )}
            </div>
          </Card>
        </div>

        {/* ---- right column */}
        <aside className="grid h-fit gap-5 xl:sticky xl:top-24">
          <Card className="p-5">
            {tab === "git" ? (
              <GitSummary sel={gitSel} />
            ) : (
            <>
            <div className="flex items-center justify-between">
              <h3 className="font-display text-[15px] font-semibold">{t("new.upload.pairs")}</h3>
              <span className="tabular text-xs text-fg-muted">{t("unit.files", { count: meaningful.length })}</span>
            </div>
            <ul className="mt-3 grid gap-1.5">
              {meaningful.length === 0 && <li className="text-[13px] text-fg-subtle">{t("new.upload.empty")}</li>}
              {meaningful.slice(0, 8).map((f) => {
                const st = statusOf(f);
                return (
                  <li key={f.id}>
                    <button type="button" onClick={() => { setActiveId(f.id); setTab("editor"); }} className="flex w-full items-center gap-2 rounded-lg px-2 py-1.5 text-start text-[13px] hover:bg-fg/5">
                      <span className={cn("size-2 shrink-0 rounded-full", STATUS_TONE[st].dot)} />
                      <span className="min-w-0 flex-1 truncate font-mono text-xs" dir="ltr">{f.path}</span>
                    </button>
                  </li>
                );
              })}
              {meaningful.length > 8 && <li className="px-2 text-xs text-fg-subtle">+{meaningful.length - 8}</li>}
            </ul>
            </>
            )}
            <div className="mt-5 hidden xl:block">
              {error && <p role="alert" className="mb-3 rounded-xl border border-critical/30 bg-critical/10 px-3 py-2 text-[13px] text-critical">{error}</p>}
              <Button variant="primary" size="lg" className="w-full" loading={busy} onClick={() => void submit()} icon={<ScanSearch className="size-5" />}>
                {busy ? t("new.submit.busy") : t("new.submit")}
              </Button>
              <div className="mt-3 flex items-center justify-between text-xs text-fg-subtle">
                <span>{config && t("new.limits", { files: maxFiles, size: fmt.bytes(maxBytes) })}</span>
                <span className="flex items-center gap-1"><Kbd>Ctrl</Kbd><Kbd>↵</Kbd></span>
              </div>
            </div>
          </Card>
          <Card className="p-5">
            <h3 className="mb-3 flex items-center gap-2 font-display text-[15px] font-semibold"><FilePlus2 className="size-4 text-brand" />{t("new.tips.title")}</h3>
            <ul className="grid gap-3 text-[13px] leading-relaxed text-fg-muted">
              {(["1", "2", "3"] as const).map((k) => (
                <li key={k} className="flex gap-2.5"><span className="mt-1.5 size-1.5 shrink-0 rounded-full bg-brand" />{t(`new.tips.${k}`)}</li>
              ))}
            </ul>
          </Card>
        </aside>
      </div>

      {/* ---- pinned action bar: below xl the side column drops under the editor, so keep "Analyse" in reach */}
      <div
        className="no-print sticky bottom-0 z-30 -mx-4 -mb-6 mt-5 border-t border-line bg-bg px-4 pt-3 sm:-mx-6 sm:px-6 lg:-mx-8 lg:-mb-8 lg:px-8 xl:hidden"
        style={{ paddingBottom: "max(0.75rem, env(safe-area-inset-bottom))" }}
      >
        <div className="flex items-center gap-3">
          <div className="min-w-0 flex-1 text-[13px]">
            {error ? (
              <p role="alert" className="line-clamp-2 text-critical">{error}</p>
            ) : (
              <p className="truncate text-fg-muted">{barSummary}</p>
            )}
          </div>
          <Button variant="primary" size="md" loading={busy} onClick={() => void submit()} icon={<ScanSearch className="size-4" />}>
            {busy ? t("new.submit.busy") : t("new.submit")}
          </Button>
        </div>
      </div>

      <AnalyzingOverlay show={showOverlay} />
      <span className="sr-only"><Chip>{BRAND.text}</Chip></span>
    </div>
  );
}
