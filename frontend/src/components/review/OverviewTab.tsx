import { motion } from "motion/react";
import { AlertTriangle } from "lucide-react";
import type { ReviewDetail } from "@/api/types";
import { useI18n } from "@/i18n";
import { ExplanationCard } from "./ExplanationCard";
import { FocusList } from "./FocusList";
import { KpiTiles } from "./KpiTiles";
import { BrokenRefsCard, CleanCard, DepsCard, RunComparisonCard } from "./OverviewCards";
import { RiskHero } from "./RiskHero";

export default function OverviewTab({ review }: { review: ReviewDetail }) {
  const { t } = useI18n();
  const syntaxErrors = review.files.filter((f) => f.has_syntax_error).length;
  const clean = review.focus.length === 0 && review.impact.broken.length === 0 && review.metrics.findings_introduced === 0;

  return (
    <div className="space-y-6">
      {syntaxErrors > 0 && (
        <div className="flex items-start gap-2.5 rounded-2xl border border-high/30 bg-high/10 px-4 py-3 text-[13.5px] text-high">
          <AlertTriangle className="mt-0.5 size-4 shrink-0" aria-hidden />
          <span>{t("overview.syntax_error", { count: syntaxErrors })}</span>
        </div>
      )}

      <motion.div initial={false} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.5, ease: [0.22, 1, 0.36, 1] }}>
        <RiskHero review={review} />
      </motion.div>

      <RunComparisonCard review={review} />

      <KpiTiles review={review} />

      <div className="grid items-start gap-6 xl:grid-cols-[minmax(0,1.35fr)_minmax(0,1fr)]">
        <motion.div initial={false} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.15, duration: 0.5, ease: [0.22, 1, 0.36, 1] }}>
          <ExplanationCard review={review} />
        </motion.div>
        <motion.div className="space-y-6" initial={false} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.25, duration: 0.5, ease: [0.22, 1, 0.36, 1] }}>
          {clean ? <CleanCard review={review} /> : <FocusList review={review} />}
          <BrokenRefsCard review={review} />
          <DepsCard review={review} />
        </motion.div>
      </div>
    </div>
  );
}
