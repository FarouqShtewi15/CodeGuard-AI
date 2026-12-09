import { createContext, memo, useContext } from "react";
import { BaseEdge, EdgeLabelRenderer, Handle, Position, getBezierPath, type Edge, type EdgeProps, type Node, type NodeProps } from "@xyflow/react";
import { motion } from "motion/react";
import { X } from "lucide-react";
import type { GraphEdge, GraphNode, Severity } from "@/api/types";
import { useI18n } from "@/i18n";
import { cn } from "@/lib/cn";
import { NEUTRAL, SEV, SYMBOL_STATUS } from "@/lib/styles";
import { kindIcon } from "./changeHelpers";
import { NODE_H, NODE_W } from "./impactHelpers";

// ---------------------------------------------------------------------- context

export interface GraphUi {
  selected: string | null;
  related: Set<string> | null;
  onSelect: (id: string) => void;
}
export const GraphUiContext = createContext<GraphUi>({ selected: null, related: null, onSelect: () => {} });

// ------------------------------------------------------------------------- node

export type SymbolNodeData = { node: GraphNode; index: number; [key: string]: unknown };
export type SymbolFlowNode = Node<SymbolNodeData, "symbol">;

function SymbolNodeImpl({ data }: NodeProps<SymbolFlowNode>) {
  const { t } = useI18n();
  const ui = useContext(GraphUiContext);
  const n = data.node;
  const Icon = kindIcon(n.kind);
  const changed = n.role === "changed";
  const tone = changed ? SYMBOL_STATUS[n.status] : n.role === "impacted" ? SEV.high : NEUTRAL;
  const selected = ui.selected === n.id;
  const dim = ui.related !== null && !ui.related.has(n.id);
  const sev = n.max_severity ? SEV[n.max_severity as Severity] : null;
  const removed = n.status === "removed";

  const status = changed ? t(`sym.${n.status}`) : n.role === "impacted" ? t("impact.node.hops", { count: n.distance }) : t("impact.node.dependency");
  const label = `${n.label} — ${status}${n.findings ? ` — ${t("unit.issues", { count: n.findings })}` : ""}`;

  return (
    <motion.div
      initial={false}
      animate={{ opacity: dim ? 0.28 : 1, scale: 1 }}
      transition={{ duration: 0.35, delay: Math.min(data.index * 0.018, 0.45), ease: [0.22, 1, 0.36, 1] }}
      style={{ width: NODE_W, height: NODE_H }}
    >
      <Handle type="target" position={Position.Left} className="!pointer-events-none !size-1 !border-0 !bg-transparent !opacity-0" />
      <button
        type="button"
        onClick={() => ui.onSelect(n.id)}
        aria-label={label}
        aria-pressed={selected}
        className={cn(
          "group relative flex size-full items-center gap-2.5 overflow-hidden rounded-xl border bg-surface px-3 text-start transition-[box-shadow,border-color,background-color] duration-200",
          "hover:bg-surface-2",
          changed ? tone.border : n.role === "impacted" ? "border-line-strong" : "border-dashed border-line-strong",
          n.role === "dependency" && "bg-surface/70",
          selected && "!border-brand shadow-[0_0_0_3px_color-mix(in_oklab,var(--brand)_28%,transparent),0_12px_30px_-10px_color-mix(in_oklab,var(--brand)_45%,transparent)]",
        )}
      >
        <span className={cn("absolute inset-y-0 start-0 w-1", tone.dot, n.role === "dependency" && "opacity-40")} aria-hidden />
        <span className={cn("ms-1 grid size-8 shrink-0 place-items-center rounded-xl border", tone.bg, tone.border, tone.text)}>
          <Icon className="size-4" aria-hidden />
        </span>
        <span className="min-w-0 flex-1" dir="ltr">
          <span className={cn("block truncate font-mono text-[12.5px] font-semibold text-fg", removed && "line-through decoration-critical/60")}>{n.label}</span>
          <span className="block truncate font-mono text-[10.5px] text-fg-subtle">{n.file}{n.line ? `:${n.line}` : ""}</span>
          <span className="mt-1 flex items-center gap-1.5">
            <span className={cn("rounded-md border px-1.5 py-px font-sans text-[10px] font-semibold leading-tight", tone.bg, tone.border, tone.text)}>{status}</span>
            {sev && n.findings > 0 && (
              <span className={cn("inline-flex items-center gap-1 rounded-md border px-1.5 py-px font-sans text-[10px] font-semibold leading-tight", sev.bg, sev.border, sev.text)}>
                <span className={cn("size-1.5 rounded-full", sev.dot)} />{n.findings}
              </span>
            )}
          </span>
        </span>
      </button>
      <Handle type="source" position={Position.Right} className="!pointer-events-none !size-1 !border-0 !bg-transparent !opacity-0" />
    </motion.div>
  );
}
export const SymbolNode = memo(SymbolNodeImpl);

// ------------------------------------------------------------------------- edge

export type CodeEdgeData = { edge: GraphEdge; dim: boolean; hot: boolean; [key: string]: unknown };
export type CodeFlowEdge = Edge<CodeEdgeData, "code">;

const KIND_STYLE: Record<GraphEdge["kind"], { stroke: string; dash?: string; width: number; marker: string }> = {
  calls: { stroke: "var(--fg-subtle)", width: 1.6, marker: "cg-arrow-default" },
  instantiates: { stroke: "var(--brand-2)", width: 1.6, marker: "cg-arrow-blue" },
  uses: { stroke: "var(--fg-subtle)", dash: "5 5", width: 1.4, marker: "cg-arrow-default" },
  inherits: { stroke: "var(--tok-keyword)", width: 2, marker: "cg-arrow-purple" },
  overrides: { stroke: "var(--tok-keyword)", dash: "9 3 2 3", width: 1.6, marker: "cg-arrow-purple" },
  decorates: { stroke: "var(--tok-meta)", dash: "2 4", width: 1.6, marker: "cg-arrow-pink" },
  imports: { stroke: "var(--fg-subtle)", dash: "2 4", width: 1.2, marker: "cg-arrow-default" },
};

function CodeEdgeImpl({ id, sourceX, sourceY, targetX, targetY, sourcePosition, targetPosition, data }: EdgeProps<CodeFlowEdge>) {
  const { t } = useI18n();
  const [path, labelX, labelY] = getBezierPath({ sourceX, sourceY, targetX, targetY, sourcePosition, targetPosition, curvature: 0.32 });
  const e = data!.edge;
  const base = KIND_STYLE[e.kind];
  const broken = e.broken;
  const low = e.confidence === "low";
  const opacity = data!.dim ? 0.1 : low && !data!.hot ? 0.4 : data!.hot ? 1 : 0.78;

  return (
    <>
      <BaseEdge
        id={id}
        path={path}
        markerEnd={`url(#${broken ? "cg-arrow-broken" : base.marker})`}
        style={{
          stroke: broken ? "var(--critical)" : base.stroke,
          strokeWidth: data!.hot ? base.width + 0.9 : base.width,
          strokeDasharray: broken ? "7 5" : base.dash,
          opacity,
          animation: broken && !data!.dim ? "dash 1.1s linear infinite" : undefined,
          transition: "opacity 0.2s, stroke-width 0.2s",
        }}
      />
      {broken && !data!.dim && (
        <EdgeLabelRenderer>
          <div
            className="nodrag nopan absolute grid size-5 place-items-center rounded-full border border-critical/50 bg-surface text-critical shadow-md"
            style={{ transform: `translate(-50%, -50%) translate(${labelX}px, ${labelY}px)` }}
            title={t("impact.edge.broken")}
            role="img"
            aria-label={t("impact.edge.broken")}
          >
            <X className="size-3" strokeWidth={3} />
          </div>
        </EdgeLabelRenderer>
      )}
    </>
  );
}
export const CodeEdge = memo(CodeEdgeImpl);

/** Arrow-head definitions referenced by the edges (document-global ids). */
export function GraphMarkerDefs() {
  const m = (id: string, color: string) => (
    <marker key={id} id={id} viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7" markerHeight="7" orient="auto-start-reverse" markerUnits="strokeWidth">
      <path d="M0 0.8 10 5 0 9.2z" style={{ fill: color }} />
    </marker>
  );
  return (
    <svg width="0" height="0" className="absolute" aria-hidden>
      <defs>
        {m("cg-arrow-default", "var(--fg-subtle)")}
        {m("cg-arrow-blue", "var(--brand-2)")}
        {m("cg-arrow-purple", "var(--tok-keyword)")}
        {m("cg-arrow-pink", "var(--tok-meta)")}
        {m("cg-arrow-broken", "var(--critical)")}
      </defs>
    </svg>
  );
}
