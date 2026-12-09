"""Parse Python source into a symbol table (functions, classes, methods, variables, module code)."""
from __future__ import annotations

import ast
import hashlib
import re
import sys
import warnings
from dataclasses import dataclass, field
from typing import Any, Iterator

from .types import ParamInfo

STDLIB: frozenset[str] = frozenset(getattr(sys, "stdlib_module_names", ()))

# ------------------------------------------------------------------ capabilities
# Prefix -> capability. Used to describe *what a symbol can do* so that a change that
# suddenly adds network access / process execution is surfaced to the reviewer.
_CAPABILITY_PREFIXES: list[tuple[str, str]] = [
    ("requests.", "network"), ("httpx.", "network"), ("urllib.request.", "network"),
    ("urllib3.", "network"), ("aiohttp.", "network"), ("socket.", "network"),
    ("http.client.", "network"), ("smtplib.", "network"), ("ftplib.", "network"),
    ("websockets.", "network"), ("paramiko.", "network"), ("urllib.urlopen", "network"),
    ("subprocess.", "process"), ("os.system", "process"), ("os.popen", "process"),
    ("os.exec*", "process"), ("os.spawn*", "process"), ("pty.", "process"),
    ("open", "filesystem"), ("os.remove", "filesystem"), ("os.unlink", "filesystem"),
    ("os.rmdir", "filesystem"), ("os.rename", "filesystem"), ("os.makedirs", "filesystem"),
    ("os.mkdir", "filesystem"), ("os.chmod", "filesystem"), ("os.chown", "filesystem"),
    ("os.listdir", "filesystem"), ("os.walk", "filesystem"), ("shutil.", "filesystem"),
    ("tempfile.", "filesystem"), ("glob.", "filesystem"), ("pathlib.", "filesystem"),
    ("sqlite3.", "database"), ("psycopg*", "database"), ("pymysql.", "database"),
    ("mysql.", "database"), ("sqlalchemy.", "database"), ("pymongo.", "database"),
    ("redis.", "database"), ("asyncpg.", "database"),
    ("pickle.", "deserialization"), ("marshal.", "deserialization"), ("yaml.load", "deserialization"),
    ("yaml.unsafe_load", "deserialization"), ("shelve.", "deserialization"),
    ("jsonpickle.", "deserialization"), ("dill.", "deserialization"),
    ("eval", "dynamic_code"), ("exec", "dynamic_code"), ("compile", "dynamic_code"),
    ("__import__", "dynamic_code"), ("importlib.", "dynamic_code"),
    ("hashlib.", "crypto"), ("hmac.", "crypto"), ("secrets.", "crypto"), ("cryptography.", "crypto"),
    ("Crypto.", "crypto"), ("jwt.", "crypto"), ("ssl.", "crypto"), ("bcrypt.", "crypto"),
    ("os.environ", "environment"), ("os.getenv", "environment"), ("dotenv.", "environment"),
    ("getpass.", "environment"),
]
_BARE_CAPS = {"open", "eval", "exec", "compile", "__import__"}


def capability_of(name: str) -> str | None:
    """Map a fully-qualified dotted name to a behavioural capability.

    ``prefix.`` matches anything below a package, ``prefix*`` is a plain startswith,
    anything else matches the exact name or an attribute of it.
    """
    for prefix, cap in _CAPABILITY_PREFIXES:
        if prefix.endswith("*"):
            if name.startswith(prefix[:-1]):
                return cap
        elif prefix.endswith("."):
            if name.startswith(prefix):
                return cap
        elif name == prefix or name.startswith(prefix + "."):
            return cap
    return None


# --------------------------------------------------------------------- dataclasses


@dataclass
class ImportInfo:
    kind: str  # "import" | "from"
    module: str  # for "from": the module being imported from ("" for `from . import x`)
    name: str | None  # for "from": imported name; for "import": None
    asname: str | None
    level: int
    line: int

    @property
    def bound_name(self) -> str:
        if self.asname:
            return self.asname
        if self.kind == "from":
            return self.name or ""
        return self.module.split(".")[0]


@dataclass
class Symbol:
    id: str
    kind: str  # function | method | class | variable | module
    name: str
    module: str
    file: str
    parent: str | None
    line: int
    end_line: int
    params: list[ParamInfo] = field(default_factory=list)
    returns: str | None = None
    decorators: list[str] = field(default_factory=list)
    is_async: bool = False
    is_static: bool = False
    is_classmethod: bool = False
    is_property: bool = False
    bases: list[str] = field(default_factory=list)
    has_docstring: bool = False
    doc_hash: str = ""
    complexity: int = 1
    loc: int = 1
    body_hash: str = ""
    sig_hash: str = ""
    deco_hash: str = ""
    bases_hash: str = ""
    src_hash: str = ""
    value_repr: str | None = None
    is_public: bool = True
    ext_names: set[str] = field(default_factory=set)
    node: ast.AST | None = field(default=None, repr=False)

    @property
    def qual(self) -> str:
        return self.id[len(self.module) + 1 :] if self.module else self.id

    @property
    def signature(self) -> str:
        return format_signature(self.params, self.returns)

    @property
    def capabilities(self) -> set[str]:
        caps = set()
        for n in self.ext_names:
            c = capability_of(n)
            if c:
                caps.add(c)
        return caps


@dataclass
class ModuleInfo:
    path: str
    module: str
    is_package_init: bool
    source: str
    lines: list[str]
    tree: ast.Module | None
    imports: list[ImportInfo] = field(default_factory=list)
    symbols: dict[str, Symbol] = field(default_factory=dict)
    alias_map: dict[str, str] = field(default_factory=dict)
    error: dict[str, Any] | None = None

    @property
    def package(self) -> str:
        if self.is_package_init:
            return self.module
        return self.module.rpartition(".")[0]


# ------------------------------------------------------------------------ helpers


def module_name_for(path: str) -> tuple[str, bool]:
    p = path.replace("\\", "/")
    p = re.sub(r"^(\./)+", "", p).lstrip("/")
    for ext in (".pyi", ".py"):
        if p.endswith(ext):
            p = p[: -len(ext)]
            break
    parts = [s for s in p.split("/") if s and s != "."]
    is_init = bool(parts) and parts[-1] == "__init__"
    if is_init:
        parts = parts[:-1]
    return (".".join(parts) if parts else "__init__"), is_init


def sha(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8", "replace")).hexdigest()[:16]


def dump(node: ast.AST | list[ast.AST] | None) -> str:
    if node is None:
        return ""
    if isinstance(node, list):
        return "|".join(ast.dump(n, include_attributes=False) for n in node)
    return ast.dump(node, include_attributes=False)


def unparse(node: ast.AST | None, limit: int = 120) -> str | None:
    if node is None:
        return None
    try:
        s = ast.unparse(node)
    except Exception:  # pragma: no cover - defensive
        return None
    s = " ".join(s.split())
    return s if len(s) <= limit else s[: limit - 1] + "…"


def dotted_name(node: ast.AST) -> str | None:
    """``a.b.c`` for Name / Attribute chains; ``None`` for anything else."""
    parts: list[str] = []
    while isinstance(node, ast.Attribute):
        parts.append(node.attr)
        node = node.value
    if isinstance(node, ast.Name):
        parts.append(node.id)
        return ".".join(reversed(parts))
    return None


def is_docstring_stmt(stmt: ast.stmt) -> bool:
    return (
        isinstance(stmt, ast.Expr)
        and isinstance(stmt.value, ast.Constant)
        and isinstance(stmt.value.value, str)
    )


def body_without_docstring(body: list[ast.stmt]) -> list[ast.stmt]:
    if body and is_docstring_stmt(body[0]):
        return body[1:]
    return body


def cyclomatic(node: ast.AST) -> int:
    c = 1
    match_case = getattr(ast, "match_case", None)
    for n in ast.walk(node):
        if isinstance(n, (ast.If, ast.For, ast.AsyncFor, ast.While, ast.IfExp, ast.ExceptHandler)):
            c += 1
        elif isinstance(n, ast.BoolOp):
            c += len(n.values) - 1
        elif isinstance(n, ast.comprehension):
            c += 1 + len(n.ifs)
        elif match_case is not None and isinstance(n, match_case):
            c += 1
    return c


def build_params(args: ast.arguments) -> list[ParamInfo]:
    out: list[ParamInfo] = []
    pos = list(args.posonlyargs) + list(args.args)
    defaults: list[ast.expr | None] = [None] * (len(pos) - len(args.defaults)) + list(args.defaults)
    n_posonly = len(args.posonlyargs)
    for i, (a, d) in enumerate(zip(pos, defaults)):
        out.append(
            ParamInfo(
                name=a.arg,
                kind="posonly" if i < n_posonly else "normal",
                required=d is None,
                annotation=unparse(a.annotation, 60),
                default=unparse(d, 40),
            )
        )
    if args.vararg:
        out.append(ParamInfo(name=args.vararg.arg, kind="vararg", annotation=unparse(args.vararg.annotation, 60)))
    for a, d in zip(args.kwonlyargs, args.kw_defaults):
        out.append(
            ParamInfo(
                name=a.arg,
                kind="kwonly",
                required=d is None,
                annotation=unparse(a.annotation, 60),
                default=unparse(d, 40),
            )
        )
    if args.kwarg:
        out.append(ParamInfo(name=args.kwarg.arg, kind="kwarg", annotation=unparse(args.kwarg.annotation, 60)))
    return out


def format_signature(params: list[ParamInfo], returns: str | None) -> str:
    parts: list[str] = []
    seen_kwonly = False
    last_posonly = max((i for i, p in enumerate(params) if p.kind == "posonly"), default=-1)
    for i, p in enumerate(params):
        if p.kind == "kwonly" and not seen_kwonly:
            seen_kwonly = True
            if not any(q.kind == "vararg" for q in params):
                parts.append("*")
        text = p.name
        if p.kind == "vararg":
            text = "*" + p.name
            seen_kwonly = True
        elif p.kind == "kwarg":
            text = "**" + p.name
        if p.annotation:
            text += f": {p.annotation}"
        if p.default is not None:
            text += f" = {p.default}" if p.annotation else f"={p.default}"
        parts.append(text)
        if i == last_posonly:
            parts.append("/")
    sig = "(" + ", ".join(parts) + ")"
    if returns:
        sig += f" -> {returns}"
    return sig


def _decorator_names(node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef) -> list[str]:
    out = []
    for d in node.decorator_list:
        target = d.func if isinstance(d, ast.Call) else d
        out.append(dotted_name(target) or unparse(target, 40) or "?")
    return out


def _first_line(node: ast.AST) -> int:
    decos = getattr(node, "decorator_list", None) or []
    return min([node.lineno] + [d.lineno for d in decos])  # type: ignore[attr-defined]


def _iter_stmts(body: list[ast.stmt]) -> Iterator[ast.stmt]:
    """Statements at module level, descending into conditional blocks (``if TYPE_CHECKING``, ``try: import``)."""
    try_star = getattr(ast, "TryStar", ast.Try)
    for stmt in body:
        if isinstance(stmt, ast.If):
            yield from _iter_stmts(stmt.body)
            yield from _iter_stmts(stmt.orelse)
        elif isinstance(stmt, (ast.Try, try_star)):
            yield from _iter_stmts(stmt.body)
            for h in stmt.handlers:
                yield from _iter_stmts(h.body)
            yield from _iter_stmts(stmt.orelse)
            yield from _iter_stmts(stmt.finalbody)
        elif isinstance(stmt, (ast.With, ast.AsyncWith)):
            yield from _iter_stmts(stmt.body)
        else:
            yield stmt


def _collect_ext_names(node: ast.AST, alias_map: dict[str, str]) -> set[str]:
    """Fully-qualified dotted names of external things a body *calls* (``requests.post``, ``open``...).

    Only call targets (plus ``os.environ`` reads) count, so type annotations and ``except sqlite3.Error``
    do not look like new capabilities.
    """
    names: set[str] = set()

    def expand(d: str | None) -> str | None:
        if not d:
            return None
        root, _, rest = d.partition(".")
        if root in alias_map:
            return alias_map[root] + ("." + rest if rest else "")
        if root in _BARE_CAPS and not rest:
            return root
        return None

    for n in ast.walk(node):
        if isinstance(n, ast.Call):
            full = expand(dotted_name(n.func))
            if full:
                names.add(full)
        elif isinstance(n, ast.Attribute):
            full = expand(dotted_name(n))
            if full and full.startswith("os.environ"):
                names.add("os.environ")
    return names


def _norm_segment(lines: list[str], start: int, end: int) -> str:
    seg = lines[start - 1 : end]
    return "\n".join(l.strip() for l in seg if l.strip())


# ----------------------------------------------------------------------- the parser


def parse_module(path: str, source: str) -> ModuleInfo:
    module, is_init = module_name_for(path)
    lines = source.split("\n")
    info = ModuleInfo(path=path, module=module, is_package_init=is_init, source=source, lines=lines, tree=None)
    try:
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            tree = ast.parse(source, filename=path)
    except SyntaxError as e:
        info.error = {"message": e.msg or "invalid syntax", "line": e.lineno or 1, "column": e.offset or 0}
        return info
    except (ValueError, RecursionError, MemoryError) as e:
        info.error = {"message": str(e) or e.__class__.__name__, "line": 1, "column": 0}
        return info
    info.tree = tree

    # ---- imports (anywhere at module level, incl. try/except ImportError + TYPE_CHECKING blocks)
    for stmt in _iter_stmts(tree.body):
        if isinstance(stmt, ast.Import):
            for a in stmt.names:
                info.imports.append(ImportInfo("import", a.name, None, a.asname, 0, stmt.lineno))
                if a.asname:
                    info.alias_map[a.asname] = a.name
                else:
                    root = a.name.split(".")[0]
                    info.alias_map[root] = root
        elif isinstance(stmt, ast.ImportFrom):
            mod = stmt.module or ""
            for a in stmt.names:
                info.imports.append(ImportInfo("from", mod, a.name, a.asname, stmt.level or 0, stmt.lineno))
                if not stmt.level and a.name != "*":
                    info.alias_map[a.asname or a.name] = f"{mod}.{a.name}" if mod else a.name

    # ---- symbols
    module_code_nodes: list[ast.stmt] = []
    variables: dict[str, Symbol] = {}

    def add(sym: Symbol) -> None:
        info.symbols[sym.id] = sym

    def mk_function(node: ast.FunctionDef | ast.AsyncFunctionDef, parent_cls: Symbol | None) -> None:
        qual = f"{parent_cls.qual}.{node.name}" if parent_cls else node.name
        decos = _decorator_names(node)
        first = _first_line(node)
        end = node.end_lineno or node.lineno
        params = build_params(node.args)
        returns = unparse(node.returns, 60)
        deco_set = {d.split(".")[-1] for d in decos}
        sym = Symbol(
            id=f"{module}.{qual}",
            kind="method" if parent_cls else "function",
            name=node.name,
            module=module,
            file=path,
            parent=parent_cls.id if parent_cls else None,
            line=first,
            end_line=end,
            params=params,
            returns=returns,
            decorators=decos,
            is_async=isinstance(node, ast.AsyncFunctionDef),
            is_static="staticmethod" in deco_set,
            is_classmethod="classmethod" in deco_set or node.name in ("__new__", "__init_subclass__", "__class_getitem__"),
            is_property=bool(deco_set & {"property", "cached_property", "setter", "getter", "deleter"}),
            has_docstring=bool(body_without_docstring(node.body) != node.body),
            doc_hash=sha(ast.get_docstring(node, clean=True) or ""),
            complexity=cyclomatic(node),
            loc=end - first + 1,
            body_hash=sha(dump(body_without_docstring(node.body))),
            sig_hash=sha(dump(node.args) + "->" + dump(node.returns)),
            deco_hash=sha(dump(node.decorator_list)),
            src_hash=sha(_norm_segment(lines, first, end)),
            is_public=not node.name.startswith("_") or (node.name.startswith("__") and node.name.endswith("__")),
            ext_names=_collect_ext_names(node, info.alias_map),
            node=node,
        )
        if parent_cls and not parent_cls.is_public:
            sym.is_public = False
        add(sym)

    def mk_class(node: ast.ClassDef, parent_cls: Symbol | None) -> None:
        qual = f"{parent_cls.qual}.{node.name}" if parent_cls else node.name
        first = _first_line(node)
        end = node.end_lineno or node.lineno
        own_stmts = [
            s for s in body_without_docstring(node.body)
            if not isinstance(s, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef))
        ]
        bases = [dotted_name(b) or unparse(b, 40) or "?" for b in node.bases]
        sym = Symbol(
            id=f"{module}.{qual}",
            kind="class",
            name=node.name,
            module=module,
            file=path,
            parent=parent_cls.id if parent_cls else None,
            line=first,
            end_line=end,
            decorators=_decorator_names(node),
            bases=bases,
            has_docstring=bool(body_without_docstring(node.body) != node.body),
            doc_hash=sha(ast.get_docstring(node, clean=True) or ""),
            complexity=1,
            loc=end - first + 1,
            body_hash=sha(dump(own_stmts)),
            sig_hash="",
            deco_hash=sha(dump(node.decorator_list)),
            bases_hash=sha(dump(node.bases) + dump([k for k in node.keywords])),
            # Cosmetic detection must ignore the methods (they are separate symbols).
            src_hash=sha(
                _norm_segment(lines, first, node.lineno)
                + "\n".join(_norm_segment(lines, st.lineno, st.end_lineno or st.lineno) for st in own_stmts)
            ),
            is_public=not node.name.startswith("_") and not (parent_cls is not None and not parent_cls.is_public),
            ext_names=_collect_ext_names(ast.Module(body=own_stmts, type_ignores=[]), info.alias_map),
            node=node,
        )
        add(sym)
        for child in node.body:
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef)):
                mk_function(child, sym)
            elif isinstance(child, ast.ClassDef):
                mk_class(child, sym)
            elif isinstance(child, (ast.If, ast.Try)):
                # Methods defined under `if` blocks inside a class body.
                for sub in _iter_stmts([child]):
                    if isinstance(sub, (ast.FunctionDef, ast.AsyncFunctionDef)):
                        mk_function(sub, sym)

    for stmt in _iter_stmts(tree.body):
        if isinstance(stmt, (ast.FunctionDef, ast.AsyncFunctionDef)):
            mk_function(stmt, None)
        elif isinstance(stmt, ast.ClassDef):
            mk_class(stmt, None)
        elif isinstance(stmt, (ast.Import, ast.ImportFrom)):
            continue
        elif is_docstring_stmt(stmt):
            continue
        elif isinstance(stmt, (ast.Assign, ast.AnnAssign)) and _simple_targets(stmt):
            value = stmt.value
            if value is None:
                continue
            for name in _simple_targets(stmt):
                end = stmt.end_lineno or stmt.lineno
                variables[name] = Symbol(
                    id=f"{module}.{name}",
                    kind="variable",
                    name=name,
                    module=module,
                    file=path,
                    parent=None,
                    line=stmt.lineno,
                    end_line=end,
                    body_hash=sha(dump(value)),
                    src_hash=sha(_norm_segment(lines, stmt.lineno, end)),
                    value_repr=unparse(value, 80),
                    is_public=not name.startswith("_"),
                    ext_names=_collect_ext_names(value, info.alias_map),
                    node=stmt,
                    loc=end - stmt.lineno + 1,
                )
        else:
            module_code_nodes.append(stmt)

    for sym in variables.values():
        if sym.id not in info.symbols:
            add(sym)

    if module_code_nodes:
        first = min(s.lineno for s in module_code_nodes)
        end = max((s.end_lineno or s.lineno) for s in module_code_nodes)
        wrapper = ast.Module(body=module_code_nodes, type_ignores=[])
        add(
            Symbol(
                id=f"{module}.<module>",
                kind="module",
                name="<module>",
                module=module,
                file=path,
                parent=None,
                line=first,
                end_line=end,
                body_hash=sha(dump(module_code_nodes)),
                src_hash=sha("\n".join(_norm_segment(lines, s.lineno, s.end_lineno or s.lineno) for s in module_code_nodes)),
                complexity=cyclomatic(wrapper),
                loc=end - first + 1,
                is_public=False,
                ext_names=_collect_ext_names(wrapper, info.alias_map),
                node=wrapper,
            )
        )
    return info


def _simple_targets(stmt: ast.stmt) -> list[str]:
    if isinstance(stmt, ast.Assign):
        if all(isinstance(t, ast.Name) for t in stmt.targets):
            return [t.id for t in stmt.targets]  # type: ignore[union-attr]
        return []
    if isinstance(stmt, ast.AnnAssign) and isinstance(stmt.target, ast.Name):
        return [stmt.target.id]
    return []


def external_top_level(imp: ImportInfo) -> str | None:
    """Top-level distribution name for an absolute import that is neither stdlib nor relative."""
    if imp.level:
        return None
    top = (imp.module or "").split(".")[0]
    if not top or top in STDLIB or top == "__future__":
        return None
    return top
