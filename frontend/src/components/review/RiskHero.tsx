import { motion } from "motion/react";
import { Eye, Info, OctagonX, ScanSearch, ShieldCheck, type LucideIcon } from "lucide-react";
import type { Recommendation, ReviewDetail, RiskComponent } from "@/api/types";
import { RiskGauge } from "@/components/ui/Gauge";
import { useI18n, type TKey } from "@/i18n";
import { cn } from "@/lib/cn";
import { RISK, SEV, type Tone } from "@/lib/styles";

const REC_ICON: Record<Recommendation, LucideIcon> = {
  approve: ShieldCheck,
  review: Eye,
  careful_review: ScanSearch,
  block: OctagonX,
};

/** Theoretical maximum each component can contribute (mirrors backend/app/analysis/risk.py). */
const COMP_MAX: Record<RiskComponent["key"], number> = {
  findings: 55,
  breaking: 25,
  blast_radius: 20,
  capabilities: 8,
  size: 10,
  resolved: 10,
};
const COMP_TONE: Record<RiskComponent["key"], Tone> = {
  findings: SEV.high,
  breaking: SEV.critical,
  blast_radius: SEV.medium,
  capabilities: SEV.low,
  size: SEV.info,
  resolved: RISK.low,
};
const COMP_ORDER: RiskComponent["key"][] = ["findings", "breaking", "blast_radius", "capabilities", "size", "resolved"];

function useComponentDetail() {
  const { t, td, fmt } = useI18n();
  return (c: RiskComponent): string => {
    const d = c.detail as Record<string, unknown>;
    const n = (k: string) => Number(d[k] ?? 0);
    switch (c.key) {
      case "findings":
        return n("introduced") ? t("overview.detail.findings", { count: n("introduced"), critical: n("critical"), high: n("high") }) : t("overview.detail.none");
      case "breaking":
        return n("broken") ? t("overview.detail.breaking", { count: n("broken") }) : t("overview.detail.none");
      case "blast_radius": {
        if (!n("impacted") && !n("public_signature_changes")) return t("overview.detail.none");
        const base = n("impacted") ? t("overview.detail.blast", { count: n("impacted") }) : "";
        const sigs = n("public_signature_changes") ? t("overview.detail.blast_sigs", { count: n("public_signature_changes") }) : "";
        return [base, sigs].filter(Boolean).join(" · ");
      }
      case "capabilities": {
        const added = (d.added as string[] | undefined) ?? [];
        return added.length ? t("overview.detail.capabilities", { list: fmt.list(added.map((a) => td(`cap.${a}`))) }) : t("overview.detail.none");
      }
      case "size":
        return [t("overview.detail.size", { count: n("lines_changed") }), n("complexity_delta") ? t("overview.detail.complexity", { count: n("complexity_delta") }) : ""]
          .filter(Boolean)
          .join(" · ");
      case "resolved":
        return n("resolved") ? t("overview.detail.resolved", { count: n("resolved") }) : t("overview.detail.none");
    }
  };
}

function BreakdownRow({ c, index }: { c: RiskComponent; index: number }) {
  const { td, fmt } = useI18n();
  const detail = useComponentDetail()(c);
  const tone = COMP_TONE[c.key];
  const negative = c.points < 0;
  const pct = Math.min(100, (Math.abs(c.points) / COMP_MAX[c.key]) * 100);
  const idle = Math.abs(c.points) < 0.05;
  return (
    <li className="group">
      <div className="mb-1.5 flex items-baseline justify-between gap-3">
        <span className="text-[13.5px] font-medium text-fg">{td(`overview.comp.${c.key}`)}</span>
        <span className={cn("tabular font-display text-[13px] font-semibold", idle ? "text-fg-subtle" : tone.text)} dir="ltr">
          {negative ? "−" : idle ? "" : "+"}
          {fmt.number(Math.abs(c.points), { maximumFractionDigits: 1, minimumFractionDigits: 0 })}
        </span>
      </div>
      <div className="h-2 overflow-hidden rounded-full bg-fg/7" role="presentation">
        <motion.div
          className="h-full rounded-full"
          style={{ background: idle ? "transparent" : `linear-gradient(90deg, color-mix(in oklab, ${tone.css} 55%, transparent), ${tone.css})` }}
          initial={{ width: 0 }}
          animate={{ width: `${idle ? 0 : Math.max(pct, 3)}%` }}
          transition={{ duration: 0.9, delay: 0.15 + index * 0.07, ease: [0.22, 1, 0.36, 1] }}
        />
      </div>
      <p className="mt-1.5 text-[12.5px] leading-snug text-fg-subtle">{detail}</p>
    </li>
  );
}

export function RiskHero({ review }: { review: ReviewDetail }) {
  const { t, td } = useI18n();
  const { risk } = review;
  const tone = RISK[risk.level];
  const RecIcon = REC_ICON[risk.recommendation];
  const comps = COMP_ORDER.map((k) => risk.components.find((c) => c.key === k)).filter((c): c is RiskComponent => !!c);

  return (
    <section className="card relative overflow-hidden" aria-label={t("risk.label")}>
      <div className="relative grid gap-8 p-6 sm:p-8 md:grid-cols-[auto_minmax(0,1fr)] md:gap-12">
        <div className="flex flex-col items-center gap-5">
          <RiskGauge score={risk.score} level={risk.level} size={232} label={t(`risk.${risk.level}`)} />
          <motion.div
            initial={false} animate={{ opacity: 1, y: 0 }} transition={{ delay: 0.5, duration: 0.4 }}
            className={cn("flex w-full max-w-[300px] items-start gap-3 rounded-2xl border p-3.5", tone.bg, tone.border)}
          >
            <RecIcon className={cn("mt-0.5 size-5 shrink-0", tone.text)} aria-hidden />
            <div>
              <div className={cn("font-display text-[15px] font-semibold leading-tight", tone.text)}>{t(`rec.${risk.recommendation}`)}</div>
              <p className="mt-1 text-[12.5px] leading-snug text-fg-muted">{td(`overview.rec.${risk.recommendation}.desc`)}</p>
            </div>
          </motion.div>
        </div>

        <div className="min-w-0">
          <h2 className="font-display text-lg font-semibold tracking-tight">{t("overview.breakdown.title")}</h2>
          <p className="mt-0.5 text-[13.5px] text-fg-muted">{t("overview.breakdown.subtitle")}</p>
          <ul className="mt-5 grid gap-x-8 gap-y-5 sm:grid-cols-2">
            {comps.map((c, i) => (
              <BreakdownRow key={c.key} c={c} index={i} />
            ))}
          </ul>
          {risk.floor_reason && (
            <div className={cn("mt-5 flex items-start gap-2.5 rounded-xl border px-3.5 py-2.5 text-[13px]", tone.bg, tone.border, tone.text)}>
              <Info className="mt-0.5 size-4 shrink-0" aria-hidden />
              <span>{td(`overview.floor.${risk.floor_reason}` as TKey)}</span>
            </div>
          )}
          <p className="mt-4 text-xs leading-relaxed text-fg-subtle">{t("overview.score_hint")}</p>
        </div>
      </div>
    </section>
  );
}
