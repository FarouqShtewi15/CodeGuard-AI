import { useEffect, useMemo, useRef, useState } from "react";
import { AnimatePresence, motion } from "motion/react";
import {
  CloudDownload, FileCode2, FolderGit2, FolderOpen, GitBranch, GitCommitHorizontal, GitPullRequest, Globe, History, Loader2, Pencil,
} from "lucide-react";
import { api } from "@/api/client";
import { GIT_WORKING, type GitPreview, type GitRepoInfo } from "@/api/types";
import { FolderBrowser } from "@/components/FolderBrowser";
import { RefPicker, type RefOption } from "@/components/RefPicker";
import { Badge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Input, Label } from "@/components/ui/Field";
import { errorMessage } from "@/components/ui/Feedback";
import { useI18n } from "@/i18n";
import { cn } from "@/lib/cn";
import { BRAND, NEUTRAL, RISK, SEV, type Tone } from "@/lib/styles";

export interface GitSelection {
  path: string;
  base: string;
  head: string;
  preview: GitPreview;
  name: string;
  kind: "local" | "remote";
}

const RECENT_KEY = "cg.git.recent";
const STATUS_TONE: Record<string, Tone> = { A: RISK.low, M: SEV.medium, D: SEV.critical, U: NEUTRAL };
const SHOWN = 60;
const isUrl = (s: string) => /^(https?|ssh|git):\/\//i.test(s.trim()) || /^[\w.-]+@[\w.-]+:/.test(s.trim());

function readRecent(): string[] {
  try {
    const v = JSON.parse(localStorage.getItem(RECENT_KEY) ?? "[]");
    return Array.isArray(v) ? v.filter((x) => typeof x === "string").slice(0, 6) : [];
  } catch {
    return [];
  }
}

function saveRecent(path: string) {
  try {
    const next = [path, ...readRecent().filter((p) => p.toLowerCase() !== path.toLowerCase())].slice(0, 6);
    localStorage.setItem(RECENT_KEY, JSON.stringify(next));
  } catch {
    /* storage unavailable */
  }
}

/** Short chip label: last folder for paths; owner/repo (#PR) for URLs. */
function recentLabel(r: string): string {
  if (!isUrl(r)) return r.split(/[\\/]/).filter(Boolean).pop() ?? r;
  const m = r.match(/github\.com\/([^/]+\/[^/]+?)(?:\.git)?(?:\/pull\/(\d+))?\/?$/);
  if (m) return m[2] ? `${m[1]} #${m[2]}` : m[1]!;
  return r.replace(/\.git$/, "").split(/[/:]/).slice(-2).join("/");
}

/** Pick a repository (local folder or URL) and two points in its history; reports a ready selection (with preview) upward. */
export function GitImport({
  onChange, localEnabled, remoteEnabled,
}: { onChange: (sel: GitSelection | null) => void; localEnabled: boolean; remoteEnabled: boolean }) {
  const { t, fmt } = useI18n();
  const [recent, setRecent] = useState<string[]>(readRecent);
  const [path, setPath] = useState(() => readRecent()[0] ?? "");
  const [info, setInfo] = useState<GitRepoInfo | null>(null);
  const [opening, setOpening] = useState(false);
  const [openError, setOpenError] = useState<string | null>(null);
  const [browsing, setBrowsing] = useState(false);
  const [base, setBase] = useState("");
  const [head, setHead] = useState("");
  const [preview, setPreview] = useState<GitPreview | null>(null);
  const [previewing, setPreviewing] = useState(false);
  const [previewError, setPreviewError] = useState<string | null>(null);
  const seq = useRef(0);
  const openingUrl = opening && isUrl(path);

  const open = async (target = path) => {
    const p = target.trim();
    if (!p) return;
    setPath(p);
    setOpening(true);
    setOpenError(null);
    setInfo(null);
    setPreview(null);
    onChange(null);
    try {
      const repo = await api.gitInspect(p);
      setInfo(repo);
      setPath(repo.root);
      saveRecent(repo.root);
      setRecent(readRecent());
      if (repo.suggested) {
        setBase(repo.suggested.base);
        setHead(repo.suggested.head);
      } else if (repo.dirty_files > 0) {
        setBase("HEAD");
        setHead(GIT_WORKING);
      } else if (repo.commits.length > 1) {
        setBase(repo.commits[1]!.sha);
        setHead("HEAD");
      } else {
        setBase("");
        setHead("");
      }
    } catch (e) {
      setOpenError(errorMessage(e, t));
    } finally {
      setOpening(false);
    }
  };

  // Preview whenever both sides are chosen.
  useEffect(() => {
    if (!info || !base || !head) {
      setPreview(null);
      setPreviewError(null);
      onChange(null);
      return;
    }
    const id = ++seq.current;
    setPreviewing(true);
    setPreviewError(null);
    const timer = window.setTimeout(async () => {
      try {
        const pv = await api.gitPreview(info.root, base, head);
        if (id !== seq.current) return;
        setPreview(pv);
        onChange({ path: info.root, base, head, preview: pv, name: info.name, kind: info.kind });
      } catch (e) {
        if (id !== seq.current) return;
        setPreview(null);
        setPreviewError(errorMessage(e, t));
        onChange(null);
      } finally {
        if (id === seq.current) setPreviewing(false);
      }
    }, 200);
    return () => window.clearTimeout(timer);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [info, base, head]);

  const options = useMemo(() => {
    if (!info) return { before: [] as RefOption[], after: [] as RefOption[] };
    const now = t("new.git.group.now");
    const headCommit = info.commits.find((c) => c.sha === info.head);
    const common: RefOption[] = [
      { value: "HEAD", label: t("new.git.head"), sub: headCommit?.subject, meta: headCommit ? fmt.relative(headCommit.date) : undefined, group: now, icon: <GitCommitHorizontal className="size-4" /> },
    ];
    if (info.pull) {
      const g = t("new.git.pr", { n: info.pull.number });
      common.push(
        { value: info.pull.head, label: t("new.git.pr.head", { n: info.pull.number }), group: g, icon: <GitPullRequest className="size-4" /> },
        { value: info.pull.base, label: t("new.git.pr.base"), sub: info.pull.base.slice(0, 7), group: g, icon: <GitBranch className="size-4" /> },
      );
    }
    for (const b of info.branches) {
      common.push({ value: b.name, label: b.name, mono: true, sub: b.subject, meta: fmt.relative(b.date), group: t("new.git.branches"), icon: <GitBranch className="size-4" /> });
    }
    for (const c of info.commits) {
      common.push({ value: c.sha, label: c.subject || c.short, sub: `${c.short} · ${c.author}`, meta: fmt.relative(c.date), group: t("new.git.commits"), icon: <GitCommitHorizontal className="size-4" /> });
    }
    const working: RefOption[] = info.dirty_files > 0
      ? [{ value: GIT_WORKING, label: t("new.git.working"), sub: t("new.git.dirty", { count: info.dirty_files }), group: now, icon: <Pencil className="size-4" /> }]
      : [];
    return { before: common, after: [...working, ...common] };
  }, [info, t, fmt]);

  const changed = preview?.files.filter((f) => f.role === "changed") ?? [];
  const context = preview?.files.filter((f) => f.role === "context") ?? [];
  const pickerText = { placeholder: t("new.git.pick"), searchPlaceholder: t("new.git.search"), emptyText: (q: string) => t("new.git.nomatch", { q }) };

  return (
    <div className="grid gap-5">
      <div className="flex items-start gap-3">
        <span className="grid size-10 shrink-0 place-items-center rounded-xl border border-line bg-surface-2 text-brand"><FolderGit2 className="size-5" /></span>
        <div>
          <h3 className="font-display text-[15px] font-semibold">{t("new.git.title")}</h3>
          <p className="mt-0.5 text-[13.5px] leading-relaxed text-fg-muted">{t(remoteEnabled && localEnabled ? "new.git.intro" : remoteEnabled ? "new.git.intro.remote" : "new.git.intro.local")}</p>
        </div>
      </div>

      {/* source */}
      <form
        onSubmit={(e) => {
          e.preventDefault();
          void open();
        }}
      >
        <Label htmlFor="git-path" hint={t(remoteEnabled && localEnabled ? "new.git.path.hint" : remoteEnabled ? "new.git.path.hint.remote" : "new.git.path.hint.local")}>
          {t(remoteEnabled && localEnabled ? "new.git.path" : remoteEnabled ? "new.git.path.remote" : "new.git.path.local")}
        </Label>
        <div className="flex flex-wrap gap-2 sm:flex-nowrap">
          <div className="relative min-w-0 flex-1 basis-full sm:basis-auto">
            <span className="pointer-events-none absolute inset-y-0 start-3 grid place-items-center text-fg-subtle" aria-hidden>
              {isUrl(path) ? <Globe className="size-4" /> : <FolderGit2 className="size-4" />}
            </span>
            <Input
              id="git-path" dir="ltr" spellCheck={false} autoComplete="off" value={path}
              onChange={(e) => setPath(e.target.value)} placeholder={t(remoteEnabled && localEnabled ? "new.git.path.placeholder" : remoteEnabled ? "new.git.path.placeholder.remote" : "new.git.path.placeholder.local")}
              className="ps-9 font-mono text-[13px]"
            />
          </div>
          {localEnabled && (
            <Button type="button" variant="secondary" onClick={() => setBrowsing(true)} icon={<FolderOpen className="size-4" />} className="flex-1 sm:flex-none">
              {t("new.git.browse")}
            </Button>
          )}
          <Button type="submit" variant="primary" loading={opening} disabled={!path.trim()} className="flex-1 sm:flex-none">{t("new.git.open")}</Button>
        </div>
        {openingUrl && (
          <p className="mt-2 inline-flex items-center gap-1.5 text-xs text-fg-subtle" role="status"><CloudDownload className="size-3.5" />{t("new.git.cloning")}</p>
        )}
        {recent.length > 0 && (
          <div className="mt-2 flex flex-wrap items-center gap-1.5">
            <span className="inline-flex items-center gap-1 text-xs text-fg-subtle"><History className="size-3.5" />{t("new.git.recent")}</span>
            {recent.map((r) => (
              <button
                key={r} type="button" dir="ltr" onClick={() => void open(r)}
                className="inline-flex max-w-72 items-center gap-1 truncate rounded-lg border border-line bg-surface-2/60 px-2 py-0.5 font-mono text-[11.5px] text-fg-muted hover:bg-surface-3 hover:text-fg"
                title={r}
              >
                {isUrl(r) && <Globe className="size-3 shrink-0" aria-hidden />}
                <span className="truncate">{recentLabel(r)}</span>
              </button>
            ))}
          </div>
        )}
        {openError && <p role="alert" className="mt-3 rounded-xl border border-critical/30 bg-critical/10 px-3 py-2 text-[13px] text-critical">{openError}</p>}
      </form>

      <FolderBrowser
        open={browsing} start={path} onClose={() => setBrowsing(false)}
        onPick={(p) => {
          setBrowsing(false);
          void open(p);
        }}
      />

      <AnimatePresence initial={false}>
        {info && (
          <motion.div initial={{ opacity: 0, y: 8 }} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0 }} className="grid gap-5">
            {/* repository header */}
            <div className="flex flex-wrap items-center gap-2 rounded-2xl border border-line bg-surface-2/40 px-4 py-3">
              <span className="font-display text-[15px] font-semibold" dir="ltr">{info.name}</span>
              {info.kind === "remote" && <Badge tone={NEUTRAL} size="sm"><Globe className="size-3" />{t("new.git.remote")}</Badge>}
              {info.pull && <Badge tone={BRAND} size="sm"><GitPullRequest className="size-3" />{t("new.git.pr", { n: info.pull.number })}</Badge>}
              {!info.pull && (
                <Badge tone={BRAND} size="sm"><GitBranch className="size-3" />{info.branch ? t("new.git.branch", { branch: info.branch }) : t("new.git.detached")}</Badge>
              )}
              {info.kind === "local" && (
                <Badge tone={info.dirty_files ? SEV.medium : NEUTRAL} size="sm">
                  <Pencil className="size-3" />{info.dirty_files ? t("new.git.dirty", { count: info.dirty_files }) : t("new.git.clean")}
                </Badge>
              )}
              <span className="ms-auto max-w-full truncate font-mono text-[11.5px] text-fg-subtle" dir="ltr" title={info.root}>{info.root}</span>
            </div>

            {/* the two sides */}
            <div className="grid gap-4 md:grid-cols-2">
              <div>
                <Label htmlFor="git-base">{t("new.git.before")}</Label>
                <RefPicker id="git-base" value={base} onChange={setBase} options={options.before} dot="bg-high" {...pickerText} />
              </div>
              <div>
                <Label htmlFor="git-head">{t("new.git.after")}</Label>
                <RefPicker id="git-head" value={head} onChange={setHead} options={options.after} dot="bg-ok" {...pickerText} />
              </div>
            </div>

            {/* preview */}
            <div aria-live="polite">
              <div className="mb-2 flex items-center justify-between gap-3">
                <h4 className="font-display text-[14px] font-semibold">{t("new.git.files")}</h4>
                {previewing && <span className="inline-flex items-center gap-1.5 text-xs text-fg-subtle"><Loader2 className="size-3.5 animate-spin" />{t("new.git.reading")}</span>}
              </div>
              {previewError && <p role="alert" className="rounded-xl border border-critical/30 bg-critical/10 px-3 py-2 text-[13px] text-critical">{previewError}</p>}
              {!preview && !previewError && previewing && (
                <div className="grid gap-1.5" aria-hidden>{[0, 1, 2].map((i) => <div key={i} className="skeleton h-9 rounded-xl" />)}</div>
              )}
              {preview && !previewError && (
                <div className={cn("transition-opacity", previewing && "opacity-60")}>
                  <div className="mb-3 flex flex-wrap gap-x-5 gap-y-1 text-[13px] text-fg-muted">
                    <span className="inline-flex items-center gap-1.5"><GitCommitHorizontal className="size-4 text-brand" />{t("new.git.changed", { count: preview.counts.changed })}</span>
                    {preview.counts.context > 0 && (
                      <span className="inline-flex items-center gap-1.5" title={t("new.git.context.hint")}><FileCode2 className="size-4 text-fg-subtle" />{t("new.git.context", { count: preview.counts.context })}</span>
                    )}
                  </div>
                  <ul className="max-h-80 divide-y divide-line overflow-y-auto rounded-xl border border-line">
                    {[...changed, ...context].slice(0, SHOWN).map((f) => (
                      <li key={f.path} className="flex items-center gap-3 bg-surface-2/30 px-4 py-2">
                        <span className="min-w-0 flex-1 truncate font-mono text-[12.5px]" dir="ltr" title={f.path}>{f.path}</span>
                        {f.role === "context" ? (
                          <Badge tone={NEUTRAL} size="sm" title={t("new.git.context.hint")}>{t("new.git.context.badge")}</Badge>
                        ) : (
                          <Badge tone={STATUS_TONE[f.status] ?? NEUTRAL} dot size="sm">{["A", "M", "D"].includes(f.status) ? t(`new.git.status.${f.status as "A" | "M" | "D"}`) : f.status}</Badge>
                        )}
                      </li>
                    ))}
                  </ul>
                  {preview.files.length > SHOWN && <p className="mt-2 text-xs text-fg-subtle">{t("new.git.more", { count: preview.files.length - SHOWN })}</p>}
                  {preview.skipped.length > 0 && (
                    <p className="mt-2 text-xs text-fg-subtle" dir="auto">
                      {t("new.git.skipped", { list: preview.skipped.slice(0, 6).map((s) => s.path).join(", ") + (preview.skipped.length > 6 ? "…" : "") })}
                    </p>
                  )}
                </div>
              )}
            </div>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  );
}
