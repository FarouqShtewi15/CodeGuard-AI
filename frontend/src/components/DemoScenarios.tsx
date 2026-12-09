import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { motion } from "motion/react";
import { ArrowRight, FileCode2, FlaskConical } from "lucide-react";
import { Button } from "@/components/ui/Button";
import { Badge } from "@/components/ui/Badge";
import { Skeleton } from "@/components/ui/Feedback";
import { useToast } from "@/components/ui/Toast";
import { api } from "@/api/client";
import { useCreateReview, useSamples } from "@/api/hooks";
import type { SampleSummary } from "@/api/types";
import { useI18n } from "@/i18n";
import { BRAND, NEUTRAL, RISK, SEV, type Tone } from "@/lib/styles";
import { errorMessage } from "@/components/ui/Feedback";

const TAG_TONE: Record<string, Tone> = {
  "high-risk": SEV.high, critical: SEV.critical, "breaking-change": SEV.high, security: SEV.critical,
  "low-risk": RISK.low, "good-change": RISK.low, cosmetic: BRAND, "no-op": NEUTRAL,
};

/** Runs a demo scenario end to end: fetch its files, create the review, open it. */
export function useRunDemo() {
  const navigate = useNavigate();
  const toast = useToast();
  const { t } = useI18n();
  const create = useCreateReview();
  const [busy, setBusy] = useState<string | null>(null);
  const run = async (id: string, title?: string) => {
    setBusy(id);
    try {
      const sample = await api.sample(id);
      const review = await create.mutateAsync({ title: title ?? sample.title, files: sample.files });
      navigate(`/reviews/${review.id}`);
    } catch (e) {
      toast({ tone: "error", title: t("demo.failed"), description: errorMessage(e, t) });
      setBusy(null);
    }
  };
  return { run, busy };
}

export function DemoScenarios({ onPick, pickLabel, columns = 2 }: { onPick?: (s: SampleSummary) => void; pickLabel?: string; columns?: 1 | 2 | 3 }) {
  const { t, lang, isRtl } = useI18n();
  const { data, isLoading } = useSamples();
  const { run, busy } = useRunDemo();

  const grid = columns === 3 ? "md:grid-cols-2 xl:grid-cols-3" : columns === 2 ? "md:grid-cols-2" : "";
  if (isLoading || !data) {
    return (
      <div className={`grid gap-4 ${grid}`}>
        {[0, 1, 2, 3].slice(0, columns === 1 ? 2 : 4).map((i) => <Skeleton key={i} className="h-44 rounded-2xl" />)}
      </div>
    );
  }
  return (
    <div className={`grid gap-4 ${grid}`}>
      {data.map((s) => (
        <motion.article
          key={s.id}
          className="card group relative flex flex-col overflow-hidden p-5 transition-colors hover:border-line-strong"
        >
          <div className="relative flex items-start gap-3">
            <span className="grid size-10 shrink-0 place-items-center rounded-xl border border-line bg-surface-2 text-brand"><FlaskConical className="size-5" /></span>
            <div className="min-w-0">
              <h3 className="font-display text-[15.5px] font-semibold leading-snug tracking-tight">{lang === "ar" ? s.title_ar : s.title}</h3>
              <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
                {s.tags.slice(0, 3).map((tag) => <Badge key={tag} tone={TAG_TONE[tag] ?? NEUTRAL} size="sm">{tag}</Badge>)}
                <span className="inline-flex items-center gap-1 text-xs text-fg-subtle"><FileCode2 className="size-3.5" />{t("demo.files", { count: s.files_count })}</span>
              </div>
            </div>
          </div>
          <p className="relative mt-3.5 flex-1 text-[13.5px] leading-relaxed text-fg-muted">{lang === "ar" ? s.description_ar : s.description}</p>
          <div className="relative mt-4">
            {onPick ? (
              <Button variant="secondary" size="sm" onClick={() => onPick(s)}>{pickLabel}</Button>
            ) : (
              <Button variant="primary" size="sm" loading={busy === s.id} disabled={busy !== null} onClick={() => void run(s.id)}>
                {busy === s.id ? t("demo.running") : t("demo.run")}
                {busy !== s.id && <ArrowRight className="size-4 rtl:-scale-x-100" />}
              </Button>
            )}
          </div>
          <span className="sr-only">{isRtl ? "rtl" : "ltr"}</span>
        </motion.article>
      ))}
    </div>
  );
}
