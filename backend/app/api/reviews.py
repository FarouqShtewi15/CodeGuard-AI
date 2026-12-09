from __future__ import annotations

import re
import uuid
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from fastapi.responses import JSONResponse
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..ai.service import generate_explanation
from ..services.ai_settings import effective_settings
from ..analysis.types import FileDiff, FileSymbols, Graph
from ..config import Settings, get_settings
from ..database import get_db
from ..models import AIExplanation, Finding, Review, ReviewFile
from ..schemas import (
    ExplainRequest,
    ExplanationOut,
    FileDetail,
    FindingList,
    FindingOut,
    FindingPatch,
    ReviewCreate,
    ReviewDetail,
    ReviewList,
    ReviewPatch,
    ReviewSummary,
)
from ..services import review_service as svc
from ..services.report import render_markdown

router = APIRouter(prefix="/reviews", tags=["reviews"])

DB = Annotated[Session, Depends(get_db)]
Cfg = Annotated[Settings, Depends(get_settings)]
SORTS = {
    "newest": Review.created_at.desc(),
    "oldest": Review.created_at.asc(),
    "risk": Review.risk_score.desc(),
    "risk_asc": Review.risk_score.asc(),
}


def _like(term: str) -> str:
    return "%" + term.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_") + "%"


def _csv(value: str | None) -> list[str]:
    return [v.strip() for v in value.split(",") if v.strip()] if value else []


# ------------------------------------------------------------------------- reviews


@router.post("", response_model=ReviewDetail, status_code=201)
def create_review(payload: ReviewCreate, db: DB, settings: Cfg) -> ReviewDetail:
    review = svc.create_review(db, payload, settings)
    return svc.to_detail(db, review)


@router.get("", response_model=ReviewList)
def list_reviews(
    db: DB,
    q: str | None = Query(None, max_length=100),
    risk: str | None = Query(None, description="comma separated: low,medium,high,critical"),
    decision: str | None = Query(None, description="comma separated: none,approved,changes_requested"),
    sort: str = Query("newest"),
    limit: int = Query(20, ge=1, le=100),
    offset: int = Query(0, ge=0),
) -> ReviewList:
    stmt = select(Review)
    if q:
        stmt = stmt.where(or_(Review.title.ilike(_like(q), escape="\\"), Review.description.ilike(_like(q), escape="\\")))
    if levels := _csv(risk):
        stmt = stmt.where(Review.risk_level.in_(levels))
    if decisions := _csv(decision):
        stmt = stmt.where(Review.decision.in_(decisions))
    total = db.scalar(select(func.count()).select_from(stmt.subquery())) or 0
    rows = db.scalars(stmt.order_by(SORTS.get(sort, SORTS["newest"]), Review.id).limit(limit).offset(offset)).all()
    return ReviewList(items=[ReviewSummary.model_validate(r) for r in rows], total=total, limit=limit, offset=offset)


@router.get("/{review_id}", response_model=ReviewDetail)
def get_review(review_id: uuid.UUID, db: DB) -> ReviewDetail:
    return svc.to_detail(db, svc.get_review_or_404(db, review_id))


@router.patch("/{review_id}", response_model=ReviewDetail)
def patch_review(review_id: uuid.UUID, payload: ReviewPatch, db: DB) -> ReviewDetail:
    review = svc.get_review_or_404(db, review_id)
    if payload.title is not None:
        review.title = payload.title.strip()
    if "description" in payload.model_fields_set:
        review.description = payload.description or None
    svc.apply_decision(review, payload.decision, payload.decision_note, "decision_note" in payload.model_fields_set)
    db.commit()
    db.refresh(review)
    return svc.to_detail(db, review)


@router.delete("/{review_id}", status_code=204)
def delete_review(review_id: uuid.UUID, db: DB) -> Response:
    review = svc.get_review_or_404(db, review_id)
    db.delete(review)
    db.commit()
    return Response(status_code=204)


# --------------------------------------------------------------------------- files


@router.get("/{review_id}/inputs")
def get_inputs(review_id: uuid.UUID, db: DB) -> dict:
    """The submitted before/after texts, to load a review back into the editor ("edit & re-run")."""
    review = svc.get_review_or_404(db, review_id)
    return {"title": review.title, "description": review.description, "files": svc.review_inputs(db, review)}


@router.get("/{review_id}/files/{file_id}", response_model=FileDetail)
def get_file(review_id: uuid.UUID, file_id: uuid.UUID, db: DB) -> FileDetail:
    f = db.get(ReviewFile, file_id)
    if f is None or f.review_id != review_id:
        raise HTTPException(404, "File not found.")
    return FileDetail(
        id=f.id, path=f.path, change_type=f.change_type, before=f.before_content, after=f.after_content,
        lines_added=f.lines_added, lines_removed=f.lines_removed,
        diff=FileDiff.model_validate(f.diff), symbols=FileSymbols.model_validate(f.symbols),
    )


# ---------------------------------------------------------------------- findings


@router.get("/{review_id}/findings", response_model=FindingList)
def list_findings(
    review_id: uuid.UUID,
    db: DB,
    severity: str | None = None,
    lifecycle: str | None = None,
    category: str | None = None,
    triage: str | None = None,
    rule: str | None = None,
    file: str | None = None,
    q: str | None = Query(None, max_length=100),
) -> FindingList:
    svc.get_review_or_404(db, review_id)
    base = select(Finding).where(Finding.review_id == review_id)
    stmt = base
    for col, val in (
        (Finding.severity, severity), (Finding.lifecycle, lifecycle), (Finding.category, category),
        (Finding.triage, triage), (Finding.rule_id, rule),
    ):
        if vals := _csv(val):
            stmt = stmt.where(col.in_(vals))
    if file:
        stmt = stmt.where(Finding.file_path == file)
    if q:
        like = _like(q)
        stmt = stmt.where(or_(
            Finding.message.ilike(like, escape="\\"), Finding.title.ilike(like, escape="\\"),
            Finding.file_path.ilike(like, escape="\\"), Finding.symbol.ilike(like, escape="\\"),
            Finding.rule_id.ilike(like, escape="\\"),
        ))
    rows = db.scalars(stmt.order_by(Finding.position)).all()

    def facet(col: Any) -> dict[str, int]:
        return {k: v for k, v in db.execute(select(col, func.count()).where(Finding.review_id == review_id).group_by(col)).all()}

    return FindingList(
        items=[FindingOut.model_validate(r) for r in rows],
        total=len(rows),
        counts={
            "severity": facet(Finding.severity), "lifecycle": facet(Finding.lifecycle),
            "category": facet(Finding.category), "triage": facet(Finding.triage),
        },
    )


@router.patch("/{review_id}/findings/{finding_id}", response_model=FindingOut)
def patch_finding(review_id: uuid.UUID, finding_id: uuid.UUID, payload: FindingPatch, db: DB) -> FindingOut:
    f = db.get(Finding, finding_id)
    if f is None or f.review_id != review_id:
        raise HTTPException(404, "Finding not found.")
    if payload.triage is not None:
        f.triage = payload.triage
    if "triage_note" in payload.model_fields_set:
        f.triage_note = payload.triage_note or None
    db.commit()
    db.refresh(f)
    return FindingOut.model_validate(f)


# ------------------------------------------------------------------------- graph


@router.get("/{review_id}/graph", response_model=Graph)
def get_graph(review_id: uuid.UUID, db: DB) -> Graph:
    review = svc.get_review_or_404(db, review_id)
    return Graph.model_validate((review.analysis or {}).get("graph", {}))


# -------------------------------------------------------------------------- AI


def _explanation_out(e: AIExplanation) -> ExplanationOut:
    return ExplanationOut(
        review_id=e.review_id, language=e.language, provider=e.provider, model=e.model, note=e.note,
        content=e.content, latency_ms=e.latency_ms, input_tokens=e.input_tokens, output_tokens=e.output_tokens,
        created_at=e.created_at,
    )


def _find_explanation(db: Session, review_id: uuid.UUID, language: str) -> AIExplanation | None:
    return db.scalar(select(AIExplanation).where(AIExplanation.review_id == review_id, AIExplanation.language == language))


@router.get("/{review_id}/explanation", response_model=ExplanationOut)
def get_explanation(review_id: uuid.UUID, db: DB, language: str = Query("en", pattern="^(en|ar)$")) -> ExplanationOut:
    svc.get_review_or_404(db, review_id)
    e = _find_explanation(db, review_id, language)
    if e is None:
        raise HTTPException(404, "No explanation has been generated yet.")
    return _explanation_out(e)


@router.post("/{review_id}/explanation", response_model=ExplanationOut)
def create_explanation(review_id: uuid.UUID, payload: ExplainRequest, db: DB, settings: Cfg) -> ExplanationOut:
    review = svc.get_review_or_404(db, review_id)
    existing = _find_explanation(db, review_id, payload.language)
    if existing is not None and not payload.regenerate:
        return _explanation_out(existing)
    ai = effective_settings(db, settings)  # provider and keys chosen in the Settings page win over .env
    ctx = svc.build_ai_context(db, review, ai)
    res = generate_explanation(ctx, payload.language, ai)
    content = res.content.model_dump(mode="json")
    if existing is None:
        existing = AIExplanation(review_id=review_id, language=payload.language)
        db.add(existing)
    existing.provider, existing.model, existing.note = res.provider, res.model, res.note
    existing.content = content
    existing.input_tokens, existing.output_tokens, existing.latency_ms = res.input_tokens, res.output_tokens, res.latency_ms
    try:
        db.commit()
    except IntegrityError:  # a concurrent request created it first
        db.rollback()
        again = _find_explanation(db, review_id, payload.language)
        if again is None:
            raise
        return _explanation_out(again)
    db.refresh(existing)
    return _explanation_out(existing)


# ------------------------------------------------------------------------ export


def _slug(title: str, fallback: str) -> str:
    s = re.sub(r"[^A-Za-z0-9._-]+", "-", title).strip("-").lower()
    return s[:60] or fallback


@router.get("/{review_id}/export")
def export_review(
    review_id: uuid.UUID, db: DB, format: str = Query("markdown", pattern="^(markdown|json)$"),
    language: str = Query("en", pattern="^(en|ar)$"),
) -> Response:
    review = svc.get_review_or_404(db, review_id)
    findings = db.scalars(select(Finding).where(Finding.review_id == review_id).order_by(Finding.position)).all()
    e = _find_explanation(db, review_id, language)
    explanation = _explanation_out(e).model_dump(mode="json") if e else None
    name = f"codeguard-{_slug(review.title, str(review_id)[:8])}"
    if format == "json":
        detail = svc.to_detail(db, review).model_dump(mode="json")
        body = {
            "review": detail,
            "findings": [FindingOut.model_validate(f).model_dump(mode="json") for f in findings],
            "graph": (review.analysis or {}).get("graph"),
            "explanation": explanation,
        }
        return JSONResponse(body, headers={"Content-Disposition": f'attachment; filename="{name}.json"'})
    md = render_markdown(review, list(findings), explanation, language)
    return Response(md, media_type="text/markdown; charset=utf-8", headers={"Content-Disposition": f'attachment; filename="{name}.md"'})
