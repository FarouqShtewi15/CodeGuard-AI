"""Static relationship graph for a Python project (best-effort name resolution).

Nodes are symbols from :mod:`pyparse`; edges describe how one symbol depends on
another (``calls``, ``uses``, ``instantiates``, ``inherits``, ``decorates``,
``overrides``). Every edge carries a confidence level so the UI and the risk
model can tell resolved relationships from name-based guesses.
"""
from __future__ import annotations

import ast
from collections import defaultdict
from dataclasses import dataclass, field

from .pyparse import ImportInfo, ModuleInfo, Symbol, dotted_name

# Binding kinds stored in module / local scopes.
#   ("sym", id)      project symbol            ("mod", name)  project module
#   ("pkg", prefix)  package-ish name prefix   ("ext", dotted) external thing
#   ("removed", id)  symbol that existed before but is gone now
Binding = tuple[str, str]

_COMMON_METHOD_NAMES: frozenset[str] = frozenset(
    set(dir(str)) | set(dir(list)) | set(dir(dict)) | set(dir(set)) | set(dir(bytes)) | set(dir(object))
    | {
        "read", "write", "close", "open", "send", "recv", "get", "post", "put", "delete", "patch", "run",
        "start", "stop", "join", "commit", "rollback", "cursor", "execute", "fetchone", "fetchall", "connect",
        "flush", "seek", "tell", "readline", "readlines", "acquire", "release", "wait", "result", "cancel",
        "info", "debug", "warning", "error", "exception", "critical", "log", "add", "remove", "save", "load",
        "dump", "dumps", "loads", "encode", "decode", "next", "iter", "map", "filter", "reduce", "submit",
        "shutdown", "cleanup", "reset", "refresh", "render", "format", "validate", "parse", "emit", "handle",
    }
)

_BINDING_SAFE_DECORATORS = {
    "staticmethod", "classmethod", "abstractmethod", "cache", "lru_cache", "cached_property", "wraps",
    "override", "final", "contextmanager", "asynccontextmanager", "property",
}


@dataclass
class CallSite:
    line: int
    n_pos: int
    kw: list[str]
    star: bool
    dstar: bool
    bound: bool  # first parameter (self / cls) is supplied implicitly


@dataclass
class Edge:
    src: str
    dst: str
    kind: str
    confidence: str = "high"
    lines: list[int] = field(default_factory=list)
    calls: list[CallSite] = field(default_factory=list)
    dangling: bool = False  # dst existed before the change but no longer exists


class ProjectIndex:
    """Symbol tables + resolved edges for one version of the project."""

    def __init__(self, modules: dict[str, ModuleInfo], removed_ids: set[str] | None = None):
        self.mods: dict[str, ModuleInfo] = {p: m for p, m in modules.items() if m.tree is not None}
        self.by_name: dict[str, ModuleInfo] = {}
        for m in self.mods.values():
            self.by_name.setdefault(m.module, m)
        self.symbols: dict[str, Symbol] = {}
        for m in self.mods.values():
            self.symbols.update(m.symbols)
        self.removed_ids = removed_ids or set()

        self._suffix: dict[str, list[str]] = defaultdict(list)
        for name in self.by_name:
            parts = name.split(".")
            for i in range(len(parts)):
                self._suffix[".".join(parts[i:])].append(name)

        self.members: dict[str, dict[str, str]] = defaultdict(dict)
        for s in self.symbols.values():
            if s.kind == "method" and s.parent:
                self.members[s.parent].setdefault(s.name, s.id)
        self.methods_by_name: dict[str, list[str]] = defaultdict(list)
        for s in self.symbols.values():
            if s.kind == "method":
                self.methods_by_name[s.name].append(s.id)

        self._scope_cache: dict[str, dict[str, Binding]] = {}
        self._scope_building: set[str] = set()
        self.class_bases: dict[str, list[str]] = {}
        self.class_attr_types: dict[str, dict[str, str]] = defaultdict(dict)
        self.edges: dict[tuple[str, str, str], Edge] = {}
        self.ext_calls: dict[str, set[str]] = defaultdict(set)
        self._build()

    # ------------------------------------------------------------ module resolution

    def resolve_module(self, dotted: str) -> str | None:
        if not dotted:
            return None
        if dotted in self.by_name:
            return dotted
        cands = self._suffix.get(dotted)
        if cands and len(cands) == 1:
            return cands[0]
        return None

    def is_pkg_prefix(self, dotted: str) -> bool:
        """True when ``dotted`` names a package (or namespace dir) that contains project modules."""
        pref = dotted + "."
        needle = "." + pref
        return any(n == dotted or n.startswith(pref) or needle in "." + n + "." for n in self.by_name)

    def _abs_base(self, mod: ModuleInfo, imp: ImportInfo) -> str | None:
        if not imp.level:
            return imp.module or ""
        pkg = mod.package.split(".") if mod.package else []
        up = imp.level - 1
        if up > len(pkg):
            return None
        parts = pkg[: len(pkg) - up] if up else pkg
        if imp.module:
            parts = parts + imp.module.split(".")
        return ".".join(parts)

    def _export_binding(self, module_name: str, name: str, depth: int = 0) -> Binding | None:
        sid = f"{module_name}.{name}"
        s = self.symbols.get(sid)
        if s is not None and s.parent is None and s.module == module_name:
            return ("sym", sid)
        if sid in self.removed_ids:
            return ("removed", sid)
        if depth < 4 and module_name in self.by_name:
            b = self.scope_of(self.by_name[module_name]).get(name)
            if b and not (b[0] == "sym" and b[1] == sid):
                return b
        return None

    def _bind_import(self, mod: ModuleInfo, imp: ImportInfo, scope: dict[str, Binding]) -> None:
        if imp.kind == "import":
            full = imp.module
            if imp.asname:
                target = self.resolve_module(full)
                scope[imp.asname] = ("mod", target) if target else ("ext", full)
            else:
                root = full.split(".")[0]
                target = self.resolve_module(full)
                scope[root] = ("pkg", root) if target else ("ext", root)
            return
        base = self._abs_base(mod, imp)
        if base is None:
            scope[imp.asname or imp.name or ""] = ("unknown", "")
            return
        if imp.name == "*":
            bm = self.resolve_module(base)
            if bm and bm in self.by_name:
                for s in self.by_name[bm].symbols.values():
                    if s.parent is None and s.kind in ("function", "class", "variable") and s.is_public:
                        scope.setdefault(s.name, ("sym", s.id))
            return
        bound = imp.asname or imp.name or ""
        base_mod = self.resolve_module(base) if base else None
        if base_mod:
            b = self._export_binding(base_mod, imp.name or "")
            if b:
                scope[bound] = b
                return
        sub = self.resolve_module(f"{base}.{imp.name}" if base else (imp.name or ""))
        if sub:
            scope[bound] = ("mod", sub)
        elif base_mod:
            scope[bound] = ("unknown", "")
        elif imp.level:
            scope[bound] = ("unknown", "")
        else:
            scope[bound] = ("ext", f"{imp.module}.{imp.name}")

    def scope_of(self, mod: ModuleInfo) -> dict[str, Binding]:
        cached = self._scope_cache.get(mod.module)
        if cached is not None:
            return cached
        if mod.module in self._scope_building:
            return {}
        self._scope_building.add(mod.module)
        scope: dict[str, Binding] = {}
        for s in mod.symbols.values():
            if s.parent is None and s.kind in ("function", "class", "variable"):
                scope[s.name] = ("sym", s.id)
        for imp in mod.imports:
            self._bind_import(mod, imp, scope)
        self._scope_building.discard(mod.module)
        self._scope_cache[mod.module] = scope
        return scope

    # ----------------------------------------------------------- class helpers

    def mro(self, class_id: str) -> list[str]:
        out: list[str] = []
        seen: set[str] = set()

        def visit(c: str) -> None:
            if c in seen:
                return
            seen.add(c)
            out.append(c)
            for b in self.class_bases.get(c, []):
                visit(b)

        visit(class_id)
        return out

    def find_member(self, class_id: str, name: str, skip_self: bool = False) -> str | None:
        for i, c in enumerate(self.mro(class_id)):
            if skip_self and i == 0:
                continue
            m = self.members.get(c, {}).get(name)
            if m:
                return m
        return None

    # --------------------------------------------------------------- type hints

    def annotation_class(self, expr: ast.expr | None, mod: ModuleInfo, local: dict[str, Binding] | None = None) -> str | None:
        if expr is None:
            return None
        if isinstance(expr, ast.Constant) and isinstance(expr.value, str):
            try:
                expr = ast.parse(expr.value.strip(), mode="eval").body
            except SyntaxError:
                return None
        if isinstance(expr, ast.BinOp) and isinstance(expr.op, ast.BitOr):
            return self.annotation_class(expr.left, mod, local) or self.annotation_class(expr.right, mod, local)
        if isinstance(expr, ast.Subscript):
            head = dotted_name(expr.value) or ""
            if head.split(".")[-1] in ("Optional", "Union", "Annotated", "Final", "ClassVar"):
                sl = expr.slice
                elts = sl.elts if isinstance(sl, ast.Tuple) else [sl]
                for e in elts:
                    c = self.annotation_class(e, mod, local)
                    if c:
                        return c
            return None
        d = dotted_name(expr)
        if not d:
            return None
        res = self.resolve_chain(d.split("."), mod, local or {})
        if res and res[0] == "sym" and self.symbols.get(res[1]) and self.symbols[res[1]].kind == "class":
            return res[1]
        return None

    # --------------------------------------------------------- chain resolution

    def resolve_chain(
        self, parts: list[str], mod: ModuleInfo, local: dict[str, Binding]
    ) -> tuple[str, str] | None:
        """Resolve a dotted name to ("sym", id) | ("removed", id) | ("ext", dotted) | ("mod", name)."""
        root = parts[0]
        b = local.get(root) or self.scope_of(mod).get(root)
        if b is None:
            rid = f"{mod.module}.{root}"
            if rid in self.removed_ids and len(parts) == 1:
                return ("removed", rid)
            return None
        kind, target = b
        rest = parts[1:]
        if kind == "ext":
            return ("ext", ".".join([target] + rest))
        if kind in ("unknown",):
            return None
        if kind == "removed":
            return ("removed", target)
        if kind in ("mod", "pkg"):
            cur = target
            for i, part in enumerate(rest):
                cand = f"{cur}.{part}"
                nxt = self.resolve_module(cand)
                if nxt:
                    cur = nxt
                    continue
                if kind == "pkg" and self.is_pkg_prefix(cand):
                    cur = cand
                    continue
                # `cur` may be a suffix-matched alias; use the canonical module name for symbol ids.
                canon = self.resolve_module(cur) or cur
                sid = f"{canon}.{part}"
                sym = self.symbols.get(sid)
                if sym and sym.parent is None:
                    return self._descend_symbol(sid, rest[i + 1 :])
                if sid in self.removed_ids:
                    return ("removed", sid)
                b2 = self._export_binding(canon, part) if canon in self.by_name else None
                if b2 and b2[0] == "sym":
                    return self._descend_symbol(b2[1], rest[i + 1 :])
                if b2 and b2[0] == "removed":
                    return b2
                return None
            canon = self.resolve_module(cur)
            return ("mod", canon) if canon else None
        if kind == "sym":
            return self._descend_symbol(target, rest)
        return None

    def _descend_symbol(self, sid: str, rest: list[str]) -> tuple[str, str]:
        sym = self.symbols.get(sid)
        if sym and sym.kind == "class" and rest:
            m = self.find_member(sid, rest[0])
            if m:
                return ("sym", m)
        return ("sym", sid)

    # ------------------------------------------------------------------ build

    def _add_edge(
        self, src: str, dst: str, kind: str, conf: str = "high", line: int = 0, call: CallSite | None = None,
        dangling: bool = False,
    ) -> None:
        if src == dst and kind != "calls":
            return
        key = (src, dst, kind)
        e = self.edges.get(key)
        if e is None:
            e = Edge(src, dst, kind, conf, dangling=dangling)
            self.edges[key] = e
        elif _CONF_RANK[conf] > _CONF_RANK[e.confidence]:
            e.confidence = conf
        if line and line not in e.lines and len(e.lines) < 12:
            e.lines.append(line)
        if call is not None and len(e.calls) < 24:
            e.calls.append(call)

    def _build(self) -> None:
        # 1) class hierarchy
        for s in self.symbols.values():
            if s.kind != "class":
                continue
            mod = self.by_name.get(s.module)
            if mod is None or not isinstance(s.node, ast.ClassDef):
                continue
            bases: list[str] = []
            for b in s.node.bases:
                d = dotted_name(b)
                if not d:
                    continue
                res = self.resolve_chain(d.split("."), mod, {})
                if res and res[0] == "sym" and self.symbols.get(res[1], None) and self.symbols[res[1]].kind == "class":
                    bases.append(res[1])
                    self._add_edge(s.id, res[1], "inherits", "high", s.line)
                elif res and res[0] == "removed":
                    self._add_edge(s.id, res[1], "inherits", "high", s.line, dangling=True)
            self.class_bases[s.id] = bases
        # 2) overrides
        for s in self.symbols.values():
            if s.kind == "method" and s.parent:
                base = self.find_member(s.parent, s.name, skip_self=True)
                if base and base != s.id:
                    self._add_edge(s.id, base, "overrides", "high", s.line)
        # 3) attribute types: self.x = Foo()
        for s in self.symbols.values():
            if s.kind == "method" and s.parent and isinstance(s.node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self._collect_attr_types(s)
        # 4) function bodies, class bodies, module code, variables
        for s in list(self.symbols.values()):
            mod = self.by_name.get(s.module)
            if mod is None:
                continue
            self._walk_symbol(s, mod)

    def _collect_attr_types(self, method: Symbol) -> None:
        mod = self.by_name[method.module]
        fn = method.node
        assert isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef))
        if not fn.args.args:
            return
        self_name = fn.args.args[0].arg
        param_types: dict[str, str] = {}
        for a in list(fn.args.args) + list(fn.args.kwonlyargs):
            c = self.annotation_class(a.annotation, mod)
            if c:
                param_types[a.arg] = c
        for n in ast.walk(fn):
            target = value = ann = None
            if isinstance(n, ast.Assign) and len(n.targets) == 1:
                target, value = n.targets[0], n.value
            elif isinstance(n, ast.AnnAssign):
                target, value, ann = n.target, n.value, n.annotation
            if not (
                isinstance(target, ast.Attribute)
                and isinstance(target.value, ast.Name)
                and target.value.id == self_name
            ):
                continue
            cls = self.annotation_class(ann, mod) if ann is not None else None
            if cls is None and isinstance(value, ast.Call):
                d = dotted_name(value.func)
                if d:
                    res = self.resolve_chain(d.split("."), mod, {})
                    if res and res[0] == "sym" and self.symbols.get(res[1]) and self.symbols[res[1]].kind == "class":
                        cls = res[1]
            if cls is None and isinstance(value, ast.Name) and value.id in param_types:
                cls = param_types[value.id]
            if cls:
                self.class_attr_types[method.parent][target.attr] = cls  # type: ignore[index]

    def _walk_symbol(self, s: Symbol, mod: ModuleInfo) -> None:
        node = s.node
        if node is None:
            return
        cls_id: str | None = None
        self_name: str | None = None
        if s.kind == "method":
            cls_id = s.parent
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.args.args and not s.is_static:
                self_name = node.args.args[0].arg
        ctx = _FnContext(self, s, mod, cls_id, self_name)
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            ctx.prepare(node)
            for d in node.decorator_list:
                ctx.handle_decorator(d)
            # parameter defaults & annotations can reference project names
            for default in list(node.args.defaults) + [d for d in node.args.kw_defaults if d is not None]:
                ctx.visit(default)
            for stmt in node.body:
                ctx.visit(stmt)
        elif isinstance(node, ast.ClassDef):
            for d in node.decorator_list:
                ctx.handle_decorator(d)
            for stmt in node.body:
                if not isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
                    ctx.visit(stmt)
        elif isinstance(node, ast.Module):
            ctx.prepare(node)
            for stmt in node.body:
                ctx.visit(stmt)
        elif isinstance(node, (ast.Assign, ast.AnnAssign)):
            if node.value is not None:
                ctx.visit(node.value)

    def dangling_imports(self) -> list[tuple[ModuleInfo, ImportInfo, str]]:
        """``from module import name`` where ``name`` existed before the change but is gone now (ImportError)."""
        out: list[tuple[ModuleInfo, ImportInfo, str]] = []
        for mod in self.mods.values():
            for imp in mod.imports:
                if imp.kind != "from" or not imp.name or imp.name == "*":
                    continue
                base = self._abs_base(mod, imp)
                if base is None:
                    continue
                base_mod = self.resolve_module(base) if base else None
                if not base_mod:
                    continue
                sid = f"{base_mod}.{imp.name}"
                if sid in self.removed_ids and sid not in self.symbols and not self.resolve_module(sid):
                    out.append((mod, imp, sid))
        return out

    # ------------------------------------------------------------------- queries

    def reverse_adjacency(self) -> dict[str, list[Edge]]:
        rev: dict[str, list[Edge]] = defaultdict(list)
        for e in self.edges.values():
            rev[e.dst].append(e)
        return rev

    def forward_adjacency(self) -> dict[str, list[Edge]]:
        fwd: dict[str, list[Edge]] = defaultdict(list)
        for e in self.edges.values():
            fwd[e.src].append(e)
        return fwd


_CONF_RANK = {"low": 0, "medium": 1, "high": 2}


class _FnContext(ast.NodeVisitor):
    """Resolves the names used inside one symbol's body and records edges on the index."""

    def __init__(self, index: ProjectIndex, sym: Symbol, mod: ModuleInfo, cls_id: str | None, self_name: str | None):
        self.ix = index
        self.sym = sym
        self.mod = mod
        self.cls_id = cls_id
        self.self_name = self_name
        self.locals: set[str] = set()
        self.local_scope: dict[str, Binding] = {}
        self.local_types: dict[str, str] = {}
        self._skip: set[int] = set()

    # ------------------------------------------------------------ preparation
    def prepare(self, node: ast.AST) -> None:
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            a = node.args
            for arg in list(a.posonlyargs) + list(a.args) + list(a.kwonlyargs):
                self.locals.add(arg.arg)
                c = self.ix.annotation_class(arg.annotation, self.mod)
                if c:
                    self.local_types[arg.arg] = c
            if a.vararg:
                self.locals.add(a.vararg.arg)
            if a.kwarg:
                self.locals.add(a.kwarg.arg)
        for n in ast.walk(node):
            if isinstance(n, ast.Name) and isinstance(n.ctx, (ast.Store, ast.Del)):
                self.locals.add(n.id)
            elif isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)) and n is not node:
                self.locals.add(n.name)
            elif isinstance(n, ast.ExceptHandler) and n.name:
                self.locals.add(n.name)
            elif isinstance(n, ast.Import) and n is not node:
                for al in n.names:
                    imp = ImportInfo("import", al.name, None, al.asname, 0, n.lineno)
                    self.ix._bind_import(self.mod, imp, self.local_scope)
                    self.locals.add(al.asname or al.name.split(".")[0])
            elif isinstance(n, ast.ImportFrom) and n is not node:
                for al in n.names:
                    imp = ImportInfo("from", n.module or "", al.name, al.asname, n.level or 0, n.lineno)
                    self.ix._bind_import(self.mod, imp, self.local_scope)
                    self.locals.add(al.asname or al.name)
        # local variable types from constructor calls / annotations
        for n in ast.walk(node):
            t = v = ann = None
            if isinstance(n, ast.Assign) and len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
                t, v = n.targets[0].id, n.value
            elif isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name):
                t, v, ann = n.target.id, n.value, n.annotation
            elif isinstance(n, ast.withitem) and isinstance(n.optional_vars, ast.Name):
                t, v = n.optional_vars.id, n.context_expr
            if t is None:
                continue
            cls = self.ix.annotation_class(ann, self.mod, self.local_scope) if ann is not None else None
            if cls is None and isinstance(v, ast.Call):
                cls = self._class_of_call(v)
            if cls is None and isinstance(v, ast.Attribute) and isinstance(v.value, ast.Name) and v.value.id == self.self_name and self.cls_id:
                cls = self._attr_type(self.cls_id, v.attr)
            if cls:
                self.local_types[t] = cls

    def _attr_type(self, class_id: str, attr: str) -> str | None:
        for c in self.ix.mro(class_id):
            t = self.ix.class_attr_types.get(c, {}).get(attr)
            if t:
                return t
        return None

    def _class_of_call(self, call: ast.Call) -> str | None:
        d = dotted_name(call.func)
        if not d:
            return None
        res = self._resolve_dotted(d.split("."))
        if res and res[0] == "sym":
            s = self.ix.symbols.get(res[1])
            if s and s.kind == "class":
                return s.id
        return None

    # ------------------------------------------------------------- resolution
    def _resolve_dotted(self, parts: list[str]) -> tuple[str, str] | None:
        root = parts[0]
        if root in self.locals and root not in self.local_scope:
            return None
        return self.ix.resolve_chain(parts, self.mod, self.local_scope)

    def _expr_class(self, expr: ast.expr) -> str | None:
        """Best-effort static type (project class id) of an expression."""
        if isinstance(expr, ast.Name):
            if expr.id == self.self_name and self.cls_id:
                return self.cls_id
            if expr.id in self.local_types:
                return self.local_types[expr.id]
            return None
        if isinstance(expr, ast.Attribute):
            if isinstance(expr.value, ast.Name) and expr.value.id == self.self_name and self.cls_id:
                return self._attr_type(self.cls_id, expr.attr)
            base = self._expr_class(expr.value)
            if base:
                return self._attr_type(base, expr.attr)
            return None
        if isinstance(expr, ast.Call):
            return self._class_of_call(expr)
        return None

    def _targets_for_call(self, func: ast.expr) -> list[tuple[str, str, bool, str]]:
        """Return [(dst_id, confidence, bound, kind)] for a call target. ``kind`` is calls|instantiates."""
        out: list[tuple[str, str, bool, str]] = []
        if isinstance(func, ast.Name):
            res = self._resolve_dotted([func.id])
            if res:
                out.extend(self._from_resolution(res, via_instance=False))
            return out
        if isinstance(func, ast.Attribute):
            # super().method()
            if (
                isinstance(func.value, ast.Call)
                and isinstance(func.value.func, ast.Name)
                and func.value.func.id == "super"
                and self.cls_id
            ):
                m = self.ix.find_member(self.cls_id, func.attr, skip_self=True)
                if m:
                    out.append((m, "high", True, "calls"))
                return out
            d = dotted_name(func)
            # Static type of the receiver (self, typed locals, self.attr, Foo().bar)
            recv_cls = self._expr_class(func.value)
            if recv_cls:
                m = self.ix.find_member(recv_cls, func.attr)
                if m:
                    conf = "high" if (isinstance(func.value, ast.Name) and func.value.id == self.self_name) else "medium"
                    out.append((m, conf, True, "calls"))
                    return out
            if d:
                parts = d.split(".")
                root_is_local = parts[0] in self.locals and parts[0] not in self.local_scope
                if not root_is_local:
                    res = self._resolve_dotted(parts)
                    if res:
                        got = self._from_resolution(res, via_instance=False)
                        if got:
                            return got
                        if res[0] in ("ext", "mod"):
                            return out
                # Unknown receiver: fall back to unique method-name matching (low confidence).
                name = func.attr
                if name not in _COMMON_METHOD_NAMES and not name.startswith("__"):
                    cands = self.ix.methods_by_name.get(name, [])
                    if 0 < len(cands) <= 3 and not (parts[0] == self.self_name and self.cls_id):
                        for c in cands:
                            out.append((c, "low", True, "calls"))
            elif isinstance(func.value, (ast.Call, ast.Subscript)):
                name = func.attr
                if name not in _COMMON_METHOD_NAMES and not name.startswith("__"):
                    cands = self.ix.methods_by_name.get(name, [])
                    if 0 < len(cands) <= 2:
                        for c in cands:
                            out.append((c, "low", True, "calls"))
            return out
        return out

    def _from_resolution(self, res: tuple[str, str], via_instance: bool) -> list[tuple[str, str, bool, str]]:
        kind, target = res
        if kind == "removed":
            return [(target, "high", False, "calls_removed")]
        if kind != "sym":
            return []
        s = self.ix.symbols.get(target)
        if s is None:
            return []
        if s.kind == "class":
            out = [(s.id, "high", True, "instantiates")]
            init = self.ix.find_member(s.id, "__init__")
            if init:
                out.append((init, "high", True, "calls"))
            return out
        if s.kind == "method":
            # `Class.method(obj, ...)` => unbound call (first parameter passed explicitly)
            return [(s.id, "high", s.is_classmethod, "calls")]
        if s.kind in ("function",):
            return [(s.id, "high", False, "calls")]
        return [(s.id, "high", False, "uses")]

    # --------------------------------------------------------------- visiting
    def handle_decorator(self, d: ast.expr) -> None:
        target = d.func if isinstance(d, ast.Call) else d
        name = dotted_name(target)
        if name:
            res = self._resolve_dotted(name.split("."))
            if res and res[0] == "sym" and res[1] in self.ix.symbols:
                self.ix._add_edge(self.sym.id, res[1], "decorates", "high", getattr(d, "lineno", 0))
            elif res and res[0] == "removed":
                self.ix._add_edge(self.sym.id, res[1], "decorates", "high", getattr(d, "lineno", 0), dangling=True)
        if isinstance(d, ast.Call):
            for a in d.args:
                self.visit(a)
            for k in d.keywords:
                self.visit(k.value)

    def visit_Call(self, node: ast.Call) -> None:
        targets = self._targets_for_call(node.func)
        n_pos = sum(1 for a in node.args if not isinstance(a, ast.Starred))
        star = any(isinstance(a, ast.Starred) for a in node.args)
        kws = [k.arg for k in node.keywords if k.arg]
        dstar = any(k.arg is None for k in node.keywords)
        for dst, conf, bound, kind in targets:
            call = CallSite(node.lineno, n_pos, kws, star, dstar, bound)
            if kind == "calls_removed":
                self.ix._add_edge(self.sym.id, dst, "calls", conf, node.lineno, call, dangling=True)
            elif kind == "instantiates":
                self.ix._add_edge(self.sym.id, dst, "instantiates", conf, node.lineno)
            else:
                k = "uses" if self.ix.symbols.get(dst) and self.ix.symbols[dst].kind == "variable" else "calls"
                self.ix._add_edge(self.sym.id, dst, k, conf, node.lineno, call if k == "calls" else None)
        # Don't treat the callee expression itself as a plain reference.
        self._skip.add(id(node.func))
        if not isinstance(node.func, (ast.Name, ast.Attribute)) or (
            isinstance(node.func, ast.Attribute) and dotted_name(node.func) is None
        ):
            self.visit(node.func)
        elif isinstance(node.func, ast.Attribute) and dotted_name(node.func) is not None:
            pass  # pure dotted chain: fully handled above
        for a in node.args:
            self.visit(a)
        for k in node.keywords:
            self.visit(k.value)

    def visit_Name(self, node: ast.Name) -> None:
        if id(node) in self._skip or not isinstance(node.ctx, ast.Load):
            return
        if node.id in self.locals and node.id not in self.local_scope:
            return
        res = self._resolve_dotted([node.id])
        self._record_reference(res, node.lineno)

    def visit_Attribute(self, node: ast.Attribute) -> None:
        if id(node) in self._skip:
            if dotted_name(node) is None:
                self.visit(node.value)
            return
        d = dotted_name(node)
        if d and isinstance(node.ctx, ast.Load):
            parts = d.split(".")
            if not (parts[0] in self.locals and parts[0] not in self.local_scope):
                res = self._resolve_dotted(parts)
                if res and res[0] in ("sym", "removed"):
                    self._record_reference(res, node.lineno)
                    return
            # method reference on a typed receiver (callbacks: `self.on_done`)
            recv = self._expr_class(node.value)
            if recv:
                m = self.ix.find_member(recv, node.attr)
                if m:
                    self.ix._add_edge(self.sym.id, m, "uses", "medium", node.lineno)
            return
        self.visit(node.value)

    def _record_reference(self, res: tuple[str, str] | None, line: int) -> None:
        if not res:
            return
        kind, target = res
        if kind == "removed":
            self.ix._add_edge(self.sym.id, target, "uses", "high", line, dangling=True)
        elif kind == "sym" and target in self.ix.symbols and target != self.sym.id:
            self.ix._add_edge(self.sym.id, target, "uses", "high", line)

    def visit_FunctionDef(self, node: ast.FunctionDef) -> None:  # nested function: part of the parent
        for d in node.decorator_list:
            self.visit(d)
        for stmt in node.body:
            self.visit(stmt)

    visit_AsyncFunctionDef = visit_FunctionDef  # type: ignore[assignment]

    def visit_ClassDef(self, node: ast.ClassDef) -> None:  # local class: part of the parent
        for stmt in node.body:
            self.visit(stmt)


# ---------------------------------------------------------------- binding check


def check_binding(target: Symbol, call: CallSite) -> str | None:
    """Return a human readable reason if ``call`` cannot be bound to ``target``'s signature, else ``None``."""
    if {d.split(".")[-1] for d in target.decorators} - _BINDING_SAFE_DECORATORS:
        return None  # decorators may change the effective signature
    params = list(target.params)
    if call.bound and not target.is_static and params and params[0].kind in ("posonly", "normal"):
        params = params[1:]
    positional = [p for p in params if p.kind in ("posonly", "normal")]
    has_vararg = any(p.kind == "vararg" for p in params)
    has_kwarg = any(p.kind == "kwarg" for p in params)
    if call.n_pos > len(positional) and not has_vararg:
        return f"passes {call.n_pos} positional argument(s) but the function accepts at most {len(positional)}"
    bound_pos = {p.name for p in positional[: call.n_pos]}
    named_ok = {p.name for p in params if p.kind in ("normal", "kwonly")}
    for k in call.kw:
        if k in bound_pos:
            return f"got multiple values for argument '{k}'"
        if k not in named_ok and not has_kwarg:
            return f"unexpected keyword argument '{k}'"
    if call.star or call.dstar:
        return None
    missing = [
        p.name for p in params
        if p.required and p.kind in ("posonly", "normal", "kwonly") and p.name not in bound_pos and p.name not in call.kw
    ]
    if missing:
        return "missing required argument(s): " + ", ".join(f"'{m}'" for m in missing)
    return None
