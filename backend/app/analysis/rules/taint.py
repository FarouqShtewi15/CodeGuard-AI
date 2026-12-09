"""Tiny intra-procedural taint tracker.

Levels:
  2 = value comes from a real untrusted source (HTTP request data, ``input()``, ``sys.argv``,
      parameters of a web handler)
  1 = value comes from an ordinary function parameter (unknown trust)
  0 = no evidence of external influence

It is deliberately simple (flow-insensitive, no inter-procedural analysis); its job is to rank
injection-style findings by evidence rather than to prove exploitability.
"""
from __future__ import annotations

import ast

from ..pyparse import dotted_name

_REQUEST_ROOTS = {"request", "flask.request", "starlette.requests.Request"}
_REQUEST_ATTRS = {
    "args", "form", "json", "values", "cookies", "headers", "data", "files", "GET", "POST", "body",
    "query_params", "path_params", "params", "get_json", "get_data", "COOKIES", "META", "FILES", "query",
    "match_info", "rel_url", "stream",
}
_SANITIZERS = {
    "int", "float", "bool", "len", "quote", "quote_plus", "escape", "secure_filename", "basename",
    "UUID", "uuid4", "shlex.quote", "re.escape", "html.escape", "markupsafe.escape", "bleach.clean",
    "isdigit", "isalnum", "fspath_safe", "abs", "round", "ord", "hash", "id", "bytes.fromhex",
}
_HANDLER_DECORATOR_HINTS = ("route", "get", "post", "put", "delete", "patch", "api_view", "websocket", "endpoint")
_NON_USER_PARAMS = {"self", "cls", "db", "session", "request", "current_user", "background_tasks", "response", "settings", "config"}


def is_handler(fn: ast.FunctionDef | ast.AsyncFunctionDef) -> bool:
    for d in fn.decorator_list:
        target = d.func if isinstance(d, ast.Call) else d
        name = dotted_name(target) or ""
        last = name.split(".")[-1].lower()
        if last in _HANDLER_DECORATOR_HINTS or "route" in last:
            return True
    return False


class Taint:
    def __init__(self) -> None:
        self.levels: dict[str, int] = {}
        self.composed: set[str] = set()  # names bound to dynamically-composed strings

    # ---- expression analysis -------------------------------------------------
    def level(self, node: ast.AST | None) -> int:
        if node is None:
            return 0
        if isinstance(node, ast.Constant):
            return 0
        if isinstance(node, ast.Name):
            return self.levels.get(node.id, 0)
        if isinstance(node, ast.Call):
            fn = dotted_name(node.func) or ""
            last = fn.split(".")[-1]
            if fn in _SANITIZERS or last in _SANITIZERS:
                return 0
            if fn == "input" or fn.endswith(".input"):
                return 2
            best = self.level(node.func) if not isinstance(node.func, ast.Name) else 0
            for a in node.args:
                best = max(best, self.level(a))
            for k in node.keywords:
                best = max(best, self.level(k.value))
            return best
        if isinstance(node, ast.Attribute):
            d = dotted_name(node)
            if d:
                root = d.split(".")[0]
                if root in ("request",) or d.startswith("flask.request"):
                    return 2
                if d in ("sys.argv",) or d.startswith("sys.argv"):
                    return 2
            return self.level(node.value)
        if isinstance(node, ast.Subscript):
            d = dotted_name(node.value)
            if d and (d == "sys.argv" or d.split(".")[0] == "request"):
                return 2
            return max(self.level(node.value), self.level(node.slice))
        best = 0
        for child in ast.iter_child_nodes(node):
            best = max(best, self.level(child))
        return best

    def is_composed(self, node: ast.AST | None) -> bool:
        """True when the expression builds a string dynamically (f-string, %, +, .format, join)."""
        if node is None:
            return False
        if isinstance(node, ast.JoinedStr):
            return any(isinstance(v, ast.FormattedValue) for v in node.values)
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod):
            left_str = (isinstance(node.left, ast.Constant) and isinstance(node.left.value, str)) or isinstance(node.left, ast.JoinedStr)
            return left_str and not isinstance(node.right, ast.Constant)
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            sides = (node.left, node.right)
            has_str = any(
                (isinstance(s, ast.Constant) and isinstance(s.value, str)) or isinstance(s, ast.JoinedStr) or self.is_composed(s)
                for s in sides
            )
            return has_str and any(not isinstance(s, ast.Constant) for s in sides)
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Attribute):
            if node.func.attr == "format" and isinstance(node.func.value, (ast.Constant, ast.JoinedStr, ast.Name)):
                return bool(node.args or node.keywords)
            if node.func.attr == "join" and isinstance(node.func.value, ast.Constant):
                return any(not isinstance(a, ast.Constant) for a in node.args)
        if isinstance(node, ast.Name):
            return node.id in self.composed
        return False

    # ---- propagation ---------------------------------------------------------
    @staticmethod
    def _targets(node: ast.AST) -> list[str]:
        if isinstance(node, ast.Name):
            return [node.id]
        if isinstance(node, (ast.Tuple, ast.List)):
            out: list[str] = []
            for e in node.elts:
                out.extend(Taint._targets(e))
            return out
        if isinstance(node, ast.Starred):
            return Taint._targets(node.value)
        return []

    def _bind(self, names: list[str], lvl: int, composed: bool) -> bool:
        changed = False
        for n in names:
            if lvl > self.levels.get(n, 0):
                self.levels[n] = lvl
                changed = True
            if composed and n not in self.composed:
                self.composed.add(n)
                changed = True
        return changed

    def analyse(self, scope: ast.AST, params: list[str], handler: bool) -> None:
        for p in params:
            if p in _NON_USER_PARAMS and not handler:
                continue
            if p in ("self", "cls"):
                continue
            self.levels[p] = 2 if (handler and p not in _NON_USER_PARAMS) else 1
        for _ in range(3):  # cheap fixed-point for loops / reordered assignments
            changed = False
            for n in ast.walk(scope):
                if isinstance(n, ast.Assign):
                    lvl = self.level(n.value)
                    comp = self.is_composed(n.value)
                    for t in n.targets:
                        changed |= self._bind(self._targets(t), lvl, comp)
                elif isinstance(n, ast.AnnAssign) and n.value is not None:
                    changed |= self._bind(self._targets(n.target), self.level(n.value), self.is_composed(n.value))
                elif isinstance(n, ast.AugAssign):
                    lvl = max(self.level(n.value), self.level(n.target))
                    comp = self.is_composed(n.value) or (isinstance(n.op, ast.Add) and lvl > 0)
                    changed |= self._bind(self._targets(n.target), lvl, comp)
                elif isinstance(n, (ast.For, ast.AsyncFor)):
                    changed |= self._bind(self._targets(n.target), self.level(n.iter), False)
                elif isinstance(n, ast.comprehension):
                    changed |= self._bind(self._targets(n.target), self.level(n.iter), False)
                elif isinstance(n, ast.NamedExpr):
                    changed |= self._bind(self._targets(n.target), self.level(n.value), self.is_composed(n.value))
                elif isinstance(n, ast.withitem) and n.optional_vars is not None:
                    changed |= self._bind(self._targets(n.optional_vars), self.level(n.context_expr), False)
            if not changed:
                break


def build_taint(fn: ast.FunctionDef | ast.AsyncFunctionDef | ast.Module) -> Taint:
    t = Taint()
    if isinstance(fn, ast.Module):
        t.analyse(fn, [], False)
        return t
    a = fn.args
    params = [x.arg for x in list(a.posonlyargs) + list(a.args) + list(a.kwonlyargs)]
    if a.vararg:
        params.append(a.vararg.arg)
    if a.kwarg:
        params.append(a.kwarg.arg)
    t.analyse(fn, params, is_handler(fn))
    return t
