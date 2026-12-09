"""Semantic (AST-level) diff between two parsed versions of a project."""
from __future__ import annotations

from difflib import SequenceMatcher

from .pyparse import ModuleInfo, Symbol
from .types import FileSymbols, ParamInfo, SymbolChange

SEMANTIC_KINDS = {"signature", "body", "decorators", "bases", "value"}
_RENAMEABLE = {"function", "method", "class"}


def _seg_lines(mod: ModuleInfo, sym: Symbol, skip_first: bool = False) -> list[str]:
    lines = [l.strip() for l in mod.lines[sym.line - 1 : sym.end_line] if l.strip()]
    # Drop comment-only lines so that adding a comment doesn't look like churn.
    lines = [l for l in lines if not l.startswith("#")]
    return lines[1:] if skip_first and lines else lines


def _churn(a: list[str], b: list[str]) -> float:
    if not a and not b:
        return 0.0
    return round(1.0 - SequenceMatcher(None, a, b, autojunk=False).ratio(), 3)


def _import_keys(mod: ModuleInfo | None) -> set[str]:
    if mod is None:
        return set()
    keys = set()
    for imp in mod.imports:
        base = "." * imp.level + (imp.module or "")
        keys.add(f"{base}.{imp.name}" if imp.kind == "from" and imp.name else base)
    return keys


def _sig_key(params: list[ParamInfo]) -> list[tuple]:
    return [(p.name, p.kind, p.required, p.default) for p in params]


def breaking_signature(old: list[ParamInfo], new: list[ParamInfo]) -> bool:
    """Could a call that was valid against ``old`` be rejected by ``new``?"""
    new_by_name = {p.name: p for p in new}
    for p in old:
        if p.kind in ("vararg", "kwarg"):
            if not any(q.kind == p.kind for q in new):
                return True
            continue
        q = new_by_name.get(p.name)
        if q is None:
            return True
        if p.kind in ("posonly", "normal") and q.kind == "kwonly":
            return True
        if p.kind == "normal" and q.kind == "posonly":
            return True
        if q.required and not p.required:
            return True
    old_pos = [p.name for p in old if p.kind in ("posonly", "normal")]
    new_pos = [p.name for p in new if p.kind in ("posonly", "normal")]
    if new_pos[: len(old_pos)] != old_pos:
        return True
    old_names = {p.name for p in old}
    return any(q.name not in old_names and q.required and q.kind in ("posonly", "normal", "kwonly") for q in new)


def _compare(old: Symbol, new: Symbol, old_mod: ModuleInfo, new_mod: ModuleInfo) -> SymbolChange:
    changes: list[str] = []
    breaking = False
    if old.kind in ("function", "method"):
        if old.sig_hash != new.sig_hash:
            if _sig_key(old.params) == _sig_key(new.params):
                changes.append("annotations")  # type hints only: no runtime effect
            else:
                changes.append("signature")
                breaking = breaking_signature(old.params, new.params)
    if old.deco_hash != new.deco_hash:
        changes.append("decorators")
    if old.kind == "class" and old.bases_hash != new.bases_hash:
        changes.append("bases")
    if old.body_hash != new.body_hash:
        changes.append("value" if old.kind == "variable" else "body")
    if old.doc_hash != new.doc_hash:
        changes.append("docstring")
    semantic = any(c in SEMANTIC_KINDS for c in changes)
    if not (set(changes) - {"annotations", "docstring"}) and old.src_hash != new.src_hash and not changes:
        changes.append("cosmetic")
    status = "modified" if changes else "unchanged"

    churn = None
    if "body" in changes or "value" in changes:
        churn = _churn(_seg_lines(old_mod, old), _seg_lines(new_mod, new))

    caps_before, caps_after = old.capabilities, new.capabilities
    return SymbolChange(
        id=new.id,
        name=new.name,
        kind=new.kind,  # type: ignore[arg-type]
        file=new.file,
        status=status,  # type: ignore[arg-type]
        changes=changes,  # type: ignore[arg-type]
        line_before=old.line,
        end_line_before=old.end_line,
        line_after=new.line,
        end_line_after=new.end_line,
        signature_before=old.signature if old.kind in ("function", "method") else old.value_repr,
        signature_after=new.signature if new.kind in ("function", "method") else new.value_repr,
        complexity_before=old.complexity,
        complexity_after=new.complexity,
        loc_before=old.loc,
        loc_after=new.loc,
        churn=churn,
        is_public=new.is_public,
        breaking_signature=breaking,
        capabilities_added=sorted(caps_after - caps_before),
        capabilities_removed=sorted(caps_before - caps_after),
        semantic=semantic,
    )


def _added(sym: Symbol, mod: ModuleInfo) -> SymbolChange:
    return SymbolChange(
        id=sym.id, name=sym.name, kind=sym.kind,  # type: ignore[arg-type]
        file=sym.file, status="added", changes=[],
        line_after=sym.line, end_line_after=sym.end_line,
        signature_after=sym.signature if sym.kind in ("function", "method") else sym.value_repr,
        complexity_after=sym.complexity, loc_after=sym.loc, is_public=sym.is_public,
        capabilities_added=sorted(sym.capabilities),
    )


def _removed(sym: Symbol) -> SymbolChange:
    return SymbolChange(
        id=sym.id, name=sym.name, kind=sym.kind,  # type: ignore[arg-type]
        file=sym.file, status="removed", changes=[],
        line_before=sym.line, end_line_before=sym.end_line,
        signature_before=sym.signature if sym.kind in ("function", "method") else sym.value_repr,
        complexity_before=sym.complexity, loc_before=sym.loc, is_public=sym.is_public,
        capabilities_removed=sorted(sym.capabilities),
    )


def diff_symbols(
    before: dict[str, ModuleInfo], after: dict[str, ModuleInfo]
) -> tuple[dict[str, FileSymbols], list[SymbolChange], dict[str, str]]:
    """Return per-file symbol diffs, the flat change list, and a ``{old_id: new_id}`` rename map."""
    per_file: dict[str, FileSymbols] = {}
    flat: list[SymbolChange] = []
    removed_pool: list[tuple[Symbol, ModuleInfo]] = []
    added_pool: list[tuple[Symbol, ModuleInfo]] = []
    pending_files: dict[str, list[SymbolChange]] = {}

    for path in sorted(set(before) | set(after)):
        b, a = before.get(path), after.get(path)
        fs = FileSymbols(
            path=path,
            module=(a or b).module,  # type: ignore[union-attr]
            syntax_error_before=b.error if b else None,
            syntax_error_after=a.error if a else None,
        )
        ib, ia = _import_keys(b), _import_keys(a)
        fs.imports_added = sorted(ia - ib)
        fs.imports_removed = sorted(ib - ia)
        per_file[path] = fs
        pending_files[path] = fs.changes

        b_syms = b.symbols if b and not b.error else {}
        a_syms = a.symbols if a and not a.error else {}
        # A file that fails to parse on one side can't be compared structurally.
        if (b and b.error) or (a and a.error):
            continue

        for sid, new in a_syms.items():
            old = b_syms.get(sid)
            if old is None:
                added_pool.append((new, a))  # type: ignore[arg-type]
            elif old.kind == new.kind:
                ch = _compare(old, new, b, a)  # type: ignore[arg-type]
                if ch.status != "unchanged":
                    fs.changes.append(ch)
            else:  # kind changed (e.g. function -> class): treat as remove + add
                removed_pool.append((old, b))  # type: ignore[arg-type]
                added_pool.append((new, a))  # type: ignore[arg-type]
        for sid, old in b_syms.items():
            if sid not in a_syms:
                removed_pool.append((old, b))  # type: ignore[arg-type]

    # ---- rename / move detection across the whole project
    renames: dict[str, str] = {}
    used_added: set[str] = set()
    used_removed: set[str] = set()
    cand_removed = [(s, m) for s, m in removed_pool if s.kind in _RENAMEABLE and s.loc >= 3]
    cand_added = [(s, m) for s, m in added_pool if s.kind in _RENAMEABLE and s.loc >= 3]
    # 1) identical implementation under a new name / in a new place
    by_hash: dict[tuple[str, str, str], list[tuple[Symbol, ModuleInfo]]] = {}
    for s, m in cand_added:
        by_hash.setdefault((s.kind, s.body_hash, s.sig_hash), []).append((s, m))
    for s, m in cand_removed:
        for ns, nm in by_hash.get((s.kind, s.body_hash, s.sig_hash), []):
            if ns.id in used_added or ns.id == s.id:
                continue
            renames[s.id] = ns.id
            used_added.add(ns.id)
            used_removed.add(s.id)
            ch = _compare(s, ns, m, nm)
            ch.status = "renamed"
            ch.renamed_from = s.id
            ch.id = ns.id
            ch.name = ns.name
            pending_files[ns.file].append(ch)
            break
    # 2) very similar implementation (renamed + lightly edited). Bounded to keep this cheap.
    pairs_budget = 4000
    for s, m in cand_removed:
        if s.id in used_removed:
            continue
        a_lines = _seg_lines(m, s, skip_first=True)
        best: tuple[float, Symbol, ModuleInfo] | None = None
        for ns, nm in cand_added:
            if ns.id in used_added or ns.kind != s.kind:
                continue
            pairs_budget -= 1
            if pairs_budget < 0:
                break
            b_lines = _seg_lines(nm, ns, skip_first=True)
            if not a_lines or not b_lines:
                continue
            ratio = SequenceMatcher(None, a_lines, b_lines, autojunk=False).ratio()
            if ratio >= 0.8 and (best is None or ratio > best[0]):
                best = (ratio, ns, nm)
        if best:
            _, ns, nm = best
            renames[s.id] = ns.id
            used_added.add(ns.id)
            used_removed.add(s.id)
            ch = _compare(s, ns, m, nm)
            ch.status = "renamed"
            ch.renamed_from = s.id
            ch.id = ns.id
            ch.name = ns.name
            if "body" not in ch.changes:
                ch.changes.append("body")
                ch.semantic = True
            pending_files[ns.file].append(ch)

    for s, m in removed_pool:
        if s.id not in used_removed:
            pending_files[s.file].append(_removed(s))
    for s, m in added_pool:
        if s.id not in used_added:
            pending_files[s.file].append(_added(s, m))

    for fs in per_file.values():
        fs.changes.sort(key=lambda c: (c.line_after or c.line_before or 0, c.id))
        flat.extend(fs.changes)
    return per_file, flat, renames
