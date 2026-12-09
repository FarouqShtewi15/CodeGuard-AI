"""AST + token based scanner implementing the security / bug / quality rules."""
from __future__ import annotations

import ast
import builtins
import io
import re
import tokenize
from dataclasses import dataclass, field
from typing import Any, Iterator

from ..pyparse import ModuleInfo, dotted_name, is_docstring_stmt, sha, unparse
from .catalog import RULES_BY_ID
from .taint import Taint, build_taint

_BUILTIN_NAMES = {n for n in dir(builtins) if not n.startswith("_")}
_SHADOW_WATCH = {
    "list", "dict", "set", "str", "int", "float", "id", "type", "input", "filter", "map", "sum", "min", "max",
    "len", "hash", "format", "object", "bytes", "all", "any", "next", "iter", "vars", "dir", "open", "range",
    "zip", "sorted", "reversed", "round", "abs", "bool", "tuple", "slice", "compile", "exec", "eval", "repr",
    "ord", "chr", "print", "property", "super", "file",
}
_SEVERITY_UP = {"info": "low", "low": "medium", "medium": "high", "high": "critical", "critical": "critical"}
_SEVERITY_DOWN = {"critical": "high", "high": "medium", "medium": "low", "low": "low", "info": "info"}

_SECRET_NAME = re.compile(
    r"(?i)(pass(word|wd|phrase)?$|^pwd|(^|_)pwd($|_)|secret|api[_-]?key|apikey|auth[_-]?token|access[_-]?token|"
    r"refresh[_-]?token|(^|_)token$|private[_-]?key|client[_-]?secret|credential|signing[_-]?key|"
    r"encryption[_-]?key|aws_secret|(^|_)passw)"
)
_EXCLUDE_TOKENS = {
    "url", "uri", "path", "file", "field", "name", "type", "header", "label", "prefix", "suffix", "endpoint", "env",
    "expire", "expires", "ttl", "length", "len", "min", "max", "pattern", "regex", "format", "text", "message", "msg",
    "hint", "placeholder", "help", "route", "param", "params", "schema", "form", "required", "policy", "reset",
    "forgot", "page", "view", "class", "model", "dir", "prompt", "ui", "input", "id", "key_name", "claim", "scope",
}


class _TokenExclude:
    """Whole-token match (so ``admin_password`` is not excluded because it contains ``min``)."""

    @staticmethod
    def search(name: str) -> bool:
        spaced = re.sub(r"([a-z0-9])([A-Z])", r"_", name)
        return any(t in _EXCLUDE_TOKENS for t in re.split(r"[^A-Za-z0-9]+", spaced.lower()) if t)


_SECRET_EXCLUDE = _TokenExclude()
_PLACEHOLDER = re.compile(
    r"(?i)^(<.*>|\$\{.*\}|\{\{.*\}\}|%\(.*\)s|x{3,}|\*{3,}|\.{3}|your[_\- ].*|example.*|none|null|true|false|"
    r"test|todo|dummy|placeholder|env:.*|[a-z_]+\.[a-z_.]+)$"
)
_TOKEN_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("AWS access key id", re.compile(r"\bAKIA[0-9A-Z]{16}\b")),
    ("GitHub token", re.compile(r"\bgh[pousr]_[A-Za-z0-9]{30,}\b")),
    ("Slack token", re.compile(r"\bxox[baprs]-[A-Za-z0-9-]{10,}\b")),
    ("Stripe live key", re.compile(r"\b[sr]k_live_[0-9a-zA-Z]{16,}\b")),
    ("API secret key (sk-...)", re.compile(r"\bsk-[A-Za-z0-9_-]{24,}\b")),
    ("Google API key", re.compile(r"\bAIza[0-9A-Za-z_-]{35}\b")),
    ("Private key block", re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH |DSA |PGP )?PRIVATE KEY")),
    ("JSON Web Token", re.compile(r"\beyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]{8,}\b")),
]
_RANDOM_FUNCS = {"random", "randint", "choice", "choices", "randrange", "getrandbits", "sample", "shuffle", "uniform", "randbytes"}
_SECURITY_VALUE_NAME = re.compile(
    r"(?i)(token|secret|passw|otp|nonce|salt|session|csrf|api_?key|pin_?code|reset|verif|auth|invite|temp_?pass|signature)"
)
_TODO = re.compile(r"\b(TODO|FIXME|HACK|XXX)\b[:\s]?(.*)", re.IGNORECASE)
_SQL_METHODS = {"execute", "executemany", "executescript", "raw", "extra", "read_sql", "read_sql_query", "mogrify"}
_HTTP_VERBS = {"get", "post", "put", "delete", "patch", "head", "options", "request"}
_DEBUG_NAMES = {"DEBUG", "FLASK_DEBUG", "TEMPLATE_DEBUG", "DEBUG_PROPAGATE_EXCEPTIONS"}
_BOOL_SECURE_NAMES = {
    "SESSION_COOKIE_SECURE", "CSRF_COOKIE_SECURE", "SESSION_COOKIE_HTTPONLY", "SECURE_SSL_REDIRECT",
    "CSRF_COOKIE_HTTPONLY", "WTF_CSRF_ENABLED",
}


@dataclass
class RawFinding:
    rule_id: str
    severity: str
    confidence: str
    message: str
    line: int
    end_line: int
    column: int
    snippet: str
    symbol: str | None
    fp_key: str
    data: dict[str, Any] = field(default_factory=dict)
    file: str = ""


def is_test_path(path: str) -> bool:
    p = path.replace("\\", "/").lower()
    base = p.rsplit("/", 1)[-1]
    return (
        base.startswith("test_") or base.endswith("_test.py") or base == "conftest.py"
        or "/tests/" in "/" + p or "/test/" in "/" + p
    )


def walk_no_nested(fn: ast.AST) -> Iterator[ast.AST]:
    """Walk a function body without descending into nested function / class definitions."""
    stack = list(ast.iter_child_nodes(fn))
    while stack:
        n = stack.pop()
        yield n
        if isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
            continue
        stack.extend(ast.iter_child_nodes(n))


class Scanner(ast.NodeVisitor):
    def __init__(self, mod: ModuleInfo):
        self.mod = mod
        self.lines = mod.lines
        self.is_test = is_test_path(mod.path)
        self.findings: list[RawFinding] = []
        self._seen: set[tuple[str, int, str]] = set()
        self.fn_stack: list[ast.FunctionDef | ast.AsyncFunctionDef] = []
        self.class_stack: list[ast.ClassDef] = []
        assert mod.tree is not None
        module_code = ast.Module(
            body=[st for st in mod.tree.body if not isinstance(st, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))],
            type_ignores=[],
        )
        self.taint_stack: list[Taint] = [build_taint(module_code)]
        self._assign_names: list[list[str]] = []
        self._main_guard = 0
        self._with_calls: set[int] = set()
        self._prints = 0
        self._asserts = 0
        # smallest-enclosing-symbol lookup
        spans = [
            (s.end_line - s.line, s.line, s.end_line, s.id)
            for s in mod.symbols.values()
            if s.kind in ("function", "method", "class", "variable")
        ]
        spans.sort()
        self._spans = spans
        self._module_sym = f"{mod.module}.<module>"
        for n in ast.walk(mod.tree):
            if isinstance(n, (ast.With, ast.AsyncWith)):
                for item in n.items:
                    self._with_calls.add(id(item.context_expr))
                    ce = item.context_expr
                    if isinstance(ce, ast.Call):  # closing(open(...)) / contextlib wrappers
                        for a in ce.args:
                            self._with_calls.add(id(a))

    # ------------------------------------------------------------------ plumbing
    @property
    def taint(self) -> Taint:
        return self.taint_stack[-1]

    def run(self) -> list[RawFinding]:
        assert self.mod.tree is not None
        self.visit(self.mod.tree)
        self._scan_comments()
        self._check_unused_imports()
        return self.findings

    def symbol_at(self, line: int) -> str | None:
        for _, s, e, sid in self._spans:
            if s <= line <= e:
                return sid
        return self._module_sym if f"{self.mod.module}.<module>" in self.mod.symbols else None

    def qname(self, node: ast.AST) -> str:
        d = dotted_name(node)
        if not d:
            return ""
        root, _, rest = d.partition(".")
        full = self.mod.alias_map.get(root)
        if full:
            return full + ("." + rest if rest else "")
        return d

    def report(
        self,
        rule_id: str,
        node: ast.AST | None,
        message: str,
        *,
        severity: str | None = None,
        confidence: str = "high",
        data: dict[str, Any] | None = None,
        fp: str | None = None,
        line: int | None = None,
        end_line: int | None = None,
        col: int | None = None,
    ) -> None:
        meta = RULES_BY_ID[rule_id]
        ln = line if line is not None else getattr(node, "lineno", 1)
        end = end_line if end_line is not None else getattr(node, "end_lineno", ln) or ln
        key = (rule_id, ln, "" if rule_id == "CG-S004" else (fp or ""))
        if key in self._seen:
            return
        self._seen.add(key)
        seg = self.lines[ln - 1 : min(end, ln + 2)]
        indent = min((len(l) - len(l.lstrip()) for l in seg if l.strip()), default=0)
        snippet = "\n".join(l[indent:].rstrip() for l in seg)[:300]
        if fp is None:
            fp = ast.dump(node, include_attributes=False)[:600] if node is not None else message
        self.findings.append(
            RawFinding(
                rule_id=rule_id,
                severity=severity or meta.severity,
                confidence=confidence,
                message=message,
                line=ln,
                end_line=end,
                column=col if col is not None else getattr(node, "col_offset", 0),
                snippet=snippet,
                symbol=self.symbol_at(ln),
                fp_key=fp,
                data=data or {},
            )
        )

    def _graded(self, base: str, arg: ast.AST | None, composed_required: bool = False) -> tuple[str, str, str] | None:
        """Severity/confidence graded by how much evidence there is that ``arg`` is attacker influenced."""
        if arg is None or isinstance(arg, ast.Constant):
            return None
        if composed_required and not self.taint.is_composed(arg):
            return None
        lvl = self.taint.level(arg)
        if lvl >= 2:
            return _SEVERITY_UP[base], "high", "untrusted_input"
        if lvl == 1:
            return base, "medium", "parameter"
        return _SEVERITY_DOWN[base], "low", "dynamic"

    # ---------------------------------------------------------------- traversal
    def visit(self, node: ast.AST) -> Any:  # noqa: D401
        for fld in ("body", "orelse", "finalbody"):
            block = getattr(node, fld, None)
            if isinstance(block, list) and block and isinstance(block[0], ast.stmt):
                self._check_unreachable(block)
        return super().visit(node)

    def _check_unreachable(self, block: list[ast.stmt]) -> None:
        for i, st in enumerate(block[:-1]):
            if isinstance(st, (ast.Return, ast.Raise, ast.Continue, ast.Break)):
                nxt = block[i + 1]
                kind = type(st).__name__.lower()
                self.report("CG-Q005", nxt, f"Code after `{kind}` can never run", data={"after": kind})
                break

    def visit_ClassDef(self, node: ast.ClassDef) -> None:
        self.class_stack.append(node)
        self.generic_visit(node)
        self.class_stack.pop()

    def visit_If(self, node: ast.If) -> None:
        guard = (
            isinstance(node.test, ast.Compare)
            and isinstance(node.test.left, ast.Name)
            and node.test.left.id == "__name__"
        )
        if guard:
            self._main_guard += 1
        self.generic_visit(node)
        if guard:
            self._main_guard -= 1

    def visit_FunctionDef(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        self._check_function(node)
        self.fn_stack.append(node)
        self.taint_stack.append(build_taint(node))
        self.generic_visit(node)
        self._check_unclosed_files(node)
        self.taint_stack.pop()
        self.fn_stack.pop()

    visit_AsyncFunctionDef = visit_FunctionDef  # type: ignore[assignment]

    # ----------------------------------------------------------- function checks
    def _check_function(self, fn: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        sym = f"{self.mod.module}.{fn.name}"
        a = fn.args
        # Q003 mutable default
        for d in list(a.defaults) + [d for d in a.kw_defaults if d is not None]:
            if isinstance(d, (ast.List, ast.Dict, ast.Set)) or (
                isinstance(d, ast.Call) and (dotted_name(d.func) or "") in ("list", "dict", "set", "defaultdict", "deque", "collections.defaultdict")
            ):
                self.report("CG-Q003", d, f"Parameter default `{unparse(d, 40)}` is shared between calls", data={"function": fn.name})
        # Q006 complexity / Q007 size
        from ..pyparse import cyclomatic

        cx = cyclomatic(fn)
        if cx > 10:
            sev = "low" if cx <= 15 else "medium" if cx <= 25 else "high"
            self.report(
                "CG-Q006", fn, f"`{fn.name}` has cyclomatic complexity {cx}", severity=sev,
                fp=f"Q006:{fn.name}:{self._qual(fn)}", data={"complexity": cx}, end_line=fn.lineno,
            )
        loc = (fn.end_lineno or fn.lineno) - fn.lineno + 1
        n_params = len([p for p in list(a.posonlyargs) + list(a.args) + list(a.kwonlyargs) if p.arg not in ("self", "cls")])
        if (loc > 80 or n_params > 7) and not self.is_test:
            why = f"{loc} lines" if loc > 80 else f"{n_params} parameters"
            self.report(
                "CG-Q007", fn, f"`{fn.name}` is oversized ({why})",
                fp=f"Q007:{self._qual(fn)}:{'loc' if loc > 80 else 'params'}", data={"loc": loc, "params": n_params},
                end_line=fn.lineno,
            )
        # Q010 stub
        body = fn.body
        has_doc = bool(body) and is_docstring_stmt(body[0])
        real = body[1:] if has_doc else body
        decos = {(dotted_name(d.func if isinstance(d, ast.Call) else d) or "").split(".")[-1] for d in fn.decorator_list}
        cls = self.class_stack[-1] if self.class_stack else None
        cls_bases = {(dotted_name(b) or "").split(".")[-1] for b in cls.bases} if cls else set()
        if (
            len(real) == 1 and not has_doc and not (decos & {"abstractmethod", "overload", "abstractproperty"})
            and not (cls_bases & {"Protocol", "ABC", "ABCMeta", "Exception", "TypedDict"})
            and not (fn.name.startswith("__") and fn.name.endswith("__"))
        ):
            st = real[0]
            is_pass = isinstance(st, ast.Pass) or (isinstance(st, ast.Expr) and isinstance(st.value, ast.Constant) and st.value.value is Ellipsis)
            is_nie = (
                isinstance(st, ast.Raise) and st.exc is not None
                and (dotted_name(st.exc.func if isinstance(st.exc, ast.Call) else st.exc) or "") == "NotImplementedError"
            )
            if (is_pass or is_nie) and not self.is_test:
                self.report(
                    "CG-Q010", fn, f"`{fn.name}` has a placeholder body",
                    severity="info" if is_nie else "low", fp=f"Q010:{self._qual(fn)}", end_line=fn.lineno,
                )
        # Q011 shadowed builtins
        if not self.is_test:
            names = [p.arg for p in list(a.posonlyargs) + list(a.args) + list(a.kwonlyargs)]
            for n in walk_no_nested(fn):
                if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store):
                    names.append(n.id)
            shadowed = sorted({n for n in names if n in _SHADOW_WATCH})
            for n in shadowed[:2]:
                self.report("CG-Q011", fn, f"`{n}` shadows the built-in `{n}` in `{fn.name}`", fp=f"Q011:{self._qual(fn)}:{n}", end_line=fn.lineno, data={"name": n})
        # Q014 unused locals
        self._check_unused_locals(fn)
        # Q017 inconsistent returns
        rets = [n for n in walk_no_nested(fn) if isinstance(n, ast.Return)]
        is_gen = any(isinstance(n, (ast.Yield, ast.YieldFrom)) for n in walk_no_nested(fn))
        if rets and not is_gen and fn.name != "__init__":
            valued = [r for r in rets if r.value is not None and not (isinstance(r.value, ast.Constant) and r.value.value is None)]
            bare = [r for r in rets if r.value is None]
            if valued and bare:
                self.report("CG-Q017", bare[0], f"`{fn.name}` returns a value on some paths and nothing on others", fp=f"Q017:{self._qual(fn)}", data={"function": fn.name})

    def _qual(self, fn: ast.AST) -> str:
        sid = self.symbol_at(getattr(fn, "lineno", 1)) or ""
        return sid

    def _check_unused_locals(self, fn: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        if self.is_test:
            return
        loaded: set[str] = set()
        special = False
        declared: set[str] = set()
        for n in ast.walk(fn):
            if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Load):
                loaded.add(n.id)
                if n.id in ("locals", "vars", "eval", "exec"):
                    special = True
            elif isinstance(n, (ast.Global, ast.Nonlocal)):
                declared.update(n.names)
        if special:
            return
        assigned: dict[str, ast.AST] = {}
        for n in walk_no_nested(fn):
            if isinstance(n, ast.Assign):
                for t in n.targets:
                    if isinstance(t, ast.Name):
                        assigned.setdefault(t.id, t)
            elif isinstance(n, ast.AnnAssign) and isinstance(n.target, ast.Name) and n.value is not None:
                assigned.setdefault(n.target.id, n.target)
        unused = [(nm, nd) for nm, nd in assigned.items() if nm not in loaded and nm not in declared and not nm.startswith("_")]
        for nm, nd in unused[:3]:
            self.report("CG-Q014", nd, f"`{nm}` is assigned in `{fn.name}` but never used", fp=f"Q014:{self._qual(fn)}:{nm}", data={"name": nm})

    def _check_unclosed_files(self, fn: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
        if self.is_test:
            return
        closed: set[str] = set()
        returned: set[str] = set()
        for n in ast.walk(fn):
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and n.func.attr == "close" and isinstance(n.func.value, ast.Name):
                closed.add(n.func.value.id)
            elif isinstance(n, ast.Return) and n.value is not None:
                for m in ast.walk(n.value):
                    if isinstance(m, ast.Name):
                        returned.add(m.id)
            elif isinstance(n, (ast.withitem,)) and isinstance(n.context_expr, ast.Name):
                closed.add(n.context_expr.id)
        for n in walk_no_nested(fn):
            if isinstance(n, ast.Assign) and isinstance(n.value, ast.Call) and self._is_open(n.value) and id(n.value) not in self._with_calls:
                if len(n.targets) == 1 and isinstance(n.targets[0], ast.Name):
                    nm = n.targets[0].id
                    if nm in closed or nm in returned:
                        continue
                    self.report("CG-Q012", n.value, f"`{nm} = open(...)` is never closed", confidence="medium", data={"name": nm})
                # assignments to attributes (self.f = open()) are intentional long-lived handles

    @staticmethod
    def _is_open(call: ast.Call) -> bool:
        return isinstance(call.func, ast.Name) and call.func.id == "open"

    # ------------------------------------------------------------------ handlers
    def visit_ExceptHandler(self, node: ast.ExceptHandler) -> None:
        body_is_noop = all(
            isinstance(s, (ast.Pass, ast.Continue)) or (isinstance(s, ast.Expr) and isinstance(s.value, ast.Constant))
            for s in node.body
        )
        if node.type is None:
            self.report("CG-Q001", node, "Bare `except:` catches everything, including KeyboardInterrupt", data={"noop": body_is_noop})
            if body_is_noop:
                self.report("CG-Q002", node, "Exception is caught and silently ignored", fp="bare-swallow")
        else:
            names = {(dotted_name(t) or "") for t in (node.type.elts if isinstance(node.type, ast.Tuple) else [node.type])}
            if body_is_noop and names & {"Exception", "BaseException"}:
                self.report("CG-Q002", node, "`except Exception` swallows the error without handling or logging it")
        self.generic_visit(node)

    def visit_Compare(self, node: ast.Compare) -> None:
        for op, comp in zip(node.ops, node.comparators):
            if isinstance(op, (ast.Eq, ast.NotEq)) and isinstance(comp, ast.Constant) and (comp.value is None or comp.value is True or comp.value is False):
                what = repr(comp.value)
                self.report("CG-Q004", node, f"Compare with `{what}` using `is`, not `{'==' if isinstance(op, ast.Eq) else '!='}`", data={"constant": what})
                break
        # CG-S004: hard-coded password comparison
        if not self.is_test and len(node.ops) == 1 and isinstance(node.ops[0], (ast.Eq, ast.NotEq)):
            left, right = node.left, node.comparators[0]
            for a, b in ((left, right), (right, left)):
                nm = a.id if isinstance(a, ast.Name) else a.attr if isinstance(a, ast.Attribute) else None
                if nm and isinstance(b, ast.Constant) and isinstance(b.value, str) and len(b.value) >= 3 and _SECRET_NAME.search(nm) and not _SECRET_EXCLUDE.search(nm):
                    self.report("CG-S004", node, f"`{nm}` is compared with a hard-coded value", fp=f"cmp:{nm}", data={"name": nm})
                    break
        self.generic_visit(node)

    def visit_Assert(self, node: ast.Assert) -> None:
        if not self.is_test and self._asserts < 3:
            self._asserts += 1
            self.report("CG-Q015", node, "`assert` is stripped when Python runs with -O")
        self.generic_visit(node)

    # -------------------------------------------------------------- assignments
    def visit_Assign(self, node: ast.Assign) -> None:
        names: list[str] = []
        for t in node.targets:
            names.extend(Taint._targets(t))
            if isinstance(t, ast.Attribute):
                names.append(t.attr)
        self._assign_names.append(names)
        for t in node.targets:
            self._check_assign_target(t, node.value, node)
        self.generic_visit(node)
        self._assign_names.pop()

    def visit_AnnAssign(self, node: ast.AnnAssign) -> None:
        if node.value is not None:
            self._assign_names.append(Taint._targets(node.target))
            self._check_assign_target(node.target, node.value, node)
            self.generic_visit(node)
            self._assign_names.pop()
        else:
            self.generic_visit(node)

    def _check_assign_target(self, target: ast.AST, value: ast.AST, node: ast.AST) -> None:
        name = None
        if isinstance(target, ast.Name):
            name = target.id
        elif isinstance(target, ast.Attribute):
            name = target.attr
        elif isinstance(target, ast.Subscript) and isinstance(target.slice, ast.Constant) and isinstance(target.slice.value, str):
            name = target.slice.value
        if not name:
            return
        # S004 hard-coded secret
        if isinstance(value, ast.Constant) and isinstance(value.value, str):
            self._maybe_secret(name, value.value, node)
        # S010 insecure configuration
        up = name.upper()
        if up in _DEBUG_NAMES and isinstance(value, ast.Constant) and value.value is True:
            self.report("CG-S010", node, f"`{name} = True` enables debug mode", fp=f"cfg:{name}")
        elif up == "ALLOWED_HOSTS" and isinstance(value, (ast.List, ast.Tuple)) and any(isinstance(e, ast.Constant) and e.value == "*" for e in value.elts):
            self.report("CG-S010", node, "`ALLOWED_HOSTS` allows every host", fp="cfg:allowed_hosts")
        elif up in _BOOL_SECURE_NAMES and isinstance(value, ast.Constant) and value.value is False:
            self.report("CG-S010", node, f"`{name} = False` weakens a browser security protection", fp=f"cfg:{name}")
        elif up in ("CORS_ORIGIN_ALLOW_ALL", "CORS_ALLOW_ALL_ORIGINS") and isinstance(value, ast.Constant) and value.value is True:
            self.report("CG-S010", node, "CORS allows every origin", fp=f"cfg:{name}", severity="low")
        # S007 TLS settings on contexts
        if name == "check_hostname" and isinstance(value, ast.Constant) and value.value is False:
            self.report("CG-S007", node, "`check_hostname = False` disables TLS hostname verification", fp="check_hostname")
        if name == "verify_mode" and (dotted_name(value) or "").endswith("CERT_NONE"):
            self.report("CG-S007", node, "`verify_mode = CERT_NONE` disables certificate verification", fp="verify_mode")

    def _maybe_secret(self, name: str, value: str, node: ast.AST) -> None:
        if self.is_test:
            return
        if len(value) >= 16:
            for label, pat in _TOKEN_PATTERNS:
                if pat.search(value):
                    sev = "high" if label == "JSON Web Token" else "critical"
                    self.report("CG-S004", node, f"A {label} is embedded in the source (`{name}`)", severity=sev, fp=f"token:{label}", data={"kind": label, "name": name})
                    return
        if not _SECRET_NAME.search(name) or _SECRET_EXCLUDE.search(name):
            return
        v = value.strip()
        if len(v) < 6 or _PLACEHOLDER.match(v) or v.lower() == name.lower() or (" " in v and len(v.split()) > 4):
            return
        self.report("CG-S004", node, f"`{name}` is assigned a hard-coded secret value", fp=f"secret:{name}:{sha(v)}", data={"name": name})

    def visit_Dict(self, node: ast.Dict) -> None:
        for k, v in zip(node.keys, node.values):
            if isinstance(k, ast.Constant) and isinstance(k.value, str) and isinstance(v, ast.Constant) and isinstance(v.value, str):
                self._maybe_secret(k.value, v.value, v)
        self.generic_visit(node)

    def visit_Constant(self, node: ast.Constant) -> None:
        if isinstance(node.value, str) and len(node.value) >= 16 and not self.is_test:
            for label, pat in _TOKEN_PATTERNS:
                if pat.search(node.value):
                    sev = "high" if label == "JSON Web Token" else "critical"
                    self.report("CG-S004", node, f"A {label} is embedded in the source", severity=sev, fp=f"token:{label}", data={"kind": label})
                    break

    # -------------------------------------------------------------------- calls
    def visit_Call(self, node: ast.Call) -> None:
        name = self.qname(node.func)
        last = name.split(".")[-1] if name else (node.func.attr if isinstance(node.func, ast.Attribute) else "")
        kw = {k.arg: k.value for k in node.keywords if k.arg}
        arg0 = node.args[0] if node.args else (next(iter(kw.values()), None) if kw else None)
        has_dstar = any(k.arg is None for k in node.keywords)

        self._check_exec(node, name, last, arg0)
        self._check_command(node, name, last, kw, arg0)
        self._check_sql(node, name, last, arg0)
        self._check_deserialization(node, name, last, kw, arg0)
        self._check_crypto(node, name, last, kw)
        self._check_network(node, name, last, kw, arg0, has_dstar)
        self._check_filesystem(node, name, last, arg0)
        self._check_web(node, name, last, kw, arg0)
        self._check_config_calls(node, name, last, kw)
        self._check_debug(node, name, last)
        self._check_secret_kwargs(node, kw)
        self.generic_visit(node)

    def _check_exec(self, node: ast.Call, name: str, last: str, arg0: ast.AST | None) -> None:
        if name in ("eval", "exec") or name in ("builtins.eval", "builtins.exec"):
            if arg0 is None:
                return
            if isinstance(arg0, ast.Constant):
                self.report("CG-S001", node, f"`{last}()` on a constant string", severity="low", confidence="high", data={"evidence": "constant"})
                return
            g = self._graded("high", arg0)
            if g:
                sev, conf, ev = g
                self.report("CG-S001", node, f"`{last}()` is called with a dynamic argument", severity=sev, confidence=conf, data={"evidence": ev})
        elif name == "__import__" and arg0 is not None and not isinstance(arg0, ast.Constant):
            g = self._graded("medium", arg0)
            if g:
                sev, conf, ev = g
                self.report("CG-S001", node, "`__import__()` is called with a dynamic module name", severity=sev, confidence=conf, data={"evidence": ev})

    def _check_command(self, node: ast.Call, name: str, last: str, kw: dict[str, ast.AST], arg0: ast.AST | None) -> None:
        if name in ("os.system", "os.popen", "commands.getoutput", "commands.getstatusoutput") or name.startswith("os.popen"):
            g = self._graded("high", arg0)
            if g:
                sev, conf, ev = g
                self.report("CG-S002", node, f"`{name}()` runs a shell command built from variable data", severity=sev, confidence=conf, data={"evidence": ev})
            elif isinstance(arg0, ast.Constant):
                self.report("CG-S002", node, f"`{name}()` runs a shell command", severity="low", confidence="high", data={"evidence": "constant"}, fp=f"os-system-const:{unparse(arg0, 60)}")
            return
        if name.startswith("subprocess.") and last in ("call", "run", "Popen", "check_output", "check_call", "getoutput", "getstatusoutput"):
            shell = kw.get("shell")
            if isinstance(shell, ast.Constant) and shell.value is True:
                cmd = arg0 if node.args else kw.get("args")
                g = self._graded("high", cmd)
                if g:
                    sev, conf, ev = g
                    self.report("CG-S002", node, f"`{name}(..., shell=True)` with a dynamically built command", severity=sev, confidence=conf, data={"evidence": ev})
                else:
                    self.report("CG-S002", node, f"`{name}` uses shell=True", severity="low", confidence="high", data={"evidence": "constant"}, fp="shell-true-const")
            elif last in ("getoutput", "getstatusoutput"):
                g = self._graded("high", arg0)
                if g:
                    sev, conf, ev = g
                    self.report("CG-S002", node, f"`{name}()` runs its argument through the shell", severity=sev, confidence=conf, data={"evidence": ev})

    def _check_sql(self, node: ast.Call, name: str, last: str, arg0: ast.AST | None) -> None:
        target = None
        if isinstance(node.func, ast.Attribute) and node.func.attr in _SQL_METHODS and arg0 is not None:
            target = arg0
        elif last == "text" and (name.startswith("sqlalchemy") or name == "text") and arg0 is not None:
            target = arg0
        if target is None:
            return
        # session.execute(text(f"..."))
        if isinstance(target, ast.Call) and (self.qname(target.func).split(".")[-1] == "text") and target.args:
            target = target.args[0]
        g = self._graded("high", target, composed_required=True)
        if g:
            sev, conf, ev = g
            self.report("CG-S003", node, "SQL statement is assembled from variable data instead of bound parameters", severity=sev, confidence=conf, data={"evidence": ev})

    def _check_deserialization(self, node: ast.Call, name: str, last: str, kw: dict[str, ast.AST], arg0: ast.AST | None) -> None:
        risky = {
            "pickle.load", "pickle.loads", "cPickle.load", "cPickle.loads", "_pickle.loads", "_pickle.load",
            "marshal.load", "marshal.loads", "shelve.open", "dill.load", "dill.loads", "jsonpickle.decode",
            "yaml.unsafe_load", "yaml.unsafe_load_all", "pandas.read_pickle",
        }
        is_yaml_load = name in ("yaml.load", "yaml.load_all")
        if is_yaml_load:
            loader = kw.get("Loader") or (node.args[1] if len(node.args) > 1 else None)
            lname = (dotted_name(loader) or "") if loader is not None else ""
            if lname.endswith(("SafeLoader", "CSafeLoader", "BaseLoader")):
                return
            sev, conf = ("high", "medium") if loader is None else ("medium", "medium")
            lvl = self.taint.level(arg0)
            if lvl >= 2:
                sev, conf = "critical", "high"
            self.report("CG-S005", node, f"`{name}` without a safe loader can construct arbitrary Python objects", severity=sev, confidence=conf, data={"evidence": "untrusted_input" if lvl >= 2 else "unsafe_loader"})
        elif name in risky:
            lvl = self.taint.level(arg0)
            if lvl >= 2:
                self.report("CG-S005", node, f"`{name}` deserialises untrusted data", severity="critical", confidence="high", data={"evidence": "untrusted_input"})
            else:
                self.report("CG-S005", node, f"`{name}` can execute code while loading data", severity="high", confidence="medium" if lvl == 1 else "low", data={"evidence": "parameter" if lvl == 1 else "dynamic"})

    def _check_crypto(self, node: ast.Call, name: str, last: str, kw: dict[str, ast.AST]) -> None:
        # S006 weak hash
        weak = None
        if name in ("hashlib.md5", "hashlib.sha1", "Crypto.Hash.MD5.new", "Crypto.Hash.SHA1.new", "Cryptodome.Hash.MD5.new"):
            weak = name.split(".")[-1] if name.startswith("hashlib") else name.split(".")[-2]
        elif name == "hashlib.new" and node.args and isinstance(node.args[0], ast.Constant) and str(node.args[0].value).lower() in ("md5", "sha1"):
            weak = str(node.args[0].value).lower()
        if weak:
            usedforsec = kw.get("usedforsecurity")
            if isinstance(usedforsec, ast.Constant) and usedforsec.value is False:
                return
            ctx_names = list(self._assign_names[-1]) if self._assign_names else []
            if self.fn_stack:
                ctx_names.append(self.fn_stack[-1].name)
            pw = any(re.search(r"(?i)pass(word|wd)?|pwd|credential", n) for n in ctx_names)
            self.report("CG-S006", node, f"`{weak}` is a weak hash" + (" and is used for a password" if pw else ""), severity="high" if pw else "medium", data={"algorithm": weak, "password": pw})
        # S012 JWT
        if name.endswith("jwt.decode") or name == "jwt.decode":
            bad = None
            v = kw.get("verify")
            if isinstance(v, ast.Constant) and v.value is False:
                bad = "verify=False"
            opts = kw.get("options")
            if isinstance(opts, ast.Dict):
                for k, val in zip(opts.keys, opts.values):
                    if isinstance(k, ast.Constant) and k.value == "verify_signature" and isinstance(val, ast.Constant) and val.value is False:
                        bad = 'options={"verify_signature": False}'
            algs = kw.get("algorithms")
            if isinstance(algs, (ast.List, ast.Tuple)) and any(isinstance(e, ast.Constant) and str(e.value).lower() == "none" for e in algs.elts):
                bad = 'algorithms=["none"]'
            if bad:
                self.report("CG-S012", node, f"`jwt.decode` is called with {bad}", data={"setting": bad})
        # S008 insecure randomness
        if name.startswith("random.") and last in _RANDOM_FUNCS:
            ctx_names = list(self._assign_names[-1]) if self._assign_names else []
            if self.fn_stack:
                ctx_names.append(self.fn_stack[-1].name)
            hit = next((n for n in ctx_names if _SECURITY_VALUE_NAME.search(n)), None)
            if hit:
                self.report("CG-S008", node, f"`{name}` is used to produce `{hit}`, which must be unpredictable", data={"context": hit}, fp=f"rand:{hit}")
        # S011 tempfile
        if name == "tempfile.mktemp":
            self.report("CG-S011", node, "`tempfile.mktemp()` is vulnerable to race conditions")

    def _check_network(self, node: ast.Call, name: str, last: str, kw: dict[str, ast.AST], arg0: ast.AST | None, has_dstar: bool) -> None:
        # S007 verify=False
        v = kw.get("verify")
        if isinstance(v, ast.Constant) and v.value is False and not name.endswith("jwt.decode"):
            known = name.split(".")[0] in ("requests", "httpx", "urllib3", "aiohttp") or last in _HTTP_VERBS
            self.report("CG-S007", node, f"`{name or last}(..., verify=False)` disables certificate verification", confidence="high" if known else "medium", data={"call": name or last})
        if name in ("ssl._create_unverified_context", "ssl._create_stdlib_context"):
            self.report("CG-S007", node, "`ssl._create_unverified_context()` disables certificate verification")
        # Q016 missing timeout
        if name.startswith("requests.") and last in _HTTP_VERBS and "timeout" not in kw and not has_dstar and not self.is_test:
            self.report("CG-Q016", node, f"`{name}()` has no timeout", data={"call": name})
        # S013 SSRF
        if (name.startswith(("requests.", "httpx.", "urllib.request.", "aiohttp.")) and last in _HTTP_VERBS | {"urlopen", "urlretrieve"}) or name in ("urllib.request.urlopen", "urlopen"):
            url = kw.get("url") or (node.args[1] if last == "request" and len(node.args) > 1 else arg0)
            if url is not None and not isinstance(url, ast.Constant) and self.taint.level(url) >= 2:
                self.report("CG-S013", node, f"`{name}()` fetches a URL taken from untrusted input", severity="high", confidence="high", data={"evidence": "untrusted_input"})

    def _check_filesystem(self, node: ast.Call, name: str, last: str, arg0: ast.AST | None) -> None:
        # S009 path traversal
        sink = name in ("open", "io.open", "codecs.open", "send_file", "flask.send_file", "os.remove", "os.unlink", "shutil.rmtree", "shutil.copy", "shutil.move", "os.rename")
        if sink:
            dangerous = any(self.taint.level(a) >= 2 for a in node.args if not isinstance(a, ast.Constant))
            destructive = name in ("os.remove", "os.unlink", "shutil.rmtree", "os.rename", "shutil.move")
            weak = (not dangerous) and destructive and any(self.taint.level(a) == 1 for a in node.args if not isinstance(a, ast.Constant))
            if dangerous:
                self.report("CG-S009", node, f"`{name}()` builds a file path from untrusted input", severity="high", confidence="high", data={"evidence": "untrusted_input"})
            elif weak:
                self.report("CG-S009", node, f"`{name}()` operates on a path that comes from a parameter", severity="medium", confidence="low", data={"evidence": "parameter"})
        # S015 permissions
        if name == "os.chmod" and len(node.args) >= 2 and isinstance(node.args[1], ast.Constant) and isinstance(node.args[1].value, int):
            mode = node.args[1].value
            if mode & 0o002:
                self.report("CG-S015", node, f"`os.chmod(..., {oct(mode)})` makes the file world-writable", data={"mode": oct(mode)})
        elif name == "os.umask" and arg0 is not None and isinstance(arg0, ast.Constant) and arg0.value == 0:
            self.report("CG-S015", node, "`os.umask(0)` creates world-writable files by default")
        # Q012: open(...).read() chains are handled in visit_Attribute

    def _check_web(self, node: ast.Call, name: str, last: str, kw: dict[str, ast.AST], arg0: ast.AST | None) -> None:
        if not (last in ("Markup", "mark_safe", "render_template_string") or name.endswith(("markupsafe.Markup", "safestring.mark_safe"))):
            return
        if arg0 is None or isinstance(arg0, ast.Constant):
            return
        lvl = self.taint.level(arg0)
        comp = self.taint.is_composed(arg0)
        if lvl >= 2:
            sev, conf, ev = "high", "high", "untrusted_input"
        elif lvl == 1 and (comp or last == "render_template_string"):
            sev, conf, ev = "medium", "medium", "parameter"
        elif comp:
            sev, conf, ev = "low", "low", "dynamic"
        else:
            return
        self.report("CG-S014", node, f"`{last}()` marks dynamic content as safe HTML", severity=sev, confidence=conf, data={"evidence": ev})

    def _check_config_calls(self, node: ast.Call, name: str, last: str, kw: dict[str, ast.AST]) -> None:
        if last in ("run", "serve", "run_simple") or name.endswith(".run"):
            d = kw.get("debug")
            if isinstance(d, ast.Constant) and d.value is True:
                self.report("CG-S010", node, f"`{name or last}(debug=True)` enables the debugger / reloader", fp="run-debug")
            h = kw.get("host")
            if isinstance(h, ast.Constant) and h.value == "0.0.0.0":
                self.report("CG-S010", node, "Server binds to every network interface (0.0.0.0)", severity="low", fp="bind-all")
        origins = kw.get("allow_origins") or kw.get("origins") or kw.get("CORS_ORIGINS")
        if origins is not None:
            wild = (isinstance(origins, (ast.List, ast.Tuple)) and any(isinstance(e, ast.Constant) and e.value == "*" for e in origins.elts)) or (
                isinstance(origins, ast.Constant) and origins.value == "*"
            )
            if wild:
                cred = kw.get("allow_credentials") or kw.get("supports_credentials")
                with_cred = isinstance(cred, ast.Constant) and cred.value is True
                self.report("CG-S010", node, "CORS allows every origin" + (" together with credentials" if with_cred else ""), severity="medium" if with_cred else "low", fp="cors-wild")

    def _check_debug(self, node: ast.Call, name: str, last: str) -> None:
        if self.is_test:
            return
        if name in ("breakpoint", "pdb.set_trace", "ipdb.set_trace", "pudb.set_trace", "pdb.post_mortem", "ipdb.post_mortem") or last == "set_trace":
            self.report("CG-Q008", node, f"`{name or last}()` leaves a debugger breakpoint in the code", severity="medium", data={"kind": "breakpoint"})
        elif name == "print" and self.fn_stack and not self._main_guard and self._prints < 4:
            if self.fn_stack[-1].name not in ("main", "cli", "run", "demo", "__main__"):
                self._prints += 1
                self.report("CG-Q008", node, "`print()` call left in library code", severity="info", data={"kind": "print"})

    def _check_secret_kwargs(self, node: ast.Call, kw: dict[str, ast.AST]) -> None:
        for k, v in kw.items():
            if isinstance(v, ast.Constant) and isinstance(v.value, str):
                self._maybe_secret(k, v.value, v)

    def visit_Attribute(self, node: ast.Attribute) -> None:
        # open(...).read() — file handle never closed
        if (
            isinstance(node.value, ast.Call) and self._is_open(node.value) and id(node.value) not in self._with_calls
            and node.attr in ("read", "readlines", "readline", "write", "writelines") and not self.is_test
        ):
            self.report("CG-Q012", node.value, "`open(...)` result is used without closing the file", confidence="high", fp="open-chain")
        self.generic_visit(node)

    def visit_Import(self, node: ast.Import) -> None:
        for a in node.names:
            if a.name.split(".")[0] in ("pdb", "ipdb", "pudb") and not self.is_test:
                self.report("CG-Q008", node, f"`import {a.name}` — debugger import left in the code", severity="medium", data={"kind": "import"})

    # ----------------------------------------------------------------- comments
    def _scan_comments(self) -> None:
        try:
            for tok in tokenize.generate_tokens(io.StringIO(self.mod.source).readline):
                if tok.type == tokenize.COMMENT:
                    m = _TODO.search(tok.string)
                    if m:
                        text = tok.string.lstrip("# ").strip()
                        self.report(
                            "CG-Q009", None, f"{m.group(1).upper()} marker: {text[:100]}", line=tok.start[0], end_line=tok.start[0],
                            col=tok.start[1], fp=f"todo:{sha(text)}", data={"marker": m.group(1).upper(), "text": text[:160]},
                        )
        except (tokenize.TokenError, IndentationError, SyntaxError):
            pass

    # ----------------------------------------------------------- unused imports
    def _check_unused_imports(self) -> None:
        if self.mod.is_package_init or self.is_test or self.mod.tree is None:
            return
        imported: list[tuple[str, ast.stmt]] = []
        for st in self.mod.tree.body:
            if isinstance(st, ast.Import):
                for a in st.names:
                    imported.append(((a.asname or a.name.split(".")[0]), st))
            elif isinstance(st, ast.ImportFrom) and st.module != "__future__":
                for a in st.names:
                    if a.name != "*":
                        imported.append(((a.asname or a.name), st))
        if not imported:
            return
        used: set[str] = set()
        strings: list[str] = []
        exported: set[str] = set()
        for n in ast.walk(self.mod.tree):
            if isinstance(n, ast.Name):
                used.add(n.id)
            elif isinstance(n, ast.Constant) and isinstance(n.value, str):
                strings.append(n.value)
            elif isinstance(n, ast.Assign) and any(isinstance(t, ast.Name) and t.id == "__all__" for t in n.targets):
                if isinstance(n.value, (ast.List, ast.Tuple)):
                    exported.update(e.value for e in n.value.elts if isinstance(e, ast.Constant) and isinstance(e.value, str))
        blob = " ".join(strings)
        for nm, st in imported:
            if nm in used or nm in exported or nm == "_":
                continue
            if re.search(rf"\b{re.escape(nm)}\b", blob):  # string annotations / dynamic access
                continue
            self.report("CG-Q013", st, f"`{nm}` is imported but never used", fp=f"import:{nm}", data={"name": nm})


def scan_module(mod: ModuleInfo) -> list[RawFinding]:
    if mod.tree is None:
        return []
    return Scanner(mod).run()
