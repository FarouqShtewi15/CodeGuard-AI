import { graphlib, layout } from "@dagrejs/dagre";
import type { Graph, GraphEdge, GraphNode } from "@/api/types";

export const NODE_W = 240;
export const NODE_H = 66;

export interface GraphOptions {
  showDependencies: boolean;
  showLowConfidence: boolean;
  onlyBroken: boolean;
}

export interface FilteredGraph {
  nodes: GraphNode[];
  edges: GraphEdge[];
}

/** Apply the toolbar toggles to the raw graph. Isolated nodes are kept (a changed symbol with no links is still news). */
export function filterGraph(graph: Graph, opts: GraphOptions): FilteredGraph {
  let nodes = graph.nodes;
  let edges = graph.edges;
  if (!opts.showDependencies) nodes = nodes.filter((n) => n.role !== "dependency");
  if (!opts.showLowConfidence) edges = edges.filter((e) => e.confidence !== "low" || e.broken);
  let ids = new Set(nodes.map((n) => n.id));
  edges = edges.filter((e) => ids.has(e.source) && ids.has(e.target));
  if (opts.onlyBroken) {
    edges = edges.filter((e) => e.broken);
    const keep = new Set<string>();
    for (const e of edges) {
      keep.add(e.source);
      keep.add(e.target);
    }
    nodes = nodes.filter((n) => keep.has(n.id));
    ids = keep;
  }
  return { nodes, edges: dedupeEdges(edges) };
}

const KIND_PRIORITY: Record<GraphEdge["kind"], number> = {
  calls: 6, instantiates: 5, uses: 4, inherits: 3, overrides: 2, decorates: 1, imports: 0,
};

/** Several relations between the same pair would draw on top of each other: keep the strongest one. */
export function dedupeEdges(edges: GraphEdge[]): GraphEdge[] {
  const best = new Map<string, GraphEdge>();
  for (const e of edges) {
    const key = `${e.source}\u0000${e.target}`;
    const cur = best.get(key);
    if (!cur || (e.broken && !cur.broken) || (e.broken === cur.broken && KIND_PRIORITY[e.kind] > KIND_PRIORITY[cur.kind])) {
      best.set(key, e);
    }
  }
  return [...best.values()];
}

/** Left-to-right layered layout: callers → changed code → dependencies. */
export function layoutGraph({ nodes, edges }: FilteredGraph): Map<string, { x: number; y: number }> {
  const g = new graphlib.Graph();
  g.setGraph({ rankdir: "LR", nodesep: 14, ranksep: 92, marginx: 24, marginy: 24, ranker: "network-simplex" });
  g.setDefaultEdgeLabel(() => ({}));
  for (const n of nodes) g.setNode(n.id, { width: NODE_W, height: NODE_H });
  for (const e of edges) if (g.hasNode(e.source) && g.hasNode(e.target)) g.setEdge(e.source, e.target);
  layout(g);
  const out = new Map<string, { x: number; y: number }>();
  for (const n of nodes) {
    const p = g.node(n.id);
    out.set(n.id, { x: (p?.x ?? 0) - NODE_W / 2, y: (p?.y ?? 0) - NODE_H / 2 });
  }
  return out;
}

export interface Neighbourhood {
  /** everything that (transitively) reaches the node */
  upstream: Set<string>;
  /** everything the node (transitively) reaches */
  downstream: Set<string>;
  related: Set<string>;
}

export function neighbourhood(edges: GraphEdge[], id: string | null): Neighbourhood | null {
  if (!id) return null;
  const fwd = new Map<string, string[]>();
  const rev = new Map<string, string[]>();
  for (const e of edges) {
    (fwd.get(e.source) ?? fwd.set(e.source, []).get(e.source)!).push(e.target);
    (rev.get(e.target) ?? rev.set(e.target, []).get(e.target)!).push(e.source);
  }
  const walk = (adj: Map<string, string[]>) => {
    const seen = new Set<string>();
    const stack = [id];
    while (stack.length) {
      for (const nxt of adj.get(stack.pop()!) ?? []) {
        if (!seen.has(nxt) && nxt !== id) {
          seen.add(nxt);
          stack.push(nxt);
        }
      }
    }
    return seen;
  };
  const upstream = walk(rev);
  const downstream = walk(fwd);
  return { upstream, downstream, related: new Set([id, ...upstream, ...downstream]) };
}

/** Pick a CSS colour for a node on the minimap. */
export function minimapColor(n: GraphNode): string {
  if (n.status === "removed") return "var(--critical)";
  if (n.status === "added") return "var(--ok)";
  if (n.status === "modified") return "var(--medium)";
  if (n.status === "renamed") return "var(--low)";
  if (n.role === "impacted") return "var(--high)";
  return "var(--fg-subtle)";
}

export const REASON_CODES = [
  "callee_signature_changed", "callee_behavior_changed", "constant_changed", "base_class_changed", "decorator_changed",
  "overrides_changed_method", "instantiated_class_changed", "uses_changed_symbol", "transitive",
] as const;
