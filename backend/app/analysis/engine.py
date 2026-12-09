"""CodeGuard analysis engine: compare two versions of a Python project end to end."""
from __future__ import annotations

import re
import time
from collections import defaultdict

from .diffing import diff_texts, normalise_text, range_overlaps
from .graph import ProjectIndex
from .impact import build_impact
from .pyparse import ModuleInfo, Symbol, parse_module, sha
from .risk import assess_risk, build_focus
from .rules.catalog import RULES_BY_ID
from .rules.changerules import change_findings
from .rules.scanner import RawFinding, scan_module
from .symdiff import diff_symbols
from .types import (
    SEVERITY_ORDER,
    AnalysisMetrics,
    AnalysisResult,
    ChangeType,
    FileInput,
    FileResult,
    FileSymbols,
    Finding,
)

ENGINE_VERSION = "1.0.0"
_PY_EXT = (".py", ".pyi")


def normalize_path(path: str) -> str:
    p = path.replace("\\", "/").strip()
    p = re.sub(r"^(\./)+", "", p)
    p = re.sub(r"/{2,}", "/", p).lstrip("/")
    return p or "untitled.py"


def _is_python(path: str) -> bool:
    return path.lower().endswith(_PY_EXT)


def _syntax_findings(mod: ModuleInfo | None) -> list[RawFinding]:
    if mod is None or not mod.error:
        return []
    line = int(mod.error.get("line") or 1)
    text = mod.lines[line - 1].strip() if 0 < line <= len(mod.lines) else ""
    return [
        RawFinding(
            rule_id="CG-Q000", severity="high", confidence="high", message=f"Syntax error: {mod.error.get('message')}",
            line=line, end_line=line, column=int(mod.error.get("column") or 0), snippet=text[:300], symbol=None,
            fp_key="syntax-error", data={"message": mod.error.get("message")}, file=mod.path,
        )
    ]


def _fingerprints(raws: list[RawFinding], rename_map: dict[str, str]) -> list[tuple[RawFinding, str]]:
    counts: dict[tuple[str, str, str], int] = defaultdict(int)
    out: list[tuple[RawFinding, str]] = []
    for r in sorted(raws, key=lambda r: (r.line, r.rule_id)):
        sym = rename_map.get(r.symbol or "", r.symbol or "")
        key = (r.rule_id, sym, sha(r.fp_key))
        idx = counts[key]
        counts[key] += 1
        out.append((r, sha(f"{key[0]}|{key[1]}|{key[2]}|{idx}")))
    return out


def _to_finding(raw: RawFinding, path: str, fp: str, lifecycle: str, changed_ranges: list[list[int]], force_changed: bool = False) -> Finding:
    meta = RULES_BY_ID[raw.rule_id]
    in_changed = force_changed or range_overlaps(raw.line, raw.end_line, changed_ranges)
    return Finding(
        rule_id=raw.rule_id, title=meta.title, severity=raw.severity,  # type: ignore[arg-type]
        category=meta.category,  # type: ignore[arg-type]
        confidence=raw.confidence,  # type: ignore[arg-type]
        message=raw.message, file=path, line=raw.line, end_line=raw.end_line, column=raw.column,
        snippet=raw.snippet or None, symbol=raw.symbol, cwe=meta.cwe, fingerprint=fp,
        lifecycle=lifecycle,  # type: ignore[arg-type]
        in_changed_code=in_changed, data=raw.data,
    )


def analyze(files: list[FileInput]) -> AnalysisResult:
    t0 = time.perf_counter()

    # ---------------------------------------------------------------- normalise
    merged: dict[str, FileInput] = {}
    for f in files:
        path = normalize_path(f.path)
        b, a = normalise_text(f.before), normalise_text(f.after)
        if b is None and a is None:
            continue
        merged[path] = FileInput(path=path, before=b, after=a)
    inputs = list(merged.values())

    def change_type(f: FileInput) -> ChangeType:
        if f.before is None:
            return "added"
        if f.after is None:
            return "deleted"
        return "unchanged" if f.before == f.after else "modified"

    ctypes = {f.path: change_type(f) for f in inputs}

    # -------------------------------------------------------------------- parse
    before_mods: dict[str, ModuleInfo] = {}
    after_mods: dict[str, ModuleInfo] = {}
    for f in inputs:
        if not _is_python(f.path):
            continue
        if f.before is not None:
            before_mods[f.path] = parse_module(f.path, f.before)
        if f.after is not None:
            # Identical text -> reuse the parse result (parse once, not twice)
            after_mods[f.path] = before_mods[f.path] if f.before == f.after and f.path in before_mods else parse_module(f.path, f.after)

    # ------------------------------------------------------------ symbol diff
    per_file_syms, flat_changes, renames = diff_symbols(before_mods, after_mods)

    before_syms: dict[str, Symbol] = {}
    for m in before_mods.values():
        if m.tree is not None:
            before_syms.update(m.symbols)
    after_syms: dict[str, Symbol] = {}
    for m in after_mods.values():
        if m.tree is not None:
            after_syms.update(m.symbols)

    # A file that no longer parses must not make all of its symbols look "removed".
    broken_after = {p for p, m in after_mods.items() if m.error}
    removed_ids = {
        sid for sid, s in before_syms.items()
        if sid not in after_syms and s.file not in broken_after
    }

    before_ix = ProjectIndex(before_mods)
    after_ix = ProjectIndex(after_mods, removed_ids=removed_ids)

    # -------------------------------------------------------------- diff + scan
    file_results: list[FileResult] = []
    findings: list[Finding] = []
    deleted_files: list[str] = []

    for f in inputs:
        ct = ctypes[f.path]
        diff = diff_texts(f.before, f.after)
        syms = per_file_syms.get(f.path) or FileSymbols(path=f.path, module=f.path)
        file_results.append(FileResult(
            path=f.path, change_type=ct, diff=diff, symbols=syms, lines_added=diff.added, lines_removed=diff.removed,
        ))
        if ct == "deleted":
            deleted_files.append(f.path)
        if ct == "unchanged" or not _is_python(f.path):
            continue

        bm, am = before_mods.get(f.path), after_mods.get(f.path)
        raw_before = (scan_module(bm) if bm and bm.tree else []) + _syntax_findings(bm)
        raw_after = (scan_module(am) if am and am.tree else []) + _syntax_findings(am)
        # Findings keyed by fingerprint; symbols that were renamed get their old scope mapped to the new id.
        remaining: dict[str, list[tuple[RawFinding, str]]] = defaultdict(list)
        for r, fp in _fingerprints(raw_before, renames):
            remaining[fp].append((r, fp))
        for r, fp in _fingerprints(raw_after, {}):
            if remaining.get(fp):
                remaining[fp].pop()
                findings.append(_to_finding(r, f.path, fp, "existing", []))
            else:
                findings.append(_to_finding(r, f.path, fp, "introduced", diff.changed_after))
        for fp, items in remaining.items():
            for r, _ in items:
                findings.append(_to_finding(r, f.path, fp, "resolved", diff.changed_before))

    # ------------------------------------------------------ change-aware rules
    for r in change_findings(flat_changes, before_syms, after_syms, before_mods, after_mods, deleted_files):
        path = r.file or (after_syms.get(r.symbol or "") or before_syms.get(r.symbol or "") or Symbol("", "", "", "", "", None, 0, 0)).file
        fp = sha(f"{r.rule_id}|{r.symbol}|{r.fp_key}")
        findings.append(_to_finding(r, path, fp, "introduced", [], force_changed=True))

    # ------------------------------------------------------------------ impact
    impact, graph = build_impact(before_ix, after_ix, before_mods, after_mods, flat_changes)

    for b in impact.broken:
        rule = "CG-C005" if b.kind == "removed_symbol" else "CG-C004"
        meta = RULES_BY_ID[rule]
        am = after_mods.get(b.caller_file)
        snippet = am.lines[b.line - 1].strip()[:300] if am and 0 < b.line <= len(am.lines) else None
        findings.append(Finding(
            rule_id=rule, title=meta.title, severity=meta.severity, category="change",  # type: ignore[arg-type]
            confidence="high", message=b.detail[0].upper() + b.detail[1:], file=b.caller_file, line=b.line, end_line=b.line,
            snippet=snippet, symbol=b.caller, cwe=meta.cwe,
            fingerprint=sha(f"{rule}|{b.caller}|{b.target}|{b.line}"), lifecycle="introduced", in_changed_code=True,
            data={"target": b.target, "kind": b.kind},
        ))

    findings.sort(key=lambda f: (
        {"introduced": 0, "resolved": 2, "existing": 1}[f.lifecycle], -SEVERITY_ORDER[f.severity], f.file, f.line,
    ))

    # ---- annotate graph nodes with finding counts
    per_symbol: dict[str, list[Finding]] = defaultdict(list)
    for f in findings:
        if f.lifecycle == "introduced" and f.symbol:
            per_symbol[f.symbol].append(f)
    for n in graph.nodes:
        fs = per_symbol.get(n.id, [])
        if fs:
            n.findings = len(fs)
            n.max_severity = max(fs, key=lambda x: SEVERITY_ORDER[x.severity]).severity

    # ----------------------------------------------------------------- metrics
    sem_changes = [c for c in flat_changes if c.status != "unchanged" and (c.semantic or c.status != "modified")]
    metrics = AnalysisMetrics(
        files_total=len(inputs),
        files_changed=sum(1 for t in ctypes.values() if t != "unchanged"),
        files_added=sum(1 for t in ctypes.values() if t == "added"),
        files_deleted=sum(1 for t in ctypes.values() if t == "deleted"),
        lines_added=sum(fr.lines_added for fr in file_results),
        lines_removed=sum(fr.lines_removed for fr in file_results),
        symbols_total_before=sum(1 for s in before_syms.values() if s.kind != "module"),
        symbols_total_after=sum(1 for s in after_syms.values() if s.kind != "module"),
        symbols_changed=len(sem_changes),
        symbols_added=sum(1 for c in sem_changes if c.status == "added"),
        symbols_removed=sum(1 for c in sem_changes if c.status == "removed"),
        symbols_modified=sum(1 for c in sem_changes if c.status in ("modified", "renamed")),
        impacted_count=sum(1 for i in impact.impacted if not i.changed_itself),
        broken_count=len(impact.broken),
        findings_introduced=sum(1 for f in findings if f.lifecycle == "introduced"),
        findings_existing=sum(1 for f in findings if f.lifecycle == "existing"),
        findings_resolved=sum(1 for f in findings if f.lifecycle == "resolved"),
        edges_total=len(after_ix.edges),
    )
    risk = assess_risk(findings, impact, metrics, flat_changes)
    focus = build_focus(flat_changes, findings, impact)
    metrics.duration_ms = int((time.perf_counter() - t0) * 1000)

    return AnalysisResult(
        engine_version=ENGINE_VERSION, metrics=metrics, files=file_results, findings=findings,
        graph=graph, impact=impact, risk=risk, focus=focus,
    )
