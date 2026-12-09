"""Impact analysis: which parts of the project depend on code that changed?"""
from __future__ import annotations

from collections import defaultdict, deque

from .graph import Edge, ProjectIndex, check_binding
from .pyparse import ModuleInfo, external_top_level
from .types import (
    BrokenReference,
    Graph,
    GraphEdge,
    GraphNode,
    ImpactedSymbol,
    ImpactReport,
    SymbolChange,
)

MAX_DEPTH = 3
MAX_IMPACTED = 250
MAX_GRAPH_NODES = 140
_CONF_FACTOR = {"high": 1.0, "medium": 0.8, "low": 0.5}
_DANGEROUS_CAPS = {"process", "network", "dynamic_code", "deserialization", "filesystem", "database"}


def _reason(edge: Edge, seed: SymbolChange) -> dict:
    kinds = set(seed.changes)
    if edge.kind == "inherits":
        return {"code": "base_class_changed", "target": seed.id}
    if edge.kind == "decorates":
        return {"code": "decorator_changed", "target": seed.id}
    if edge.kind == "overrides":
        return {"code": "overrides_changed_method", "target": seed.id}
    if edge.kind == "instantiates":
        return {"code": "instantiated_class_changed", "target": seed.id}
    if edge.kind == "uses" and seed.kind == "variable":
        return {"code": "constant_changed", "target": seed.id}
    if "signature" in kinds and seed.breaking_signature:
        return {"code": "callee_signature_changed", "target": seed.id}
    if "value" in kinds:
        return {"code": "constant_changed", "target": seed.id}
    if edge.kind == "uses":
        return {"code": "uses_changed_symbol", "target": seed.id}
    return {"code": "callee_behavior_changed", "target": seed.id}


def external_dependencies(mods: dict[str, ModuleInfo], project_roots: set[str]) -> set[str]:
    deps: set[str] = set()
    for m in mods.values():
        for imp in m.imports:
            top = external_top_level(imp)
            if top and top not in project_roots:
                deps.add(top)
    return deps


def build_impact(
    before_ix: ProjectIndex,
    after_ix: ProjectIndex,
    before_mods: dict[str, ModuleInfo],
    after_mods: dict[str, ModuleInfo],
    changes: list[SymbolChange],
    max_depth: int = MAX_DEPTH,
) -> tuple[ImpactReport, Graph]:
    by_id = {c.id: c for c in changes}
    changed_alive = {c.id for c in changes if c.status in ("added", "modified", "renamed") and (c.semantic or c.status != "modified")}
    seeds = [c for c in changes if c.status in ("modified", "renamed") and c.semantic and c.id in after_ix.symbols]
    rev = after_ix.reverse_adjacency()
    fwd = after_ix.forward_adjacency()

    # ---- impacted symbols (reverse BFS from every semantically-changed symbol)
    impacted: dict[str, ImpactedSymbol] = {}
    for seed in seeds:
        seen = {seed.id}
        queue: deque[tuple[str, int, list[str], Edge | None]] = deque([(seed.id, 0, [seed.id], None)])
        while queue:
            node_id, depth, path, _ = queue.popleft()
            if depth >= max_depth:
                continue
            for e in rev.get(node_id, []):
                if e.dangling or e.src in seen:
                    continue
                if e.confidence == "low" and depth >= 1:
                    continue
                src_sym = after_ix.symbols.get(e.src)
                if src_sym is None:
                    continue
                seen.add(e.src)
                nd = depth + 1
                npath = path + [e.src]
                prev = impacted.get(e.src)
                if prev is None or nd < prev.distance or (nd == prev.distance and _CONF_FACTOR[e.confidence] > _CONF_FACTOR[prev.confidence]):
                    reasons = [_reason(e, seed)] if nd == 1 else [{"code": "transitive", "via": path[-1], "target": seed.id}]
                    impacted[e.src] = ImpactedSymbol(
                        id=e.src,
                        name=src_sym.qual,
                        kind=src_sym.kind,
                        file=src_sym.file,
                        line=src_sym.line,
                        distance=nd,
                        confidence=e.confidence,  # type: ignore[arg-type]
                        changed_itself=e.src in changed_alive,
                        caused_by=seed.id,
                        path=list(reversed(npath)),
                        relation=e.kind,
                        reasons=reasons,
                    )
                queue.append((e.src, nd, npath, e))
        if len(impacted) >= MAX_IMPACTED:
            break

    # ---- broken references
    broken: list[BrokenReference] = []
    broken_edges: set[tuple[str, str]] = set()
    for e in after_ix.edges.values():
        if e.dangling:
            name = e.dst.rsplit(".", 1)[-1]
            src_sym = after_ix.symbols.get(e.src)
            if src_sym is None:
                continue
            for line in e.lines or [src_sym.line]:
                broken.append(BrokenReference(
                    kind="removed_symbol", caller=e.src, caller_file=src_sym.file, line=line, target=e.dst,
                    detail=f"`{name}` no longer exists",
                ))
            broken_edges.add((e.src, e.dst))
            continue
        if e.kind != "calls" or not e.calls:
            continue
        ch = by_id.get(e.dst)
        if ch is None or "signature" not in ch.changes or ch.status not in ("modified", "renamed"):
            continue
        target = after_ix.symbols.get(e.dst)
        src_sym = after_ix.symbols.get(e.src)
        if target is None or src_sym is None or e.confidence == "low":
            continue
        for call in e.calls:
            why = check_binding(target, call)
            if why:
                broken.append(BrokenReference(
                    kind="signature_mismatch", caller=e.src, caller_file=src_sym.file, line=call.line, target=e.dst,
                    detail=f"calls `{target.qual}` and {why}",
                ))
                broken_edges.add((e.src, e.dst))
    for mod, imp, sid in after_ix.dangling_imports():
        broken.append(BrokenReference(
            kind="removed_symbol", caller=f"{mod.module}.<module>", caller_file=mod.path, line=imp.line, target=sid,
            detail=f"cannot import `{imp.name}` — it no longer exists in `{sid.rsplit('.', 1)[0]}` (ImportError at import time)",
        ))
    broken.sort(key=lambda b: (b.caller_file, b.line))

    # ---- dependencies / capabilities
    project_roots = {m.module.split(".")[0] for m in list(before_mods.values()) + list(after_mods.values())}
    dep_before = external_dependencies(before_mods, project_roots)
    dep_after = external_dependencies(after_mods, project_roots)
    caps_added: dict[str, list[str]] = defaultdict(list)
    caps_removed: dict[str, list[str]] = defaultdict(list)
    for c in changes:
        for cap in c.capabilities_added:
            caps_added[cap].append(c.id)
        for cap in c.capabilities_removed:
            caps_removed[cap].append(c.id)

    modules_impacted = sorted({i.file for i in impacted.values() if not i.changed_itself})
    ordered = sorted(impacted.values(), key=lambda i: (i.distance, -_CONF_FACTOR[i.confidence], i.file, i.line or 0))
    report = ImpactReport(
        impacted=ordered,
        broken=broken,
        modules_impacted=modules_impacted,
        new_dependencies=sorted(dep_after - dep_before),
        removed_dependencies=sorted(dep_before - dep_after),
        capabilities_added={k: sorted(set(v)) for k, v in caps_added.items()},
        capabilities_removed={k: sorted(set(v)) for k, v in caps_removed.items()},
    )

    graph = _assemble_graph(before_ix, after_ix, changes, impacted, fwd, broken_edges, max_nodes=MAX_GRAPH_NODES)
    return report, graph


def _assemble_graph(
    before_ix: ProjectIndex,
    after_ix: ProjectIndex,
    changes: list[SymbolChange],
    impacted: dict[str, ImpactedSymbol],
    fwd: dict[str, list[Edge]],
    broken_edges: set[tuple[str, str]],
    max_nodes: int,
) -> Graph:
    nodes: dict[str, GraphNode] = {}
    order: list[str] = []

    def put(n: GraphNode) -> None:
        if n.id not in nodes:
            nodes[n.id] = n
            order.append(n.id)

    # changed symbols (those that matter semantically)
    for c in changes:
        if c.status == "unchanged" or (c.status == "modified" and not c.semantic):
            continue
        sym = after_ix.symbols.get(c.id) or before_ix.symbols.get(c.id)
        label = sym.qual if sym else c.name
        put(GraphNode(
            id=c.id, label=label, kind=c.kind, file=c.file,
            line=c.line_after or c.line_before, role="changed", status=c.status,  # type: ignore[arg-type]
            public=c.is_public,
        ))
    # dangling targets that were removed
    for e in after_ix.edges.values():
        if e.dangling and e.dst not in nodes:
            sym = before_ix.symbols.get(e.dst)
            if sym:
                put(GraphNode(id=sym.id, label=sym.qual, kind=sym.kind, file=sym.file, line=sym.line, role="changed", status="removed", public=sym.is_public))  # type: ignore[arg-type]
    # impacted
    for imp in sorted(impacted.values(), key=lambda i: (i.distance, i.id)):
        if imp.id in nodes:
            nodes[imp.id].distance = min(nodes[imp.id].distance or imp.distance, imp.distance)
            continue
        sym = after_ix.symbols.get(imp.id)
        if sym is None:
            continue
        put(GraphNode(id=imp.id, label=sym.qual, kind=sym.kind, file=sym.file, line=sym.line, role="impacted", distance=imp.distance, public=sym.is_public))  # type: ignore[arg-type]
    # direct dependencies of changed (alive) symbols — useful context
    for c in changes:
        if c.status in ("unchanged", "removed") or (c.status == "modified" and not c.semantic):
            continue
        for e in fwd.get(c.id, [])[:40]:
            if e.dangling or e.dst in nodes or e.kind in ("overrides",):
                continue
            sym = after_ix.symbols.get(e.dst)
            if sym is None or sym.kind == "module":
                continue
            put(GraphNode(id=sym.id, label=sym.qual, kind=sym.kind, file=sym.file, line=sym.line, role="dependency", distance=1, public=sym.is_public))  # type: ignore[arg-type]

    total = len(order)
    truncated = total > max_nodes
    if truncated:
        rank = {"changed": 0, "impacted": 1, "dependency": 2, "context": 3}
        order.sort(key=lambda i: (rank[nodes[i].role], nodes[i].distance))
        keep = set(order[:max_nodes])
        nodes = {i: nodes[i] for i in order[:max_nodes]}
    else:
        keep = set(order)

    edges: list[GraphEdge] = []
    seen_edges: set[tuple[str, str, str]] = set()
    all_edges = list(after_ix.edges.values())
    for e in all_edges:
        if e.src in keep and e.dst in keep:
            k = (e.src, e.dst, e.kind)
            if k in seen_edges:
                continue
            seen_edges.add(k)
            edges.append(GraphEdge(
                source=e.src, target=e.dst, kind=e.kind,  # type: ignore[arg-type]
                confidence=e.confidence,  # type: ignore[arg-type]
                broken=(e.src, e.dst) in broken_edges, lines=e.lines[:6],
            ))
    return Graph(nodes=list(nodes.values()), edges=edges, truncated=truncated, total_nodes=total)
