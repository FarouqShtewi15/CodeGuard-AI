"""Diff-aware rules: findings that only make sense when two versions are compared (CG-C*)."""
from __future__ import annotations

import ast
import re

from ..pyparse import ModuleInfo, Symbol, dotted_name
from ..types import SymbolChange
from .scanner import RawFinding, is_test_path

_SECURITY_IDENT = re.compile(
    r"(?i)(login_required|permission|authenticat|authoriz|is_admin|is_staff|is_superuser|admin_required|csrf|"
    r"check_password|has_perm|require[ds]?_|_required|jwt_required|token_required|roles?_required|protected|"
    r"verify_|validate_|sanitiz|escape|owner|ensure_|can_access|is_allowed|acl)"
)
_SECURE_PARAM = re.compile(
    r"(?i)(verify|ssl|tls|secure|check|validate|strict|auth|csrf|sanitize|escape|encrypt|safe|require|enforce)"
)
_FALSY = {"False", "None", "0", "''", '""'}


def _idents(fn: ast.AST) -> tuple[set[str], set[str]]:
    """(decorator identifiers, body identifiers) that look security related."""
    decos: set[str] = set()
    body: set[str] = set()
    if isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)):
        for d in fn.decorator_list:
            n = dotted_name(d.func if isinstance(d, ast.Call) else d) or ""
            if n and _SECURITY_IDENT.search(n.split(".")[-1]):
                decos.add(n.split(".")[-1])
    for n in ast.walk(fn):
        name = None
        if isinstance(n, ast.Call):
            name = dotted_name(n.func)
        elif isinstance(n, ast.Attribute):
            name = n.attr
        if name:
            last = name.split(".")[-1]
            if _SECURITY_IDENT.search(last):
                body.add(last)
    return decos, body


def _guard_count(fn: ast.AST) -> int:
    """Count validation guards once each: guard-ifs, asserts, and raises outside handlers / guard-ifs."""
    count = 0

    def is_guard_if(n: ast.AST) -> bool:
        return (
            isinstance(n, ast.If) and not n.orelse and bool(n.body)
            and all(isinstance(x, (ast.Return, ast.Raise, ast.Continue, ast.Break)) for x in n.body)
        )

    def walk(node: ast.AST, in_guard: bool, in_handler: bool) -> None:
        nonlocal count
        for child in ast.iter_child_nodes(node):
            if isinstance(child, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)):
                continue
            if is_guard_if(child):
                count += 1
                walk(child, True, in_handler)
            elif isinstance(child, ast.Assert):
                count += 1
            elif isinstance(child, ast.Raise):
                if not in_guard and not in_handler:
                    count += 1
            elif isinstance(child, ast.ExceptHandler):
                walk(child, in_guard, True)
            else:
                walk(child, in_guard, in_handler)

    walk(fn, False, False)
    return count


def _try_count(fn: ast.AST) -> int:
    return sum(1 for n in ast.walk(fn) if isinstance(n, ast.Try))


def _assert_count(fn: ast.AST) -> int:
    return sum(1 for n in ast.walk(fn) if isinstance(n, ast.Assert)) + sum(
        1 for n in ast.walk(fn)
        if isinstance(n, ast.Call) and (dotted_name(n.func) or "").split(".")[-1].startswith(("assert", "assertEqual", "assertTrue", "assertRaises"))
    )


def _mk(rule_id: str, sym: Symbol, mod: ModuleInfo, message: str, *, severity: str | None = None,
        confidence: str = "high", data: dict | None = None, fp: str = "", line: int | None = None) -> RawFinding:
    from .catalog import RULES_BY_ID

    meta = RULES_BY_ID[rule_id]
    ln = line or sym.line
    lines = mod.lines[ln - 1 : min(sym.end_line, ln + 2)]
    indent = min((len(l) - len(l.lstrip()) for l in lines if l.strip()), default=0)
    return RawFinding(
        rule_id=rule_id, severity=severity or meta.severity, confidence=confidence, message=message, line=ln,
        end_line=min(sym.end_line, ln + 2), column=0, snippet="\n".join(l[indent:].rstrip() for l in lines)[:300],
        symbol=sym.id, fp_key=f"{rule_id}:{sym.id}:{fp}", data=data or {},
    )


def change_findings(
    changes: list[SymbolChange],
    before_syms: dict[str, Symbol],
    after_syms: dict[str, Symbol],
    before_mods: dict[str, ModuleInfo],
    after_mods: dict[str, ModuleInfo],
    deleted_files: list[str],
) -> list[RawFinding]:
    out: list[RawFinding] = []
    mod_by_name_after = {m.module: m for m in after_mods.values()}
    mod_by_name_before = {m.module: m for m in before_mods.values()}

    for ch in changes:
        # ------------------------------------------------------------ modified code
        if ch.status in ("modified", "renamed") and ch.kind in ("function", "method", "class", "variable"):
            old_id = ch.renamed_from or ch.id
            old, new = before_syms.get(old_id), after_syms.get(ch.id)
            if old is None or new is None:
                continue
            mod_after = mod_by_name_after.get(new.module)
            if mod_after is None:
                continue
            is_test = is_test_path(new.file)

            if ch.kind in ("function", "method", "class") and old.node is not None and new.node is not None:
                semantic = ch.semantic or "body" in ch.changes
                if semantic and not is_test:
                    d_old, b_old = _idents(old.node)
                    d_new, b_new = _idents(new.node)
                    lost_d = sorted(d_old - d_new)
                    lost_b = sorted(b_old - b_new - d_new)
                    if lost_d:
                        out.append(_mk(
                            "CG-C001", new, mod_after,
                            f"`{new.name}` lost protection decorator(s): " + ", ".join(f"@{d}" for d in lost_d),
                            data={"removed": lost_d, "via": "decorator"}, fp="deco:" + ",".join(lost_d),
                        ))
                    elif lost_b:
                        out.append(_mk(
                            "CG-C001", new, mod_after,
                            f"`{new.name}` no longer uses: " + ", ".join(f"`{b}`" for b in lost_b[:5]),
                            severity="medium", confidence="medium", data={"removed": lost_b, "via": "call"},
                            fp="call:" + ",".join(lost_b[:5]),
                        ))
                    g_old, g_new = _guard_count(old.node), _guard_count(new.node)
                    if g_new < g_old and ch.kind != "class":
                        out.append(_mk(
                            "CG-C002", new, mod_after,
                            f"`{new.name}` has {g_old - g_new} fewer guard clause(s) than before ({g_old} → {g_new})",
                            confidence="medium", data={"before": g_old, "after": g_new}, fp=f"guards:{g_old}->{g_new}",
                        ))
                    t_old, t_new = _try_count(old.node), _try_count(new.node)
                    if t_new < t_old and ch.kind != "class":
                        out.append(_mk(
                            "CG-C003", new, mod_after,
                            f"`{new.name}` has {t_old - t_new} fewer try/except block(s) than before ({t_old} → {t_new})",
                            confidence="medium", data={"before": t_old, "after": t_new}, fp=f"try:{t_old}->{t_new}",
                        ))
                if is_test and ch.kind in ("function", "method"):
                    a_old, a_new = _assert_count(old.node), _assert_count(new.node)
                    if a_new < a_old:
                        out.append(_mk(
                            "CG-C007", new, mod_after,
                            f"Test `{new.name}` has fewer assertions than before ({a_old} → {a_new})",
                            severity="low", confidence="medium", data={"before": a_old, "after": a_new},
                            fp=f"asserts:{a_old}->{a_new}",
                        ))
                # weakened security default (parameter defaults)
                if ch.kind in ("function", "method"):
                    old_defaults = {p.name: p.default for p in old.params if p.default is not None}
                    for p in new.params:
                        if p.default is None or not _SECURE_PARAM.search(p.name):
                            continue
                        before_default = old_defaults.get(p.name)
                        if before_default is not None and before_default not in _FALSY and p.default in _FALSY:
                            out.append(_mk(
                                "CG-C006", new, mod_after,
                                f"Default of `{p.name}` in `{new.name}` changed from `{before_default}` to `{p.default}`",
                                data={"param": p.name, "before": before_default, "after": p.default},
                                fp=f"default:{p.name}",
                            ))
            elif ch.kind == "variable" and "value" in ch.changes:
                if _SECURE_PARAM.search(new.name) and (old.value_repr or "") not in _FALSY and (new.value_repr or "") in _FALSY:
                    out.append(_mk(
                        "CG-C006", new, mod_after,
                        f"`{new.name}` changed from `{old.value_repr}` to `{new.value_repr}`",
                        data={"param": new.name, "before": old.value_repr, "after": new.value_repr}, fp=f"var:{new.name}",
                    ))

        # ------------------------------------------------------------- removed tests
        if ch.status == "removed" and ch.kind in ("function", "method") and is_test_path(ch.file) and ch.name.startswith("test"):
            old = before_syms.get(ch.id)
            mod_before = mod_by_name_before.get(old.module) if old else None
            if old and mod_before:
                out.append(_mk(
                    "CG-C007", old, mod_before, f"Test `{ch.name}` was removed", confidence="high",
                    data={"test": ch.name}, fp=f"removed:{ch.name}",
                ))

    # deleted whole test files
    for path in deleted_files:
        if is_test_path(path):
            mod = before_mods.get(path)
            n_tests = sum(1 for s in (mod.symbols.values() if mod else []) if s.kind in ("function", "method") and s.name.startswith("test"))
            if n_tests:
                out.append(RawFinding(
                    rule_id="CG-C007", severity="medium", confidence="high",
                    message=f"Test file deleted ({n_tests} test function(s) gone)", line=1, end_line=1, column=0,
                    snippet="", symbol=None, fp_key=f"deleted-test-file:{path}", data={"tests": n_tests}, file=path,
                ))
    return out
