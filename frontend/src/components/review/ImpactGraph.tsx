import "@xyflow/react/dist/style.css";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Background, BackgroundVariant, Controls, MiniMap, ReactFlow, ReactFlowProvider, useNodesState, useReactFlow, type NodeTypes, type EdgeTypes,
} from "@xyflow/react";
import { Maximize2, RotateCcw } from "lucide-react";
import { Button } from "@/components/ui/Button";
import { useI18n } from "@/i18n";
import { useTheme } from "@/lib/theme";
import { CodeEdge, GraphMarkerDefs, GraphUiContext, SymbolNode, type CodeFlowEdge, type SymbolFlowNode } from "./GraphParts";
import { NODE_H, NODE_W, layoutGraph, minimapColor, neighbourhood, type FilteredGraph } from "./impactHelpers";

const nodeTypes: NodeTypes = { symbol: SymbolNode };
const edgeTypes: EdgeTypes = { code: CodeEdge };
const FIT = { padding: 0.12, maxZoom: 1.05, minZoom: 0.4, duration: 450 };
const MIN_FIT_ZOOM = 0.4;
const MAX_FIT_ZOOM = 1.05;

interface Props {
  graph: FilteredGraph;
  selected: string | null;
  onSelect: (id: string | null) => void;
  className?: string;
}

function Canvas({ graph, selected, onSelect, className }: Props) {
  const { t } = useI18n();
  const { theme } = useTheme();
  const { setViewport } = useReactFlow();
  const wrapRef = useRef<HTMLDivElement>(null);
  const [size, setSize] = useState({ w: 0, h: 0 });
  useEffect(() => {
    const el = wrapRef.current;
    if (!el) return;
    const read = () => setSize({ w: el.clientWidth, h: el.clientHeight });
    read();
    const ro = new ResizeObserver(read);
    ro.observe(el);
    return () => ro.disconnect();
  }, []);

  // Layout only depends on the graph content — selecting a node must never move anything.
  const layoutKey = useMemo(() => graph.nodes.map((n) => n.id).join("|") + "#" + graph.edges.map((e) => `${e.source}>${e.target}`).join("|"), [graph]);
  const laidOut = useMemo(() => {
    const pos = layoutGraph(graph);
    return graph.nodes.map<SymbolFlowNode>((n, index) => ({
      id: n.id, type: "symbol", position: pos.get(n.id) ?? { x: 0, y: 0 }, data: { node: n, index },
      draggable: true, selectable: false, focusable: false, connectable: false,
    }));
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [layoutKey]);

  const [nodes, setNodes, onNodesChange] = useNodesState<SymbolFlowNode>(laidOut);
  // `useNodesState` already starts from `laidOut`; only later layouts (filters) need to replace the nodes.
  const firstLayout = useRef(true);
  useEffect(() => {
    if (firstLayout.current) {
      firstLayout.current = false;
      return;
    }
    setNodes(laidOut);
  }, [laidOut, setNodes]);

  // Node sizes are fixed, so the fit viewport can be computed from the layout itself. (Waiting for React
  // Flow's own measurement is unreliable with controlled nodes.)
  const bounds = useMemo(() => {
    if (laidOut.length === 0) return null;
    let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
    for (const n of laidOut) {
      minX = Math.min(minX, n.position.x);
      minY = Math.min(minY, n.position.y);
      maxX = Math.max(maxX, n.position.x + NODE_W);
      maxY = Math.max(maxY, n.position.y + NODE_H);
    }
    return { minX, minY, w: maxX - minX, h: maxY - minY };
  }, [laidOut]);

  const fit = useCallback(
    (animate: boolean) => {
      if (!bounds || !size.w || !size.h) return;
      const pad = 1 + 2 * FIT.padding;
      const zoom = Math.min(MAX_FIT_ZOOM, Math.max(MIN_FIT_ZOOM, Math.min(size.w / (bounds.w * pad), size.h / (bounds.h * pad))));
      void setViewport(
        { zoom, x: (size.w - bounds.w * zoom) / 2 - bounds.minX * zoom, y: (size.h - bounds.h * zoom) / 2 - bounds.minY * zoom },
        animate && !window.matchMedia("(prefers-reduced-motion: reduce)").matches ? { duration: 400 } : undefined,
      );
    },
    [bounds, size.w, size.h, setViewport],
  );

  // Auto-fit on a new layout and while the container is still settling — but never fight a user who has panned/zoomed.
  const fittedFor = useRef("");
  const userMoved = useRef(false);
  useEffect(() => {
    if (!size.w) return;
    const fresh = fittedFor.current !== layoutKey;
    if (!fresh && userMoved.current) return;
    fit(fittedFor.current !== "" && fresh);
    if (fresh) userMoved.current = false;
    fittedFor.current = layoutKey;
  }, [layoutKey, fit, size.w]);

  const hood = useMemo(() => neighbourhood(graph.edges, selected), [graph.edges, selected]);
  const edges = useMemo(
    () =>
      graph.edges.map<CodeFlowEdge>((e) => {
        const hot = !!hood && hood.related.has(e.source) && hood.related.has(e.target);
        return {
          id: `${e.source}->${e.target}`, source: e.source, target: e.target, type: "code",
          data: { edge: e, hot, dim: !!hood && !hot }, selectable: false, focusable: false,
        };
      }),
    [graph.edges, hood],
  );

  const ui = useMemo(() => ({ selected, related: hood?.related ?? null, onSelect: (id: string) => onSelect(id === selected ? null : id) }), [selected, hood, onSelect]);
  const reset = useCallback(() => {
    userMoved.current = false;
    setNodes(laidOut);
    fit(true);
  }, [laidOut, setNodes, fit]);

  return (
    <GraphUiContext.Provider value={ui}>
      <div ref={wrapRef} className={className} dir="ltr">
        <GraphMarkerDefs />
        <ReactFlow
          nodes={nodes} edges={edges} nodeTypes={nodeTypes} edgeTypes={edgeTypes} onNodesChange={onNodesChange}
          onPaneClick={() => onSelect(null)} colorMode={theme} minZoom={0.12} maxZoom={1.6} onMoveStart={(e) => { if (e) userMoved.current = true; }}
          zoomOnScroll={false} preventScrolling={false} zoomActivationKeyCode={["Control", "Meta"]} zoomOnPinch
          nodesConnectable={false} elementsSelectable={false} nodesFocusable={false} edgesFocusable={false}
          proOptions={{ hideAttribution: true }} aria-label={t("impact.graph.label")}
        >
          <Background variant={BackgroundVariant.Dots} gap={22} size={1.2} color="var(--line-strong)" />
          <Controls showInteractive={false} position="bottom-left" fitViewOptions={FIT} />
          <MiniMap
            pannable zoomable position="bottom-right" ariaLabel={t("impact.graph.minimap")}
            nodeColor={(n) => minimapColor((n as SymbolFlowNode).data.node)} nodeStrokeWidth={0} maskColor="color-mix(in oklab, var(--bg) 70%, transparent)"
            className="!hidden !h-[84px] !w-[132px] sm:!block"
          />
        </ReactFlow>
        <div className="pointer-events-none absolute end-3 top-3 z-10 flex gap-1.5">
          <Button variant="secondary" size="sm" className="pointer-events-auto" onClick={() => { userMoved.current = false; fit(true); }} icon={<Maximize2 className="size-3.5" />}>{t("impact.graph.fit")}</Button>
          <Button variant="secondary" size="sm" className="pointer-events-auto" onClick={reset} icon={<RotateCcw className="size-3.5" />}>{t("impact.graph.reset")}</Button>
        </div>
      </div>
    </GraphUiContext.Provider>
  );
}

export function ImpactGraph(props: Props) {
  return (
    <ReactFlowProvider>
      <Canvas {...props} />
    </ReactFlowProvider>
  );
}
