import { useEffect, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { ArrowLeft, Clock, Download, FileJson, FileText, GitBranch, Pencil, Printer, RotateCcw, Trash2 } from "lucide-react";
import { api } from "@/api/client";
import { useDeleteReview, usePatchReview, useRerun } from "@/api/hooks";
import { GIT_WORKING, type ReviewDetail } from "@/api/types";
import { Button } from "@/components/ui/Button";
import { DecisionBadge, RiskBadge } from "@/components/ui/Badge";
import { ConfirmDialog } from "@/components/ui/Dialog";
import { Menu } from "@/components/ui/Menu";
import { errorMessage } from "@/components/ui/Feedback";
import { useToast } from "@/components/ui/Toast";
import { useI18n } from "@/i18n";
import { cn } from "@/lib/cn";

function download(url: string) {
  const a = document.createElement("a");
  a.href = url;
  a.download = "";
  a.rel = "noopener";
  document.body.appendChild(a);
  a.click();
  a.remove();
}

export function ReviewHeader({ review }: { review: ReviewDetail }) {
  const { t, lang, fmt } = useI18n();
  const toast = useToast();
  const navigate = useNavigate();
  const patch = usePatchReview(review.id);
  const del = useDeleteReview();
  const rerun = useRerun();
  const src = review.source;
  const refLabel = (r: string) =>
    r === GIT_WORKING ? t("new.git.working.short") : /^pr\/(\d+)\/head$/.test(r) ? `#${r.split("/")[1]}` : /^[0-9a-f]{40}$/i.test(r) ? r.slice(0, 7) : r;

  const onRerun = async () => {
    try {
      const next = await rerun.mutateAsync(review.id);
      navigate(`/reviews/${next.id}`);
    } catch (e) {
      toast({ tone: "error", title: t("review.rerun.failed"), description: errorMessage(e, t) });
    }
  };

  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState(review.title);
  const [confirmDelete, setConfirmDelete] = useState(false);
  const cancelled = useRef(false);

  useEffect(() => setDraft(review.title), [review.title]);

  const commit = () => {
    if (cancelled.current) {
      cancelled.current = false;
      return;
    }
    const value = draft.trim();
    setEditing(false);
    if (!value || value === review.title) {
      setDraft(review.title);
      return;
    }
    patch.mutate(
      { title: value },
      {
        onSuccess: () => toast({ tone: "success", title: t("review.title.saved") }),
        onError: () => {
          setDraft(review.title);
          toast({ tone: "error", title: t("review.title.failed") });
        },
      },
    );
  };

  const onDelete = async () => {
    try {
      await del.mutateAsync(review.id);
      toast({ tone: "success", title: t("reviews.deleted") });
      navigate("/reviews");
    } catch {
      setConfirmDelete(false);
      toast({ tone: "error", title: t("review.delete.failed") });
    }
  };

  return (
    <header className="mb-5">
      <Link
        to="/reviews"
        className="no-print mb-3 inline-flex items-center gap-1.5 rounded-lg py-1 text-[13px] font-medium text-fg-muted transition-colors hover:text-fg"
      >
        <ArrowLeft className="size-4 rtl:-scale-x-100" aria-hidden />
        {t("review.back")}
      </Link>

      <div className="flex flex-wrap items-start justify-between gap-x-6 gap-y-4">
        <div className="min-w-0 flex-1 basis-[420px]">
          {editing ? (
            <div className="flex items-center gap-2">
              <input
                autoFocus
                dir="auto"
                value={draft}
                maxLength={200}
                aria-label={t("review.title.placeholder")}
                placeholder={t("review.title.placeholder")}
                onChange={(e) => setDraft(e.target.value)}
                onFocus={(e) => e.currentTarget.select()}
                onBlur={commit}
                onKeyDown={(e) => {
                  if (e.key === "Enter") e.currentTarget.blur();
                  if (e.key === "Escape") {
                    cancelled.current = true;
                    setDraft(review.title);
                    setEditing(false);
                  }
                }}
                className="h-12 min-w-0 flex-1 rounded-xl border border-brand/60 bg-surface-2 px-3.5 font-display text-2xl font-semibold tracking-tight outline-none ring-4 ring-brand/15"
              />
              <span className="hidden text-xs text-fg-subtle sm:inline">↵</span>
            </div>
          ) : (
            <div className="group flex items-start gap-2">
              <h1 dir="auto" className="min-w-0 text-balance font-display text-[26px] font-semibold leading-tight tracking-tight sm:text-[32px]">
                {review.title}
              </h1>
              <button
                type="button"
                onClick={() => setEditing(true)}
                aria-label={t("review.title.edit")}
                title={t("review.title.edit")}
                className="no-print mt-1 grid size-8 shrink-0 place-items-center rounded-lg text-fg-subtle opacity-60 transition hover:bg-fg/8 hover:text-fg hover:opacity-100 focus-visible:opacity-100 sm:mt-1.5"
              >
                <Pencil className="size-4" />
              </button>
            </div>
          )}

          <div className="mt-3 flex flex-wrap items-center gap-x-3 gap-y-2 text-[13px] text-fg-muted">
            <RiskBadge level={review.risk_level} />
            <DecisionBadge value={review.decision} />
            <span className="inline-flex items-center gap-1.5" title={fmt.dateTime(review.created_at)}>
              <Clock className="size-3.5" aria-hidden />
              {t("review.created", { when: fmt.relative(review.created_at) })}
            </span>
            <span className="text-fg-subtle" aria-hidden>·</span>
            <span>{t("unit.files", { count: review.files_changed })}</span>
            {src?.kind === "git" && (
              <span className="inline-flex min-w-0 items-center gap-1.5 rounded-lg border border-line bg-surface-2/60 px-2 py-0.5 text-[12px]" title={src.path}>
                <GitBranch className="size-3.5 shrink-0" aria-hidden />
                {/* a Git range always reads base → head, left to right; each side keeps its own direction */}
                <span className="inline-flex min-w-0 items-center gap-1" dir="ltr">
                  {[src.base, src.head].map((r, i) => (
                    <span key={i} className="contents">
                      {i === 1 && <span aria-hidden>→</span>}
                      <bdi className={cn("truncate", r !== GIT_WORKING && "font-mono")}>{refLabel(r)}</bdi>
                    </span>
                  ))}
                </span>
              </span>
            )}
            <span className={cn("tabular font-mono text-[12px]")} dir="ltr">
              <span className="text-add">+{fmt.number(review.lines_added)}</span>{" "}
              <span className="text-del">−{fmt.number(review.lines_removed)}</span>
            </span>
          </div>

          {review.description && <p className="mt-3 max-w-3xl text-[14px] leading-relaxed text-fg-muted">{review.description}</p>}
        </div>

        <div className="no-print flex flex-wrap items-center gap-2">
          {src?.kind === "git" ? (
            <Button variant="primary" loading={rerun.isPending} onClick={() => void onRerun()} icon={<RotateCcw className="size-4" />} title={t("review.rerun.hint")}>
              {rerun.isPending ? t("review.rerun.busy") : t("review.rerun")}
            </Button>
          ) : (
            <Button variant="secondary" onClick={() => navigate(`/new?from=${review.id}`)} icon={<RotateCcw className="size-4" />} title={t("review.edit_rerun.hint")}>
              {t("review.edit_rerun")}
            </Button>
          )}
          <Menu
            trigger={({ open, toggle, id }) => (
              <Button variant="secondary" onClick={toggle} aria-haspopup="menu" aria-expanded={open} aria-controls={id} icon={<Download className="size-4" />}>
                {t("review.export")}
              </Button>
            )}
            width="w-64"
            items={[
              {
                key: "md",
                label: t("review.export.markdown"),
                icon: <FileText className="size-4" />,
                hint: ".md",
                onSelect: () => download(api.exportUrl(review.id, "markdown", lang)),
              },
              {
                key: "json",
                label: t("review.export.json"),
                icon: <FileJson className="size-4" />,
                hint: ".json",
                onSelect: () => download(api.exportUrl(review.id, "json", lang)),
              },
            ]}
          />
          <Button variant="secondary" onClick={() => window.print()} icon={<Printer className="size-4" />}>
            {t("review.print")}
          </Button>
          <Button variant="ghost" size="icon" onClick={() => setConfirmDelete(true)} aria-label={t("action.delete")} title={t("action.delete")} className="text-fg-muted hover:text-critical">
            <Trash2 className="size-[18px]" />
          </Button>
        </div>
      </div>

      <ConfirmDialog
        open={confirmDelete}
        onClose={() => setConfirmDelete(false)}
        onConfirm={onDelete}
        loading={del.isPending}
        title={t("reviews.delete.title")}
        description={t("reviews.delete.body", { title: review.title })}
        confirmLabel={t("action.delete")}
      />
    </header>
  );
}
