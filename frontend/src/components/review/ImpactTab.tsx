import { useCallback, useMemo, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { AnimatePresence, motion } from "motion/react";
import { Boxes, GitBranch, Network, TriangleAlert, Unplug } from "lucide-react";
import type { ReviewDetail } from "@/api/types";
import { useFindings, useGraph } from "@/api/hooks";
import { Card } from "@/components/ui/Card";
import { CountUp } from "@/components/ui/CountUp";
import { EmptyState, ErrorState, Skeleton } from "@/components/ui/Feedback";
import { Chip } from "@/components/ui/Field";
import { useI18n } from "@/i18n";
import { cn } from "@/lib/cn";
import { parseReviewLocation } from "@/lib/reviewNav";
import { NEUTRAL, SEV, SYMBOL_STATUS, type Tone } from "@/lib/styles";
import { useMediaQuery } from "@/lib/useMediaQuery";
import { ImpactGraph } from "./ImpactGraph";
import { ImpactLists } from "./ImpactLists";
import { NodePanel } from "./NodePanel";
import { filterGraph, type GraphOptions } from "./impactHelpers";

function Stat({ icon, label, value, tone, hint }: { icon: React.ReactNode; label: string; value: number; tone: Tone; hint?: string }) {
  return (
    <div className="card flex items-center gap-3.5 p-4" title={hint}>
      <span className={cn("grid size-11 shrink-0 place-items-center rounded-2xl border", tone.bg, tone.border, tone.text)}>{icon}</span>
      <div className="min-w-0">
        <div className="font-display text-[26px] font-semibold leading-none tracking-tight tabular"><CountUp value={value} duration={0.8} /></div>
        <div className="mt-1.5 line-clamp-2 text-[13px] leading-snug text-fg-muted">{label}</div>
      </div>
    </div>
  );
}

function Legend() {
  const { t } = useI18n();
  const node = (tone: Tone, label: string, dashed = false) => (
    <span className="inline-flex items-center gap-1.5 text-[12px] text-fg-muted">
      <span className={cn("size-3 rounded-[5px] border", tone.bg, tone.border, dashed && "border-dashed")} />{label}
    </span>
  );
  const edge = (style: React.CSSProperties, label: string) => (
    <span className="inline-flex items-center gap-1.5 text-[12px] text-fg-muted">
      <svg width="26" height="8" aria-hidden><line x1="1" y1="4" x2="25" y2="4" strokeWidth="2" strokeLinecap="round" style={style} /></svg>{label}
    </span>
  );
  return (
    <div className="flex flex-wrap items-center gap-x-5 gap-y-2 border-t border-line px-4 py-3">
      {node(SYMBOL_STATUS.added, t("sym.added"))}
      {node(SYMBOL_STATUS.modified, t("sym.modified"))}
      {node(SYMBOL_STATUS.removed, t("sym.removed"))}
      {node(SYMBOL_STATUS.renamed, t("sym.renamed"))}
      {node(SEV.high, t("impact.legend.impacted"))}
      {node(NEUTRAL, t("impact.node.dependency"), true)}
      <span className="hidden h-4 w-px bg-line-strong sm:block" />
      {edge({ stroke: "var(--fg-subtle)" }, t("impact.edge.calls"))}
      {edge({ stroke: "var(--fg-subtle)", strokeDasharray: "4 4" }, t("impact.edge.uses"))}
      {edge({ stroke: "var(--tok-keyword)" }, t("impact.edge.inherits"))}
      {edge({ stroke: "var(--critical)", strokeDasharray: "5 4" }, t("impact.edge.broken"))}
    </div>
  );
}

export default function ImpactTab({ review }: { review: ReviewDetail }) {
  const { t } = useI18n();
  const [sp, setSp] = useSearchParams();
  const loc = parseReviewLocation(sp);
  const wide = useMediaQuery("(min-width: 1024px)");
  const graphQ = useGraph(review.id);
  const findingsQ = useFindings(review.id, { lifecycle: ["introduced"] });
  const [opts, setOpts] = useState<GraphOptions>({ showDependencies: true, showLowConfidence: true, onlyBroken: false });

  const graph = graphQ.data;
  const filtered = useMemo(() => (graph ? filterGraph(graph, opts) : null), [graph, opts]);
  const graphIds = useMemo(() => new Set(graph?.nodes.map((n) => n.id) ?? []), [graph]);

  const select = useCallback(
    (id: string | null) =>
      setSp(
        (prev) => {
          const next = new URLSearchParams(prev);
          if (id) next.set("node", id);
          else next.delete("node");
          return next;
        },
        { replace: true },
      ),
    [setSp],
  );

  const toggle = (k: keyof GraphOptions) => setOpts((o) => ({ ...o, [k]: !o[k] }));

  if (graphQ.isPending) {
    return (
      <div className="flex flex-col gap-5" aria-busy>
        <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">{Array.from({ length: 4 }, (_, i) => <Skeleton key={i} className="h-[76px] rounded-2xl" />)}</div>
        <Skeleton className="h-[560px] rounded-2xl" />
      </div>
    );
  }
  if (graphQ.isError || !graph || !filtered) return <div className="card"><ErrorState error={graphQ.error} onRetry={() => void graphQ.refetch()} /></div>;

  const changedCount = graph.nodes.filter((n) => n.role === "changed").length;
  const depCount = graph.nodes.filter((n) => n.role === "dependency").length;
  const brokenCount = review.impact.broken.length;
  const empty = graph.nodes.length === 0;
  const selectedId = loc.node ?? null;

  return (
    <div className="flex flex-col gap-5">
      <div className="grid grid-cols-2 gap-3 sm:gap-4 lg:grid-cols-4">
        <Stat icon={<GitBranch className="size-5" />} label={t("impact.stat.changed")} value={changedCount} tone={SYMBOL_STATUS.modified} />
        <Stat icon={<Boxes className="size-5" />} label={t("impact.stat.impacted")} value={review.metrics.impacted_count} tone={SEV.high} hint={t("impact.stat.impacted.hint")} />
        <Stat icon={<Unplug className="size-5" />} label={t("impact.stat.dependencies")} value={depCount} tone={NEUTRAL} />
        <Stat icon={<TriangleAlert className="size-5" />} label={t("impact.stat.broken")} value={brokenCount} tone={brokenCount ? SEV.critical : SYMBOL_STATUS.added} />
      </div>

      {empty ? (
        <Card>
          <EmptyState
            icon={<Network className="size-6" />}
            title={t("impact.empty.title")}
            body={review.metrics.symbols_changed === 0 ? t("impact.empty.cosmetic") : t("impact.empty.nolinks")}
          />
        </Card>
      ) : (
        <Card className="overflow-hidden" id="impact-graph">
          <div className="flex flex-wrap items-center justify-between gap-3 px-4 py-3.5 sm:px-5">
            <div>
              <h2 className="font-display text-[15px] font-semibold tracking-tight">{t("impact.graph.title")}</h2>
              <p className="mt-0.5 text-[13px] text-fg-muted">{t("impact.graph.subtitle")}</p>
              <p className="mt-1 hidden text-xs text-fg-subtle sm:block">{t("impact.graph.hint")}</p>
            </div>
            <div className="flex flex-wrap gap-2" role="group" aria-label={t("impact.filters.label")}>
              <Chip active={opts.showDependencies} onClick={() => toggle("showDependencies")}>{t("impact.filters.dependencies")}</Chip>
              <Chip active={opts.showLowConfidence} onClick={() => toggle("showLowConfidence")}>{t("impact.filters.low")}</Chip>
              {brokenCount > 0 && <Chip active={opts.onlyBroken} onClick={() => toggle("onlyBroken")} count={brokenCount}>{t("impact.filters.only_broken")}</Chip>}
            </div>
          </div>

          {graph.truncated && (
            <p className="mx-4 mb-3 rounded-xl border border-medium/30 bg-medium/10 px-3.5 py-2 text-[13px] text-medium sm:mx-5" role="status">
              {t("impact.graph.truncated", { shown: graph.nodes.length, total: graph.total_nodes })}
            </p>
          )}

          <div className="grid border-t border-line lg:grid-cols-[minmax(0,1fr)_360px]">
            <div className="relative">
              {filtered.nodes.length === 0 ? (
                <div className="grid h-[420px] place-items-center text-sm text-fg-muted">{t("impact.graph.nothing_visible")}</div>
              ) : (
                <ImpactGraph graph={filtered} selected={selectedId} onSelect={select} className="relative h-[480px] sm:h-[620px]" />
              )}
            </div>
            {wide && (
              <aside className="h-[620px] border-s border-line bg-surface/40" aria-label={t("impact.panel.label")}>
                <NodePanel review={review} graph={graph} nodeId={selectedId} findings={findingsQ.data?.items ?? []} onSelect={select} />
              </aside>
            )}
          </div>
          <Legend />
        </Card>
      )}

      {/* Mobile: the node panel becomes a bottom sheet */}
      <AnimatePresence>
        {!wide && !empty && selectedId && (
          <motion.aside
            key="sheet"
            initial={{ y: "100%" }} animate={{ y: 0 }} exit={{ y: "100%" }} transition={{ type: "spring", stiffness: 380, damping: 38 }}
            className="glass fixed inset-x-0 bottom-0 z-[60] max-h-[74vh] overflow-hidden rounded-b-none rounded-t-3xl border-b-0"
            aria-label={t("impact.panel.label")}
          >
            <div className="mx-auto mt-2 h-1 w-10 rounded-full bg-line-strong" aria-hidden />
            <div className="h-[calc(74vh-0.75rem)] max-h-[calc(74vh-0.75rem)]">
              <NodePanel review={review} graph={graph} nodeId={selectedId} findings={findingsQ.data?.items ?? []} onSelect={select} />
            </div>
          </motion.aside>
        )}
      </AnimatePresence>

      <ImpactLists review={review} graphIds={graphIds} selected={selectedId} onSelect={select} />
    </div>
  );
}
