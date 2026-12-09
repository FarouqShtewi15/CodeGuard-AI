import { Link } from "react-router-dom";
import { motion } from "motion/react";
import type { ReactNode } from "react";
import { ArrowUpRight, CircleCheck, CirclePlus, FileX2, History, Package, PackageMinus, Unlink } from "lucide-react";
import { useRules } from "@/api/hooks";
import type { ReviewDetail, RunFinding } from "@/api/types";
import { Badge, SeverityBadge } from "@/components/ui/Badge";
import { Card, CardHeader } from "@/components/ui/Card";
import { useI18n } from "@/i18n";
import { cn } from "@/lib/cn";
import { reviewUrl } from "@/lib/reviewNav";
import { NEUTRAL, RISK, SEV } from "@/lib/styles";
import { shortName } from "./reviewHelpers";
import { localMessage } from "@/lib/localMessage";
import { InlineText } from "./InlineText";

export function BrokenRefsCard({ review }: { review: ReviewDetail }) {
  const { t, td, lang } = useI18n();
  const broken = review.impact.broken;
  if (!broken.length) return null;
  return (
    <Card className="border-critical/25">
      <CardHeader
        icon={<Unlink className="size-[18px] text-critical" />}
        title={t("overview.broken.title")}
        subtitle={t("overview.broken.subtitle")}
        action={<Badge tone={SEV.critical} dot>{broken.length}</Badge>}
      />
      <ul className="mt-3 divide-y divide-line px-2 pb-2">
        {broken.slice(0, 8).map((b, i) => (
          <motion.li key={`${b.caller}-${b.line}-${i}`} initial={false} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.05 * i }}>
            <Link
              to={reviewUrl(review.id, { tab: "changes", file: b.caller_file, line: b.line })}
              className="group block rounded-xl px-3 py-3 transition-colors hover:bg-critical/6"
            >
              <div className="flex items-center gap-2">
                <Badge tone={b.kind === "removed_symbol" ? SEV.critical : SEV.high} size="sm">{td(`overview.broken.${b.kind}`)}</Badge>
                <span className="truncate font-mono text-[13px] font-medium" dir="ltr">{shortName(b.caller)}</span>
                <ArrowUpRight className="ms-auto size-4 shrink-0 text-fg-subtle transition-transform group-hover:text-critical rtl:-scale-x-100" aria-hidden />
              </div>
              <p className="mt-1.5 text-[13px] leading-snug text-fg-muted" dir="auto"><InlineText text={localMessage(lang, b.detail, b.detail_ar)} /></p>
              <div className="mt-1 truncate font-mono text-[11.5px] text-fg-subtle rtl:text-end" dir="ltr">{b.caller_file}:{b.line}</div>
            </Link>
          </motion.li>
        ))}
      </ul>
    </Card>
  );
}

export function DepsCard({ review }: { review: ReviewDetail }) {
  const { t, td, fmt } = useI18n();
  const { new_dependencies: add, removed_dependencies: rem, capabilities_added: caps } = review.impact;
  const capEntries = Object.entries(caps);
  if (!add.length && !rem.length && !capEntries.length) return null;
  return (
    <Card>
      <CardHeader icon={<Package className="size-[18px]" />} title={t("overview.deps.title")} />
      <div className="space-y-4 px-5 pb-5 pt-4">
        {add.length > 0 && (
          <div>
            <div className="mb-2 text-xs font-medium text-fg-subtle">{t("overview.deps.new")}</div>
            <div className="flex flex-wrap gap-1.5">
              {add.map((d) => (
                <Badge key={d} tone={SEV.medium}><Package className="size-3" aria-hidden /><span className="font-mono" dir="ltr">{d}</span></Badge>
              ))}
            </div>
          </div>
        )}
        {rem.length > 0 && (
          <div>
            <div className="mb-2 text-xs font-medium text-fg-subtle">{t("overview.deps.removed")}</div>
            <div className="flex flex-wrap gap-1.5">
              {rem.map((d) => (
                <Badge key={d} tone={NEUTRAL}><PackageMinus className="size-3" aria-hidden /><span className="font-mono" dir="ltr">{d}</span></Badge>
              ))}
            </div>
          </div>
        )}
        {capEntries.length > 0 && (
          <div>
            <div className="mb-2 text-xs font-medium text-fg-subtle">{t("overview.deps.caps")}</div>
            <ul className="space-y-1.5">
              {capEntries.map(([cap, symbols]) => (
                <li key={cap} className="flex flex-wrap items-center gap-2 text-[13px]">
                  <Badge tone={["network", "process", "dynamic_code", "deserialization"].includes(cap) ? SEV.high : SEV.low}>{td(`cap.${cap}`)}</Badge>
                  <span className="min-w-0 truncate font-mono text-xs text-fg-subtle" dir="ltr" title={symbols.join(", ")}>
                    {t("overview.deps.caps_in", { list: fmt.list(symbols.slice(0, 2).map(shortName)) })}
                    {symbols.length > 2 ? ` +${symbols.length - 2}` : ""}
                  </span>
                </li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </Card>
  );
}

/** Shown instead of the empty cards when the change is cosmetic or entirely safe. */
export function CleanCard({ review }: { review: ReviewDetail }) {
  const { t } = useI18n();
  const formatOnly = review.metrics.symbols_changed === 0;
  return (
    <Card className="relative overflow-hidden border-ok/25">
      <div className="relative flex flex-col items-center px-6 py-10 text-center">
        <div className="relative mb-5 grid size-14 place-items-center rounded-2xl border border-ok/30 bg-ok/10 text-ok">
          {formatOnly ? <FileX2 className="size-6" /> : <CircleCheck className="size-6" />}
        </div>
        <h3 className="font-display text-lg font-semibold tracking-tight">{t("overview.clean.title")}</h3>
        <p className="mt-1.5 max-w-sm text-sm leading-relaxed text-fg-muted">
          {formatOnly ? t("overview.clean.body.format") : t("overview.clean.body.safe")}
        </p>
        <Badge tone={RISK.low} dot className="mt-4">{t(`risk.${review.risk_level}`)}</Badge>
      </div>
    </Card>
  );
}

export function RunComparisonCard({ review }: { review: ReviewDetail }) {
  const { t, fmt, lang } = useI18n();
  const { data: rules } = useRules();
  const c = review.comparison;
  if (!c) return null;
  const title = (f: RunFinding) => {
    const r = rules?.find((x) => x.id === f.rule_id);
    return (lang === "ar" ? r?.title_ar : r?.title) ?? f.title;
  };
  const delta = review.risk_score - c.previous_risk_score;
  const nothing = c.fixed === 0 && c.new === 0;
  const row = (f: RunFinding, kind: "fixed" | "new", i: number) => (
    <li key={`${kind}-${f.rule_id}-${f.file}-${f.line}-${i}`} className="flex items-center gap-2.5 px-3 py-2 text-[13px]">
      {kind === "fixed" ? <CircleCheck className="size-4 shrink-0 text-ok" aria-hidden /> : <CirclePlus className="size-4 shrink-0 text-critical" aria-hidden />}
      <span className={cn("min-w-0 flex-1 truncate", kind === "fixed" && "text-fg-muted line-through decoration-fg-subtle/60")} dir="auto">{title(f)}</span>
      <span className="hidden shrink-0 truncate font-mono text-[11px] text-fg-subtle sm:inline" dir="ltr">{f.file}:{f.line}</span>
      <SeverityBadge severity={f.severity} size="sm" />
    </li>
  );
  return (
    <Card>
      <CardHeader
        icon={<History className="size-[18px] text-brand" />}
        title={t("review.compare.title")}
        subtitle={<span className="line-clamp-2" dir="auto">{c.previous_title} · {fmt.relative(c.previous_created_at)}</span>}
        action={
          <Link
            to={`/reviews/${c.previous_id}`} aria-label={t("review.compare.open")} title={t("review.compare.open")}
            className="inline-flex shrink-0 items-center gap-1 whitespace-nowrap rounded-lg px-2 py-1 text-[13px] font-medium text-brand hover:bg-brand/10"
          >
            <span className="hidden sm:inline">{t("review.compare.open")}</span><ArrowUpRight className="size-4 rtl:-scale-x-100" aria-hidden />
          </Link>
        }
      />
      <div className="mx-5 mt-3 grid grid-cols-2 gap-px overflow-hidden rounded-lg border border-line bg-line sm:grid-cols-4">
        <Stat label={t("review.compare.risk")} value={
          <span className="inline-flex items-baseline gap-1.5 tabular">
            <span className="text-fg-subtle">{c.previous_risk_score}</span>
            <span className="text-fg-subtle rtl:-scale-x-100" aria-hidden>→</span>
            <span>{review.risk_score}</span>
            {delta !== 0 && <span className={cn("text-[12px] font-semibold", delta < 0 ? "text-ok" : "text-critical")}>{delta > 0 ? `+${delta}` : delta}</span>}
          </span>
        } />
        <Stat label={t("review.compare.fixed", { count: c.fixed })} value={<span className="tabular text-ok">{c.fixed}</span>} />
        <Stat label={t("review.compare.new", { count: c.new })} value={<span className={cn("tabular", c.new ? "text-critical" : "")}>{c.new}</span>} />
        <Stat label={t("review.compare.still", { count: c.still })} value={<span className="tabular">{c.still}</span>} />
      </div>
      {nothing ? (
        <p className="px-5 pb-5 pt-4 text-[13px] text-fg-muted">{t("review.compare.none")}</p>
      ) : (
        <ul className="mx-2 mb-2 mt-3 divide-y divide-line">
          {c.new_items.map((f, i) => row(f, "new", i))}
          {c.fixed_items.map((f, i) => row(f, "fixed", i))}
        </ul>
      )}
    </Card>
  );
}

function Stat({ label, value }: { label: string; value: ReactNode }) {
  return (
    <div className="bg-surface px-3 py-2.5">
      <div className="font-display text-xl font-semibold">{value}</div>
      <div className="mt-0.5 truncate text-[12px] text-fg-muted" title={label}>{label}</div>
    </div>
  );
}
