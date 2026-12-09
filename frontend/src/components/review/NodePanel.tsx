import { useMemo } from "react";
import { Link } from "react-router-dom";
import { ArrowRight, ChevronRight, ExternalLink, MousePointerClick, ShieldAlert, TriangleAlert, X } from "lucide-react";
import type { Finding, Graph, GraphEdge, GraphNode, ImpactedSymbol, ReviewDetail } from "@/api/types";
import { useFile, useRules } from "@/api/hooks";
import { Badge, SeverityBadge } from "@/components/ui/Badge";
import { Button } from "@/components/ui/Button";
import { CodeBlock } from "@/components/ui/CodeBlock";
import { Skeleton } from "@/components/ui/Feedback";
import { useI18n } from "@/i18n";
import { cn } from "@/lib/cn";
import { reviewUrl } from "@/lib/reviewNav";
import { NEUTRAL, SEV, SYMBOL_STATUS } from "@/lib/styles";
import { defString, kindIcon, shortId } from "./changeHelpers";
import { InlineText } from "./InlineText";
import { localMessage } from "@/lib/localMessage";

interface Props {
  review: ReviewDetail;
  graph: Graph;
  nodeId: string | null;
  findings: Finding[];
  onSelect: (id: string | null) => void;
}

const Section = ({ title, children, className }: { title: string; children: React.ReactNode; className?: string }) => (
  <section className={cn("border-t border-line px-4 py-3.5", className)}>
    <h4 className="mb-2 text-[12px] font-semibold text-fg-subtle">{title}</h4>
    {children}
  </section>
);

export function NodePanel({ review, graph, nodeId, findings, onSelect }: Props) {
  const { t } = useI18n();
  const byId = useMemo(() => new Map(graph.nodes.map((n) => [n.id, n])), [graph.nodes]);
  const node = nodeId ? byId.get(nodeId) : undefined;

  if (!node) return <EmptyPanel review={review} byId={byId} onSelect={onSelect} />;
  return <NodeDetail key={node.id} review={review} graph={graph} node={node} byId={byId} findings={findings} onSelect={onSelect} t={t} />;
}

// ---------------------------------------------------------------- nothing selected

function EmptyPanel({ review, byId, onSelect }: { review: ReviewDetail; byId: Map<string, GraphNode>; onSelect: (id: string | null) => void }) {
  const { t, lang } = useI18n();
  const broken = review.impact.broken;
  return (
    <div className="flex h-full flex-col">
      <div className="flex flex-col items-center gap-3 px-6 py-8 text-center">
        <div className="grid size-12 place-items-center rounded-2xl border border-line bg-surface-2 text-brand"><MousePointerClick className="size-6" /></div>
        <h3 className="font-display text-[15px] font-semibold">{t("impact.panel.empty.title")}</h3>
        <p className="text-[13px] leading-relaxed text-fg-muted">{t("impact.panel.empty.body")}</p>
      </div>
      {broken.length > 0 && (
        <Section title={t("impact.panel.broken_here")}>
          <ul className="flex flex-col gap-1.5">
            {broken.slice(0, 4).map((b, i) => (
              <li key={i}>
                <button type="button" onClick={() => onSelect(byId.has(b.caller) ? b.caller : byId.has(b.target) ? b.target : null)} className="flex w-full items-start gap-2 rounded-lg px-2 py-1.5 text-start text-[13px] hover:bg-fg/6">
                  <TriangleAlert className="mt-0.5 size-3.5 shrink-0 text-critical" />
                  <span className="min-w-0"><span className="block truncate font-mono text-fg" dir="ltr">{shortId(b.caller)}</span><span className="block text-xs text-fg-muted"><InlineText text={localMessage(lang, b.detail, b.detail_ar)} /></span></span>
                </button>
              </li>
            ))}
          </ul>
        </Section>
      )}
    </div>
  );
}

// ------------------------------------------------------------------ node selected

function NodeDetail({
  review, graph, node, byId, findings, onSelect, t,
}: { review: ReviewDetail; graph: Graph; node: GraphNode; byId: Map<string, GraphNode>; findings: Finding[]; onSelect: (id: string | null) => void; t: ReturnType<typeof useI18n>["t"] }) {
  const { td, lang } = useI18n();
  const { data: rules } = useRules();
  const Icon = kindIcon(node.kind);
  const changed = node.role === "changed";
  const tone = changed ? SYMBOL_STATUS[node.status] : node.role === "impacted" ? SEV.high : NEUTRAL;

  const fileSummary = review.files.find((f) => f.path === node.file);
  const fileQ = useFile(review.id, changed ? fileSummary?.id : undefined);
  const change = fileQ.data?.symbols.changes.find((c) => c.id === node.id);

  const impacted: ImpactedSymbol | undefined = review.impact.impacted.find((i) => i.id === node.id);
  const callers = graph.edges.filter((e) => e.target === node.id);
  const callees = graph.edges.filter((e) => e.source === node.id);
  const broken = review.impact.broken.filter((b) => b.caller === node.id || b.target === node.id);
  const mine = findings.filter((f) => f.symbol === node.id);
  const ruleTitle = (f: Finding) => {
    const r = rules?.find((x) => x.id === f.rule_id);
    return (lang === "ar" ? r?.title_ar : r?.title) ?? f.title;
  };

  const diffLink = reviewUrl(review.id, { tab: "changes", file: node.file, line: node.line ?? undefined, side: node.status === "removed" ? "before" : "after" });
  const sigChanged = change && change.signature_before !== null && change.signature_after !== null && change.signature_before !== change.signature_after;
  const reasonText = (r: ImpactedSymbol["reasons"][number]) => td(`impact.reason.${r.code}`, { target: shortId(r.target ?? ""), via: shortId(r.via ?? "") });
  const chain = impacted ? [...impacted.path].reverse() : [];

  const peers = (edges: GraphEdge[], side: "source" | "target") => (
    <ul className="flex flex-col gap-0.5">
      {edges.slice(0, 12).map((e) => {
        const other = byId.get(side === "source" ? e.source : e.target);
        if (!other) return null;
        const OIcon = kindIcon(other.kind);
        return (
          <li key={`${e.source}>${e.target}`}>
            <button type="button" onClick={() => onSelect(other.id)} className="flex w-full items-center gap-2 rounded-lg px-2 py-1.5 text-start hover:bg-fg/6">
              <OIcon className="size-3.5 shrink-0 text-fg-subtle" />
              <span className="min-w-0 flex-1 truncate font-mono text-[12.5px] text-fg" dir="ltr">{other.label}</span>
              {e.broken && <TriangleAlert className="size-3.5 shrink-0 text-critical" aria-label={t("impact.edge.broken")} />}
              <span className="shrink-0 rounded-md bg-fg/7 px-1.5 py-px text-[10.5px] text-fg-muted">{td(`impact.edge.${e.kind}`)}</span>
            </button>
          </li>
        );
      })}
      {edges.length > 12 && <li className="px-2 py-1 text-xs text-fg-subtle">+{edges.length - 12}</li>}
    </ul>
  );

  return (
    <div className="flex h-full flex-col" data-testid="node-panel">
      <div className="flex items-start gap-3 px-4 pb-3 pt-4">
        <span className={cn("grid size-10 shrink-0 place-items-center rounded-xl border", tone.bg, tone.border, tone.text)}><Icon className="size-5" /></span>
        <div className="min-w-0 flex-1">
          <h3 className="break-words font-mono text-[14px] font-semibold leading-snug" dir="ltr">{node.label}</h3>
          <p className="mt-0.5 break-all font-mono text-[11px] text-fg-subtle" dir="ltr">{node.id}</p>
          <div className="mt-2 flex flex-wrap items-center gap-1.5">
            {changed ? <Badge tone={tone} dot size="sm">{t(`sym.${node.status}`)}</Badge> : node.role === "impacted" ? <Badge tone={SEV.high} dot size="sm">{t("impact.node.hops", { count: node.distance })}</Badge> : <Badge tone={NEUTRAL} size="sm">{t("impact.node.dependency")}</Badge>}
            <Badge tone={NEUTRAL} size="sm">{t(`kind.${node.kind}`)}</Badge>
            {!node.public && <Badge tone={NEUTRAL} size="sm">{t("changes.symbols.private")}</Badge>}
            {node.findings > 0 && node.max_severity && <SeverityBadge severity={node.max_severity} size="sm" />}
          </div>
        </div>
        <Button variant="ghost" size="icon-sm" onClick={() => onSelect(null)} aria-label={t("action.close")}><X className="size-4" /></Button>
      </div>

      <div className="px-4 pb-3.5">
        <Link to={diffLink} className="inline-flex items-center gap-1.5 rounded-lg border border-line-strong bg-surface-2/60 px-2.5 py-1.5 font-mono text-[12px] text-fg-muted transition-colors hover:bg-surface-3 hover:text-fg" dir="ltr">
          <ExternalLink className="size-3.5 text-brand" />{node.file}{node.line ? `:${node.line}` : ""}
          <span className="font-sans text-brand">· {t("impact.panel.open_diff")}</span>
        </Link>
      </div>

      <div className="min-h-0 flex-1 overflow-y-auto">
        {/* why is it here */}
        <Section title={impacted ? t("impact.panel.why_impacted") : t("impact.panel.why_here")}>
          {impacted ? (
            <div className="flex flex-col gap-3">
              {impacted.reasons.map((r, i) => <p key={i} className="text-[13px] leading-relaxed text-fg"><InlineText text={reasonText(r)} /></p>)}
              {chain.length > 1 && (
                <div>
                  <p className="mb-1.5 text-[11px] text-fg-subtle">{t("impact.panel.path")}</p>
                  <ol className="flex flex-wrap items-center gap-1" dir="ltr">
                    {chain.map((id, i) => (
                      <li key={id} className="flex items-center gap-1">
                        {i > 0 && <ChevronRight className="size-3.5 text-fg-subtle" />}
                        <button type="button" onClick={() => byId.has(id) && onSelect(id)} disabled={!byId.has(id)}
                          className={cn("rounded-md border px-1.5 py-0.5 font-mono text-[11.5px] transition-colors", id === node.id ? "border-brand/40 bg-brand/12 text-brand" : "border-line bg-surface-2 text-fg-muted hover:text-fg")}>
                          {shortId(id)}
                        </button>
                      </li>
                    ))}
                  </ol>
                  <p className="mt-2 flex items-center gap-1.5 text-[11px] text-fg-subtle"><ArrowRight className="size-3 rtl:-scale-x-100" />{t("impact.panel.path_hint")}</p>
                </div>
              )}
              <div className="flex flex-wrap gap-1.5">
                <Badge tone={NEUTRAL} size="sm">{t(`conf.${impacted.confidence}`)}</Badge>
                <Badge tone={NEUTRAL} size="sm">{td(`impact.edge.${impacted.relation}`)}</Badge>
                {impacted.changed_itself && <Badge tone={SEV.medium} size="sm">{t("impact.panel.also_changed")}</Badge>}
              </div>
            </div>
          ) : (
            <p className="text-[13px] leading-relaxed text-fg">
              {changed ? td(`impact.panel.changed.${node.status}`) : t("impact.panel.dependency_body")}
            </p>
          )}
        </Section>

        {/* signature */}
        {changed && fileQ.isPending && fileSummary && <Section title={t("impact.panel.signature")}><Skeleton className="h-14 w-full" /></Section>}
        {change && sigChanged && (
          <Section title={t("impact.panel.signature")}>
            {change.breaking_signature && (
              <p className="mb-2 flex items-start gap-1.5 text-[12.5px] text-critical"><TriangleAlert className="mt-0.5 size-3.5 shrink-0" />{t("changes.symbols.breaking")}</p>
            )}
            <div className="flex flex-col gap-1.5">
              <CodeBlock code={defString(change, change.signature_before)} tone="bad" copy={false} />
              <CodeBlock code={defString(change, change.signature_after)} tone="good" copy={false} />
            </div>
          </Section>
        )}

        {broken.length > 0 && (
          <Section title={t("impact.panel.broken_here")}>
            <ul className="flex flex-col gap-2">
              {broken.map((b, i) => (
                <li key={i} className="rounded-xl border border-critical/25 bg-critical/8 px-3 py-2 text-[12.5px]">
                  <p className="font-medium text-critical">{t(b.kind === "removed_symbol" ? "impact.broken.removed_symbol" : "impact.broken.signature_mismatch")}</p>
                  <p className="mt-0.5 text-fg-muted"><InlineText text={localMessage(lang, b.detail, b.detail_ar)} /></p>
                  <Link to={reviewUrl(review.id, { tab: "changes", file: b.caller_file, line: b.line })} className="mt-1 inline-block font-mono text-[11.5px] text-brand hover:underline" dir="ltr">{b.caller_file}:{b.line}</Link>
                </li>
              ))}
            </ul>
          </Section>
        )}

        {callers.length > 0 && <Section title={`${t("impact.panel.callers")} · ${callers.length}`}>{peers(callers, "source")}</Section>}
        {callees.length > 0 && <Section title={`${t("impact.panel.callees")} · ${callees.length}`}>{peers(callees, "target")}</Section>}

        {mine.length > 0 && (
          <Section title={`${t("impact.panel.findings")} · ${mine.length}`}>
            <ul className="flex flex-col gap-2">
              {mine.map((f) => (
                <li key={f.id}>
                  <Link to={reviewUrl(review.id, { tab: "findings", finding: f.id })} className="block rounded-xl border border-line bg-surface-2/50 px-3 py-2 transition-colors hover:bg-surface-3">
                    <span className="flex items-center gap-2"><SeverityBadge severity={f.severity} size="sm" /><span className="truncate text-[13px] font-medium">{ruleTitle(f)}</span></span>
                    <span className="mt-1 line-clamp-2 block text-[12px] text-fg-muted"><InlineText text={localMessage(lang, f.message, f.message_ar)} /></span>
                  </Link>
                </li>
              ))}
            </ul>
          </Section>
        )}
        {mine.length === 0 && node.findings > 0 && <Section title={t("impact.panel.findings")}><p className="flex items-center gap-2 text-[13px] text-fg-muted"><ShieldAlert className="size-4" />{t("unit.issues", { count: node.findings })}</p></Section>}
      </div>
    </div>
  );
}
