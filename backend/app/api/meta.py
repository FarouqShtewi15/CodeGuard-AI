from __future__ import annotations

from datetime import date, timedelta
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import cast, Date, func, select
from sqlalchemy.orm import Session

from ..ai.service import provider_status
from ..services.ai_settings import effective_settings
from ..analysis.rules.catalog import RULES, RULES_BY_ID
from ..analysis.samples import SAMPLES, SAMPLES_BY_ID
from ..config import Settings, get_settings
from ..database import check_database, get_db
from ..models import Finding, Review
from ..schemas import AIConfig, ConfigOut, FileIn, ReviewSummary, RuleOut, SampleDetail, SampleSummary, StatsOut

router = APIRouter(tags=["meta"])

DB = Annotated[Session, Depends(get_db)]
Cfg = Annotated[Settings, Depends(get_settings)]


@router.get("/health")
def health(settings: Cfg) -> dict:
    ok = check_database()
    return {"status": "ok" if ok else "degraded", "database": ok, "version": settings.app_version}


@router.get("/config", response_model=ConfigOut)
def get_config(settings: Cfg, db: DB) -> ConfigOut:
    st = provider_status(effective_settings(db, settings))
    return ConfigOut(
        app_name=settings.app_name,
        version=settings.app_version,
        ai=AIConfig(**st, sends_code=settings.ai_send_code),
        limits={
            "max_files": settings.max_files,
            "max_file_bytes": settings.max_file_bytes,
            "max_total_bytes": settings.max_total_bytes,
        },
        languages=["en", "ar"],
        git_import=settings.git_import_enabled, git_remote=settings.git_remote_enabled,
    )


@router.get("/rules", response_model=list[RuleOut])
def list_rules() -> list[RuleOut]:
    return [
        RuleOut(
            id=r.id, title=r.title, severity=r.severity, category=r.category, cwe=r.cwe, description=r.description,
            remediation=r.remediation, title_ar=r.title_ar, description_ar=r.description_ar,
            remediation_ar=r.remediation_ar, example_bad=r.example_bad, example_good=r.example_good, tags=list(r.tags),
        )
        for r in RULES
    ]


def _sample_summary(s: dict) -> SampleSummary:
    return SampleSummary(
        id=s["id"], title=s["title"], title_ar=s["title_ar"], description=s["description"],
        description_ar=s["description_ar"], tags=s["tags"], files_count=len(s["files"]),
    )


@router.get("/samples", response_model=list[SampleSummary])
def list_samples() -> list[SampleSummary]:
    return [_sample_summary(s) for s in SAMPLES]


@router.get("/samples/{sample_id}", response_model=SampleDetail)
def get_sample(sample_id: str) -> SampleDetail:
    s = SAMPLES_BY_ID.get(sample_id)
    if s is None:
        raise HTTPException(404, "Sample not found.")
    return SampleDetail(**_sample_summary(s).model_dump(), files=[FileIn(**f) for f in s["files"]])


@router.get("/stats", response_model=StatsOut)
def stats(db: DB) -> StatsOut:
    total = db.scalar(select(func.count(Review.id))) or 0
    avg = float(db.scalar(select(func.avg(Review.risk_score))) or 0.0)
    levels = {k: v for k, v in db.execute(select(Review.risk_level, func.count()).group_by(Review.risk_level)).all()}
    decisions = {k: v for k, v in db.execute(select(Review.decision, func.count()).group_by(Review.decision)).all()}
    sev = {
        k: v
        for k, v in db.execute(
            select(Finding.severity, func.count()).where(Finding.lifecycle == "introduced").group_by(Finding.severity)
        ).all()
    }
    top_rows = db.execute(
        select(Finding.rule_id, func.count().label("n"))
        .where(Finding.lifecycle == "introduced")
        .group_by(Finding.rule_id)
        .order_by(func.count().desc(), Finding.rule_id)
        .limit(8)
    ).all()
    top_rules = [
        {
            "rule_id": rid, "count": n,
            "title": RULES_BY_ID[rid].title if rid in RULES_BY_ID else rid,
            "title_ar": RULES_BY_ID[rid].title_ar if rid in RULES_BY_ID else rid,
            "severity": RULES_BY_ID[rid].severity if rid in RULES_BY_ID else "info",
        }
        for rid, n in top_rows
    ]

    days = 14
    # "Today" must come from the database: rows are bucketed by the database's calendar day, and Python's
    # local date can differ from it (different time zones, or just past midnight).
    today: date = db.scalar(select(func.current_date())) or date.today()
    start = today - timedelta(days=days - 1)
    day_col = cast(Review.created_at, Date)
    by_day = {
        d: (n, float(a or 0))
        for d, n, a in db.execute(
            select(day_col, func.count(), func.avg(Review.risk_score)).where(day_col >= start).group_by(day_col)
        ).all()
    }
    trend = []
    for i in range(days):
        d = start + timedelta(days=i)
        n, a = by_day.get(d, (0, 0.0))
        trend.append({"date": d.isoformat(), "count": n, "avg_risk": round(a, 1)})

    sums = db.execute(
        select(
            func.coalesce(func.sum(Review.lines_added), 0), func.coalesce(func.sum(Review.lines_removed), 0),
            func.coalesce(func.sum(Review.findings_introduced), 0), func.coalesce(func.sum(Review.findings_resolved), 0),
            func.coalesce(func.sum(Review.broken_count), 0), func.coalesce(func.sum(Review.impacted_count), 0),
            func.coalesce(func.sum(Review.files_changed), 0),
        )
    ).one()
    recent = db.scalars(select(Review).order_by(Review.created_at.desc()).limit(6)).all()
    return StatsOut(
        total_reviews=total,
        avg_risk=round(avg, 1),
        reviews_by_level={k: levels.get(k, 0) for k in ("low", "medium", "high", "critical")},
        findings_by_severity={k: sev.get(k, 0) for k in ("critical", "high", "medium", "low", "info")},
        top_rules=top_rules,
        trend=trend,
        totals={
            "lines_added": int(sums[0]), "lines_removed": int(sums[1]), "findings_introduced": int(sums[2]),
            "findings_resolved": int(sums[3]), "broken": int(sums[4]), "impacted": int(sums[5]), "files_changed": int(sums[6]),
        },
        recent=[ReviewSummary.model_validate(r) for r in recent],
        decisions={k: decisions.get(k, 0) for k in ("none", "approved", "changes_requested")},
    )
