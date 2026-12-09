import { useState } from "react";
import { Link } from "react-router-dom";
import { motion } from "motion/react";
import { ChevronRight, Crosshair } from "lucide-react";
import type { FocusItem, ReviewDetail, Severity } from "@/api/types";
import { Card, CardHeader } from "@/components/ui/Card";
import { Button } from "@/components/ui/Button";
import { Badge } from "@/components/ui/Badge";
import { useI18n } from "@/i18n";
import { cn } from "@/lib/cn";
import { reviewUrl } from "@/lib/reviewNav";
import { NEUTRAL, SEV, type Tone } from "@/lib/styles";
import { KIND_ICON, shortName } from "./reviewHelpers";

type Reason = FocusItem["reasons"][number];

const DANGER_REASONS = new Set(["breaks_callers", "removed_but_referenced", "contains_broken_call"]);

function reasonTone(r: Reason): Tone {
  if (DANGER_REASONS.has(r.code)) return SEV.critical;
  if (r.code === "introduced_findings") return SEV[(r.severity as Severity) ?? "medium"] ?? SEV.medium;
  if (r.code === "public_signature_changed" || r.code === "complexity_increased" || r.code === "new_capability") return SEV.medium;
  return NEUTRAL;
}

export function useReasonLabel() {
  const { td, fmt } = useI18n();
  return (r: Reason): string =>
    td(`overview.reason.${r.code}`, {
      count: r.count ?? 0,
      from: r.from ? shortName(r.from) : "",
      before: r.before ?? 0,
      after: r.after ?? 0,
      percent: Math.round((r.churn ?? 0) * 100),
      list: fmt.list((r.capabilities ?? []).map((c) => td(`cap.${c}`))),
    });
}

export function FocusList({ review }: { review: ReviewDetail }) {
  const { t, fmt } = useI18n();
  const label = useReasonLabel();
  const [all, setAll] = useState(false);
  const items = review.focus;
  const shown = all ? items : items.slice(0, 7);
  const max = Math.max(...items.map((i) => i.priority), 1);

  return (
    <Card>
      <CardHeader icon={<Crosshair className="size-[18px]" />} title={t("overview.focus.title")} subtitle={t("overview.focus.subtitle")} />
      <ol className="mt-3 px-2 pb-2">
        {shown.map((item, i) => {
          const Icon = KIND_ICON[item.kind] ?? KIND_ICON.function!;
          const reasons = item.reasons;
          return (
            <motion.li key={`${item.id}-${i}`} initial={false} animate={{ opacity: 1, x: 0 }} transition={{ delay: 0.04 * i, duration: 0.35 }}>
              <Link
                to={reviewUrl(review.id, { tab: "changes", file: item.file, line: item.line ?? undefined })}
                title={t("overview.focus.open")}
                className="group flex gap-3 rounded-xl px-3 py-3 transition-colors hover:bg-fg/5 focus-visible:bg-fg/5"
              >
                <span className="grid size-7 shrink-0 place-items-center rounded-lg bg-fg/6 font-display text-[12px] font-semibold tabular text-fg-muted">{i + 1}</span>
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-2">
                    <Icon className="size-3.5 shrink-0 text-fg-subtle" aria-hidden />
                    <span className="truncate font-mono text-[13.5px] font-medium text-fg" dir="ltr">{item.name}</span>
                    <span className="ms-auto shrink-0 text-[11px] font-medium tabular text-fg-subtle" title={t("overview.focus.priority", { value: fmt.number(item.priority, { maximumFractionDigits: 1 }) })}>
                      {fmt.number(item.priority, { maximumFractionDigits: 0 })}
                    </span>
                  </div>
                  <div className="mt-0.5 truncate font-mono text-[11.5px] text-fg-subtle rtl:text-end" dir="ltr">
                    {item.file}
                    {item.line ? `:${item.line}` : ""}
                  </div>
                  <div className="mt-2 h-1 overflow-hidden rounded-full bg-fg/7">
                    <motion.div
                      className="brand-gradient h-full rounded-full"
                      initial={{ width: 0 }} animate={{ width: `${Math.max(6, (item.priority / max) * 100)}%` }}
                      transition={{ duration: 0.8, delay: 0.1 + i * 0.04, ease: [0.22, 1, 0.36, 1] }}
                    />
                  </div>
                  <div className="mt-2 flex flex-wrap gap-1.5">
                    {reasons.slice(0, 3).map((r, k) => (
                      <Badge key={k} tone={reasonTone(r)} size="sm">{label(r)}</Badge>
                    ))}
                    {reasons.length > 3 && <Badge tone={NEUTRAL} size="sm">{t("findings.more", { count: reasons.length - 3 })}</Badge>}
                  </div>
                </div>
                <ChevronRight className={cn("mt-1.5 size-4 shrink-0 text-fg-subtle transition-transform group-hover:translate-x-0.5 rtl:-scale-x-100 rtl:group-hover:-translate-x-0.5")} aria-hidden />
              </Link>
            </motion.li>
          );
        })}
      </ol>
      {items.length > 7 && (
        <div className="border-t border-line px-5 py-3">
          <Button variant="ghost" size="sm" onClick={() => setAll((a) => !a)}>
            {all ? t("action.show_less") : `${t("action.show_all")} (${items.length})`}
          </Button>
        </div>
      )}
    </Card>
  );
}
