import { Link } from "react-router-dom";
import { motion } from "motion/react";
import { AlertOctagon, ChevronRight, CircleCheck, FileText, Network, Trash2 } from "lucide-react";
import type { ReviewSummary } from "@/api/types";
import { DecisionBadge, RiskBadge } from "@/components/ui/Badge";
import { MiniRing } from "@/components/ui/Gauge";
import { Button } from "@/components/ui/Button";
import { useI18n } from "@/i18n";
import { cn } from "@/lib/cn";

export function ReviewRow({ review, index = 0, onDelete }: { review: ReviewSummary; index?: number; onDelete?: (r: ReviewSummary) => void }) {
  const { t, fmt } = useI18n();
  const r = review;
  return (
    <motion.li
      layout
      initial={false} animate={{ opacity: 1, y: 0 }} exit={{ opacity: 0, scale: 0.97 }}
      transition={{ delay: Math.min(index, 8) * 0.035, duration: 0.35, ease: [0.22, 1, 0.36, 1] }}
      className="group relative"
    >
      <Link
        to={`/reviews/${r.id}`}
        className="flex items-center gap-4 rounded-2xl border border-transparent px-4 py-3.5 transition-colors hover:border-line hover:bg-fg/[0.035] focus-visible:border-brand/50"
      >
        <MiniRing score={r.risk_score} level={r.risk_level} size={44} />
        <div className="min-w-0 flex-1">
          <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1">
            <h3 dir="auto" className="truncate text-[15px] font-semibold tracking-tight">{r.title}</h3>
            <RiskBadge level={r.risk_level} size="sm" />
            {r.decision !== "none" && <DecisionBadge value={r.decision} className="!px-2 !py-px !text-[11px]" />}
          </div>
          <div className="mt-1 flex flex-wrap items-center gap-x-4 gap-y-1 text-[13px] text-fg-muted">
            <span title={fmt.dateTime(r.created_at)}>{fmt.relative(r.created_at)}</span>
            <span className="inline-flex items-center gap-1"><FileText className="size-3.5" />{t("unit.files", { count: r.files_changed })}</span>
            <span className="tabular" dir="ltr"><span className="text-add">+{fmt.number(r.lines_added)}</span> <span className="text-del">−{fmt.number(r.lines_removed)}</span></span>
            {r.impacted_count > 0 && <span className="inline-flex items-center gap-1"><Network className="size-3.5" />{t("overview.reason.has_dependents", { count: r.impacted_count })}</span>}
          </div>
        </div>
        <div className="hidden shrink-0 items-center gap-2 sm:flex">
          {r.broken_count > 0 && (
            <span className="inline-flex items-center gap-1 rounded bg-critical/10 px-2 py-0.5 text-xs font-medium text-critical">
              <AlertOctagon className="size-3.5" />{r.broken_count} {t("reviews.stat.broken")}
            </span>
          )}
          {r.findings_introduced > 0 && (
            <span className="inline-flex items-center gap-1 rounded bg-high/10 px-2 py-0.5 text-xs font-medium text-high">
              {t("changes.files.findings", { count: r.findings_introduced })}
            </span>
          )}
          {r.findings_resolved > 0 && (
            <span className="inline-flex items-center gap-1 rounded bg-ok/10 px-2 py-0.5 text-xs font-medium text-ok">
              <CircleCheck className="size-3.5" />{r.findings_resolved} {t("reviews.stat.fixed")}
            </span>
          )}
        </div>
        <ChevronRight className={cn("size-4 shrink-0 text-fg-subtle transition-transform group-hover:translate-x-0.5 rtl:-scale-x-100 rtl:group-hover:-translate-x-0.5", onDelete && "me-9")} />
      </Link>
      {onDelete && (
        <Button
          variant="ghost" size="icon-sm" aria-label={t("action.delete")} title={t("action.delete")}
          className="absolute end-3 top-1/2 -translate-y-1/2 opacity-0 hover:text-critical focus:opacity-100 group-hover:opacity-100"
          onClick={() => onDelete(r)}
        >
          <Trash2 className="size-4" />
        </Button>
      )}
    </motion.li>
  );
}
