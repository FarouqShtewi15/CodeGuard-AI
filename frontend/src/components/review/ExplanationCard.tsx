import { useEffect, useMemo, useRef, useState } from "react";
import { Link } from "react-router-dom";
import { motion } from "motion/react";
import { AlertCircle, Check, FileCode2, FlaskConical, Info, ListChecks, Loader2, MessageSquareText, RefreshCw, Wrench } from "lucide-react";
import { useExplanation, useGenerateExplanation } from "@/api/hooks";
import type { ExplanationRisk, ReviewDetail } from "@/api/types";
import { Badge, SeverityBadge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { Card, CardHeader } from "@/components/ui/Card";
import { ErrorState, Skeleton } from "@/components/ui/Feedback";
import { useI18n } from "@/i18n";
import { cn } from "@/lib/cn";
import { BRAND, NEUTRAL } from "@/lib/styles";
import { providerText } from "@/lib/aiProvider";
import { lsRead, lsWrite, resolveLocation } from "./reviewHelpers";
import { RichText, stripCode } from "./RichText";

function WritingState() {
  const { t } = useI18n();
  return (
    <div className="px-5 pb-7 pt-5" role="status" aria-live="polite">
      <div className="flex items-center gap-3.5">
        <div className="grid size-10 place-items-center rounded-xl border border-line bg-surface-2 text-brand">
          <Loader2 className="size-5 animate-spin" />
        </div>
        <div>
          <p className="font-display text-[15px] font-semibold tracking-tight">{t("explain.writing")}</p>
          <p className="text-[13px] text-fg-muted">{t("explain.writing.sub")}</p>
        </div>
      </div>
      <div className="mt-6 space-y-3">
        <Skeleton className="h-6 w-4/5" />
        <Skeleton className="h-4 w-full" />
        <Skeleton className="h-4 w-11/12" />
        <Skeleton className="h-4 w-2/3" />
      </div>
      <div className="mt-7 grid gap-3 sm:grid-cols-2">
        <Skeleton className="h-24" />
        <Skeleton className="h-24" />
      </div>
    </div>
  );
}

function LocationChip({ location, review }: { location: string; review: ReviewDetail }) {
  const { t } = useI18n();
  const r = resolveLocation(location, review);
  const cls = "inline-flex max-w-full items-center gap-1.5 rounded-lg border border-line-strong bg-surface-2/70 px-2 py-1 font-mono text-[11.5px] text-fg-muted";
  if (!r.to) return <span className={cls} dir="ltr"><span className="truncate">{r.label}</span></span>;
  return (
    <Link to={r.to} title={t("explain.open_location")} className={cn(cls, "transition-colors hover:border-brand/50 hover:text-brand")} dir="ltr">
      <FileCode2 className="size-3 shrink-0" aria-hidden />
      <span className="truncate">{r.label}</span>
    </Link>
  );
}

function RiskItem({ risk, review }: { risk: ExplanationRisk; review: ReviewDetail }) {
  return (
    <div className="rounded-xl border border-line bg-surface-2/50 p-3.5">
      <div className="flex flex-wrap items-center gap-x-2.5 gap-y-1.5">
        <SeverityBadge severity={risk.severity} size="sm" />
        <h4 className="min-w-0 text-[14px] font-semibold leading-snug" dir="auto"><RichText text={risk.title} /></h4>
      </div>
      <p className="mt-2 text-[13.5px] leading-relaxed text-fg-muted" dir="auto"><RichText text={risk.detail} /></p>
      {risk.location && <div className="mt-2.5"><LocationChip location={risk.location} review={review} /></div>}
    </div>
  );
}

function SectionTitle({ icon, children, aside }: { icon: React.ReactNode; children: React.ReactNode; aside?: React.ReactNode }) {
  return (
    <div className="mb-3 flex items-center gap-2">
      <span className="text-brand">{icon}</span>
      <h3 className="font-display text-[14.5px] font-semibold tracking-tight">{children}</h3>
      {aside && <span className="ms-auto text-xs text-fg-subtle">{aside}</span>}
    </div>
  );
}

function Checklist({ items, reviewId }: { items: string[]; reviewId: string }) {
  const { t } = useI18n();
  const key = `cg.checklist.${reviewId}`;
  const [done, setDone] = useState<Record<string, boolean>>(() => lsRead(key, {}));
  const toggle = (item: string) =>
    setDone((d) => {
      const next = { ...d, [item]: !d[item] };
      lsWrite(key, next);
      return next;
    });
  const count = items.filter((i) => done[i]).length;
  return (
    <div>
      <SectionTitle icon={<ListChecks className="size-4" />} aside={t("explain.progress", { done: count, total: items.length })}>
        {t("explain.checklist")}
      </SectionTitle>
      <div className="mb-3 h-1 overflow-hidden rounded-full bg-fg/7">
        <motion.div className="brand-gradient h-full rounded-full" animate={{ width: `${items.length ? (count / items.length) * 100 : 0}%` }} transition={{ type: "spring", stiffness: 200, damping: 26 }} />
      </div>
      <ul className="space-y-1">
        {items.map((item) => {
          const on = !!done[item];
          return (
            <li key={item}>
              <button
                type="button"
                role="checkbox"
                aria-checked={on}
                onClick={() => toggle(item)}
                className="group flex w-full items-start gap-3 rounded-xl px-2.5 py-2 text-start transition-colors hover:bg-fg/5"
              >
                <span
                  className={cn(
                    "mt-0.5 grid size-[18px] shrink-0 place-items-center rounded-md border transition-colors",
                    on ? "brand-gradient border-transparent text-on-brand" : "border-line-strong bg-surface-2 group-hover:border-brand/60",
                  )}
                >
                  {on && <Check className="size-3" strokeWidth={3} />}
                </span>
                <span className={cn("text-[13.5px] leading-relaxed transition-colors", on ? "text-fg-subtle line-through decoration-fg-subtle/50" : "text-fg")} dir="auto">
                  <RichText text={item} />
                </span>
              </button>
            </li>
          );
        })}
      </ul>
    </div>
  );
}

export function ExplanationCard({ review }: { review: ReviewDetail }) {
  const { t, lang, fmt } = useI18n();
  const q = useExplanation(review.id, lang);
  const gen = useGenerateExplanation(review.id, lang);
  const requested = useRef<string | null>(null);
  const mutate = gen.mutate;

  // Generate once per (review, language) when nothing is cached yet.
  useEffect(() => {
    const key = `${review.id}:${lang}`;
    if (q.isSuccess && q.data === null && requested.current !== key) {
      requested.current = key;
      mutate(false);
    }
  }, [q.isSuccess, q.data, review.id, lang, mutate]);

  const data = q.data ?? null;
  const exp = data?.content;
  const regenerating = gen.isPending && !!data;
  const waiting = !data && !q.isError && !gen.isError;
  const ms = data?.latency_ms;
  const providerInfo = providerText(t, data?.provider ?? "offline", data?.model ?? "");

  const action = useMemo(
    () => (
      <div className="flex shrink-0 items-center gap-2">
        {data && (
          <Badge tone={providerInfo.live ? BRAND : NEUTRAL} title={providerInfo.hint}>
            {providerInfo.label}
          </Badge>
        )}
        <Button
          variant="ghost" size="icon-sm" onClick={() => mutate(true)} disabled={gen.isPending || waiting}
          aria-label={t("action.regenerate")} title={t("action.regenerate")}
        >
          <RefreshCw className={cn("size-4", regenerating && "animate-spin")} />
        </Button>
      </div>
    ),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [data, gen.isPending, waiting, regenerating, mutate, t, providerInfo.label],
  );

  return (
    <Card className="overflow-hidden">
      <CardHeader icon={<MessageSquareText className="size-[18px]" />} title={t("explain.title")} subtitle={t("explain.subtitle")} action={action} />

      {q.isError && <ErrorState error={q.error} onRetry={() => q.refetch()} className="py-10" />}
      {gen.isError && !data && <ErrorState error={gen.error} onRetry={() => mutate(true)} className="py-10" />}
      {waiting && <WritingState />}

      {exp && (
        <motion.div initial={{ opacity: 0 }} animate={{ opacity: regenerating ? 0.55 : 1 }} transition={{ duration: 0.3 }} className="space-y-7 px-5 pb-6 pt-5">
          <div>
            <p className="font-display text-[19px] font-semibold leading-snug tracking-tight sm:text-[21px]" dir="auto">
              <span>{stripCode(exp.headline)}</span>
            </p>
            <p className="mt-3 text-[14.5px] leading-[1.75] text-fg-muted" dir="auto"><RichText text={exp.summary} /></p>
          </div>

          {data?.note && (
            <div className="flex items-start gap-2.5 rounded-xl border border-medium/30 bg-medium/10 px-3.5 py-2.5 text-[13px] text-medium">
              <AlertCircle className="mt-0.5 size-4 shrink-0" aria-hidden />
              <span dir="auto"><strong className="font-semibold">{t("explain.notice")}:</strong> {data.note}</span>
            </div>
          )}

          {exp.risks.length > 0 && (
            <div>
              <SectionTitle icon={<AlertCircle className="size-4" />}>{t("explain.risks")}</SectionTitle>
              <ul className="grid gap-2.5">
                {exp.risks.map((r, i) => (
                  <motion.li key={`${r.title}-${i}`} initial={false} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.05 * i, duration: 0.35 }}>
                    <RiskItem risk={r} review={review} />
                  </motion.li>
                ))}
              </ul>
            </div>
          )}

          <div className="grid gap-7 sm:grid-cols-2">
            {exp.what_changed.length > 0 && (
              <div>
                <SectionTitle icon={<Wrench className="size-4" />}>{t("explain.what")}</SectionTitle>
                <ul className="space-y-2.5">
                  {exp.what_changed.map((w, i) => (
                    <li key={i} className="flex gap-2.5 text-[13.5px] leading-relaxed" dir="auto">
                      <span className="brand-gradient mt-[9px] size-1.5 shrink-0 rounded-full" aria-hidden />
                      <span className="text-fg-muted"><RichText text={w} /></span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
            {exp.suggested_tests.length > 0 && (
              <div>
                <SectionTitle icon={<FlaskConical className="size-4" />}>{t("explain.tests")}</SectionTitle>
                <ul className="space-y-2.5">
                  {exp.suggested_tests.map((s, i) => (
                    <li key={i} className="flex gap-2.5 text-[13.5px] leading-relaxed" dir="auto">
                      <FlaskConical className="mt-0.5 size-3.5 shrink-0 text-fg-subtle" aria-hidden />
                      <span className="text-fg-muted"><RichText text={s} /></span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>

          {exp.review_checklist.length > 0 && <Checklist items={exp.review_checklist} reviewId={review.id} />}

          <div className="flex items-start gap-2.5 border-t border-line pt-4 text-[12.5px] leading-relaxed text-fg-subtle">
            <Info className="mt-0.5 size-3.5 shrink-0" aria-hidden />
            <p dir="auto">
              <RichText text={exp.confidence_note} />
              {data && (
                <span className="ms-2 whitespace-nowrap opacity-80">
                  · {t("explain.generated", { when: fmt.relative(data.created_at) })}
                  {providerInfo.live && ms ? ` · ${(ms / 1000).toFixed(1)}s` : ""}
                </span>
              )}
            </p>
          </div>
        </motion.div>
      )}
    </Card>
  );
}
