"""Transparent risk scoring and "where should I look first" ranking."""
from __future__ import annotations

import math
from collections import defaultdict

from .pyparse import module_name_for
from .types import (
    CONFIDENCE_FACTOR,
    SEVERITY_WEIGHT,
    AnalysisMetrics,
    FocusItem,
    Finding,
    ImpactReport,
    RiskAssessment,
    RiskComponent,
    SymbolChange,
)

_CONF = {"high": 1.0, "medium": 0.8, "low": 0.55}
_DANGEROUS_CAPS = {"process": 3.0, "dynamic_code": 3.5, "deserialization": 3.0, "network": 2.0, "database": 1.0, "filesystem": 0.8}


def _qual(c: SymbolChange) -> str:
    """``Class.method`` style name (module prefix stripped)."""
    module, _ = module_name_for(c.file)
    return c.id[len(module) + 1 :] if c.id.startswith(module + ".") else c.name


def level_for(score: int) -> str:
    if score >= 75:
        return "critical"
    if score >= 50:
        return "high"
    if score >= 25:
        return "medium"
    return "low"


def assess_risk(
    findings: list[Finding],
    impact: ImpactReport,
    metrics: AnalysisMetrics,
    changes: list[SymbolChange],
) -> RiskAssessment:
    introduced = [f for f in findings if f.lifecycle == "introduced"]
    resolved = [f for f in findings if f.lifecycle == "resolved"]

    raw = sum(SEVERITY_WEIGHT[f.severity] * CONFIDENCE_FACTOR[f.confidence] * (1.0 if f.in_changed_code else 0.6) for f in introduced)
    f_pts = 55.0 * (1 - math.exp(-raw / 40.0))

    n_broken = len(impact.broken)
    b_pts = 25.0 * (1 - math.exp(-(n_broken * 8.0) / 25.0)) if n_broken else 0.0

    blast = sum(
        _CONF[i.confidence] / i.distance for i in impact.impacted if not i.changed_itself
    )
    pub_sig = sum(1 for c in changes if c.status in ("modified", "renamed") and c.breaking_signature and c.is_public)
    r_pts = min(15.0, 4.0 * math.log2(1 + blast)) + min(8.0, 2.0 * pub_sig)
    r_pts = min(20.0, r_pts)

    cap_pts = min(8.0, sum(_DANGEROUS_CAPS.get(cap, 0.0) for cap in impact.capabilities_added))

    lines_changed = metrics.lines_added + metrics.lines_removed
    cx_delta = sum(max(0, (c.complexity_after or 0) - (c.complexity_before or 0)) for c in changes if c.status in ("modified", "renamed"))
    s_pts = min(7.0, 1.2 * math.log2(1 + lines_changed / 20.0)) + min(5.0, cx_delta / 4.0)
    s_pts = min(10.0, s_pts)

    res_raw = sum(SEVERITY_WEIGHT[f.severity] * CONFIDENCE_FACTOR[f.confidence] for f in resolved)
    res_pts = -min(10.0, res_raw * 0.25)

    total = f_pts + b_pts + r_pts + cap_pts + s_pts + res_pts
    score = max(0, min(100, round(total)))

    floor_reason = None
    crit = [f for f in introduced if f.severity == "critical" and f.confidence != "low"]
    high = [f for f in introduced if f.severity == "high" and f.confidence != "low"]
    if crit and score < 75:
        score, floor_reason = 75, "critical_finding"
    elif n_broken and score < 55:
        score, floor_reason = 55, "breaking_change"
    elif high and score < 40:
        score, floor_reason = 40, "high_finding"

    level = level_for(score)
    notable = any(f.severity in ("critical", "high", "medium") for f in introduced)
    if level == "low":
        rec = "review" if notable or n_broken else "approve"
    elif level == "medium":
        rec = "review"
    elif level == "high":
        rec = "careful_review"
    else:
        rec = "block"

    comps = [
        RiskComponent(key="findings", points=round(f_pts, 1), detail={"introduced": len(introduced), "critical": len(crit), "high": len(high)}),
        RiskComponent(key="breaking", points=round(b_pts, 1), detail={"broken": n_broken}),
        RiskComponent(key="blast_radius", points=round(r_pts, 1), detail={"impacted": sum(1 for i in impact.impacted if not i.changed_itself), "public_signature_changes": pub_sig}),
        RiskComponent(key="capabilities", points=round(cap_pts, 1), detail={"added": sorted(impact.capabilities_added)}),
        RiskComponent(key="size", points=round(s_pts, 1), detail={"lines_changed": lines_changed, "complexity_delta": cx_delta}),
        RiskComponent(key="resolved", points=round(res_pts, 1), detail={"resolved": len(resolved)}),
    ]
    return RiskAssessment(score=score, level=level, recommendation=rec, components=comps, floor_reason=floor_reason)  # type: ignore[arg-type]


def build_focus(
    changes: list[SymbolChange],
    findings: list[Finding],
    impact: ImpactReport,
    limit: int = 25,
) -> list[FocusItem]:
    by_symbol: dict[str, list[Finding]] = defaultdict(list)
    for f in findings:
        if f.lifecycle == "introduced" and f.symbol:
            by_symbol[f.symbol].append(f)
    callers: dict[str, int] = defaultdict(int)
    for i in impact.impacted:
        if i.distance == 1 and not i.changed_itself:
            callers[i.caused_by] += 1
    broken_by_target: dict[str, int] = defaultdict(int)
    broken_by_caller: dict[str, int] = defaultdict(int)
    for b in impact.broken:
        broken_by_target[b.target] += 1
        broken_by_caller[b.caller] += 1

    items: list[FocusItem] = []
    for c in changes:
        if c.status == "unchanged" or (c.status == "modified" and not c.semantic):
            continue
        reasons: list[dict] = []
        pr = 0.0
        fs = by_symbol.get(c.id, [])
        if fs:
            w = sum(SEVERITY_WEIGHT[f.severity] * CONFIDENCE_FACTOR[f.confidence] for f in fs)
            pr += w / 2.0
            top = max(fs, key=lambda f: SEVERITY_WEIGHT[f.severity])
            reasons.append({"code": "introduced_findings", "count": len(fs), "severity": top.severity})
        nb = broken_by_target.get(c.id, 0)
        if c.status == "removed":
            nb = broken_by_target.get(c.id, 0)
            if nb:
                pr += 10 + 5 * min(nb, 4)
                reasons.append({"code": "removed_but_referenced", "count": nb})
            else:
                pr += 2
                reasons.append({"code": "symbol_removed"})
        elif nb:
            pr += 12 + 3 * min(nb, 4)
            reasons.append({"code": "breaks_callers", "count": nb})
        nbc = broken_by_caller.get(c.id, 0)
        if nbc and c.status != "removed":
            pr += 8
            reasons.append({"code": "contains_broken_call", "count": nbc})
        n_callers = callers.get(c.id, 0)
        if n_callers and c.status in ("modified", "renamed"):
            pr += min(10.0, 1.5 * n_callers)
            reasons.append({"code": "has_dependents", "count": n_callers})
        if c.status in ("modified", "renamed") and c.breaking_signature and c.is_public:
            pr += 6
            reasons.append({"code": "public_signature_changed"})
        if c.status == "renamed":
            pr += 2
            reasons.append({"code": "renamed", "from": c.renamed_from})
        dcx = (c.complexity_after or 0) - (c.complexity_before or 0)
        if c.status in ("modified", "renamed") and dcx > 0:
            pr += min(6.0, float(dcx))
            reasons.append({"code": "complexity_increased", "before": c.complexity_before, "after": c.complexity_after})
        if c.churn and c.churn >= 0.4 and (c.loc_after or 0) >= 8:
            pr += 5 * c.churn
            reasons.append({"code": "heavily_rewritten", "churn": c.churn})
        dangerous = [cap for cap in c.capabilities_added if cap in _DANGEROUS_CAPS]
        if dangerous:
            pr += 3.5 * len(dangerous)
            reasons.append({"code": "new_capability", "capabilities": dangerous})
        if c.status == "added" and not reasons:
            pr += 0.8
            reasons.append({"code": "new_code"})
        if c.status == "modified" and not reasons:
            pr += 1.5
            reasons.append({"code": "behavior_changed"})
        if pr <= 0.4:
            continue
        items.append(FocusItem(
            id=c.id, name=_qual(c),
            kind=c.kind, file=c.file, line=c.line_after or c.line_before, priority=round(pr, 1), reasons=reasons,
        ))
    items.sort(key=lambda i: -i.priority)
    return items[:limit]
