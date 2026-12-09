import type { ReactNode } from "react";
import type { ReviewDetail } from "@/api/types";
import { CountUp } from "@/components/ui/CountUp";
import { useI18n } from "@/i18n";
import { cn } from "@/lib/cn";
import { NEUTRAL, RISK, SEV, type Tone } from "@/lib/styles";

interface Tile {
  key: string;
  label: string;
  value: ReactNode;
  sub: ReactNode;
  tone: Tone;
  /** Tint the tile when the value is non-zero (warnings). */
  alert?: boolean;
}

export function KpiTiles({ review }: { review: ReviewDetail }) {
  const { t } = useI18n();
  const m = review.metrics;

  const tiles: Tile[] = [
    { key: "files", label: t("overview.kpi.files"), value: <CountUp value={m.files_changed} />, sub: t("overview.kpi.files.sub", { total: m.files_total }), tone: NEUTRAL },
    {
      key: "lines", label: t("overview.kpi.lines"), tone: NEUTRAL,
      value: (
        <span dir="ltr" className="inline-flex items-baseline gap-2">
          <span className="text-add">+<CountUp value={m.lines_added} /></span>
          <span className="text-del text-[0.7em]">−<CountUp value={m.lines_removed} /></span>
        </span>
      ),
      sub: t("unit.lines", { count: m.lines_added + m.lines_removed }),
    },
    {
      key: "symbols", label: t("overview.kpi.symbols"), value: <CountUp value={m.symbols_changed} />, tone: SEV.medium,
      sub: t("overview.kpi.symbols.sub", { added: m.symbols_added, modified: m.symbols_modified, removed: m.symbols_removed }),
    },
    { key: "impacted", label: t("overview.kpi.impacted"), value: <CountUp value={m.impacted_count} />, sub: t("overview.kpi.impacted.sub"), tone: SEV.medium, alert: m.impacted_count > 0 },
    { key: "broken", label: t("overview.kpi.broken"), value: <CountUp value={m.broken_count} />, sub: t("overview.kpi.broken.sub"), tone: SEV.critical, alert: m.broken_count > 0 },
    { key: "introduced", label: t("overview.kpi.introduced"), value: <CountUp value={m.findings_introduced} />, sub: t("overview.kpi.introduced.sub"), tone: SEV.high, alert: m.findings_introduced > 0 },
    { key: "resolved", label: t("overview.kpi.resolved"), value: <CountUp value={m.findings_resolved} />, sub: t("overview.kpi.resolved.sub"), tone: RISK.low, alert: m.findings_resolved > 0 },
  ];

  // One strip of figures with hairline dividers; a figure only takes a colour when it needs attention.
  return (
    <dl className="card grid grid-cols-2 gap-px overflow-hidden bg-line sm:grid-cols-4 xl:grid-cols-7">
      {tiles.map((tile) => (
        <div key={tile.key} className="flex flex-col bg-surface px-4 py-4">
          <dt className="order-2 mt-2 text-[13px] font-medium text-fg">{tile.label}</dt>
          <dd className={cn("order-1 font-display text-[30px] font-semibold leading-none tabular", tile.alert && tile.tone.text)}>{tile.value}</dd>
          <dd className="order-3 mt-0.5 text-xs leading-snug text-fg-subtle">{tile.sub}</dd>
        </div>
      ))}
    </dl>
  );
}
