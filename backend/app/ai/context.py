"""Turn a stored review into a compact, evidence-only context for the explainer."""
from __future__ import annotations

import difflib
from typing import Any

SEVERITY_RANK = {"critical": 4, "high": 3, "medium": 2, "low": 1, "info": 0}


def _unified(path: str, before: str | None, after: str | None, limit_chars: int) -> str:
    a = (before or "").splitlines()
    b = (after or "").splitlines()
    lines = list(difflib.unified_diff(a, b, f"a/{path}", f"b/{path}", n=2, lineterm=""))
    text = "\n".join(lines)
    return text if len(text) <= limit_chars else text[: limit_chars - 20] + "\n… (truncated)"


def build_context(
    *,
    title: str,
    analysis: dict[str, Any],
    findings: list[dict[str, Any]],
    files: list[dict[str, Any]],
    send_code: bool = True,
    max_diff_chars: int = 7000,
) -> dict[str, Any]:
    risk = analysis.get("risk", {})
    impact = analysis.get("impact", {})
    metrics = analysis.get("metrics", {})

    introduced = sorted(
        (f for f in findings if f["lifecycle"] == "introduced"),
        key=lambda f: (-SEVERITY_RANK.get(f["severity"], 0), f["file_path"], f["line"]),
    )
    resolved = [f for f in findings if f["lifecycle"] == "resolved"]

    symbol_changes: list[dict[str, Any]] = []
    for f in files:
        for c in (f.get("symbols") or {}).get("changes", []):
            if c["status"] == "unchanged" or (c["status"] == "modified" and not c.get("semantic", True)):
                continue
            symbol_changes.append(
                {
                    "id": c["id"],
                    "kind": c["kind"],
                    "status": c["status"],
                    "changes": c.get("changes", []),
                    "signature_before": c.get("signature_before"),
                    "signature_after": c.get("signature_after"),
                    "renamed_from": c.get("renamed_from"),
                    "breaking_signature": c.get("breaking_signature", False),
                    "capabilities_added": c.get("capabilities_added", []),
                    "complexity": [c.get("complexity_before"), c.get("complexity_after")],
                    "file": c["file"],
                }
            )

    ctx: dict[str, Any] = {
        "title": title,
        "risk": {
            "score": risk.get("score"),
            "level": risk.get("level"),
            "recommendation": risk.get("recommendation"),
            "floor_reason": risk.get("floor_reason"),
        },
        "metrics": {
            k: metrics.get(k)
            for k in (
                "files_changed", "files_added", "files_deleted", "lines_added", "lines_removed",
                "symbols_added", "symbols_removed", "symbols_modified", "impacted_count", "broken_count",
                "findings_introduced", "findings_resolved", "findings_existing",
            )
        },
        "files": [
            {"path": f["path"], "change": f["change_type"], "added": f["lines_added"], "removed": f["lines_removed"]}
            for f in files
            if f["change_type"] != "unchanged"
        ][:30],
        "symbol_changes": symbol_changes[:40],
        "introduced_findings": [
            {
                "rule": f["rule_id"],
                "title": f["title"],
                "severity": f["severity"],
                "confidence": f["confidence"],
                "location": f"{f['file_path']}:{f['line']}",
                "symbol": f.get("symbol"),
                "message": f["message"],
                "code": (f.get("snippet") or "")[:200] if send_code else None,
            }
            for f in introduced[:25]
        ],
        "resolved_findings": [
            {"rule": f["rule_id"], "title": f["title"], "severity": f["severity"], "location": f"{f['file_path']}:{f['line']}"}
            for f in resolved[:10]
        ],
        "broken_references": [
            {
                "kind": b["kind"], "caller": b["caller"], "target": b["target"],
                "location": f"{b['caller_file']}:{b['line']}", "detail": b["detail"],
            }
            for b in impact.get("broken", [])[:15]
        ],
        "impacted_unchanged": [
            {
                "symbol": i["id"], "distance": i["distance"], "relation": i["relation"],
                "because": [r.get("code") for r in i.get("reasons", [])], "location": f"{i['file']}:{i.get('line')}",
            }
            for i in impact.get("impacted", [])
            if not i.get("changed_itself")
        ][:15],
        "new_dependencies": impact.get("new_dependencies", []),
        "capabilities_added": impact.get("capabilities_added", {}),
        "review_focus": [
            {"symbol": f["name"], "file": f["file"], "priority": f["priority"], "why": [r.get("code") for r in f["reasons"]]}
            for f in analysis.get("focus", [])[:8]
        ],
    }
    if send_code:
        budget = max_diff_chars
        excerpts = []
        # most relevant files first: the ones with the most severe introduced findings
        weight: dict[str, int] = {}
        for f in introduced:
            weight[f["file_path"]] = max(weight.get(f["file_path"], 0), SEVERITY_RANK.get(f["severity"], 0) + 1)
        for f in sorted(files, key=lambda x: (-weight.get(x["path"], 0), x["path"])):
            if f["change_type"] == "unchanged" or budget <= 400:
                continue
            text = _unified(f["path"], f.get("before"), f.get("after"), min(2200, budget))
            budget -= len(text)
            excerpts.append({"file": f["path"], "diff": text})
        ctx["diff_excerpts"] = excerpts
    return ctx
