from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import datetime, timezone
from typing import Any

from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, defer

from ..ai.context import build_context
from ..analysis.engine import analyze, normalize_path
from ..analysis.messages_ar import to_arabic
from ..analysis.diffing import normalise_text
from ..analysis.types import SEVERITY_ORDER, AnalysisMetrics, FileInput, FocusItem, ImpactReport, RiskAssessment
from ..config import Settings
from ..models import Finding, Review, ReviewFile
from ..schemas import FileSummary, ReviewCreate, ReviewDetail, RunComparison, RunFinding


# ------------------------------------------------------------------------ validation


def validate_payload(payload: ReviewCreate, settings: Settings) -> list[FileInput]:
    if len(payload.files) > settings.max_files:
        raise HTTPException(413, f"Too many files: at most {settings.max_files} per review.")
    merged: dict[str, FileInput] = {}
    total = 0
    for f in payload.files:
        for side, text in (("before", f.before), ("after", f.after)):
            if text is None:
                continue
            size = len(text.encode("utf-8", "ignore"))
            total += size
            if size > settings.max_file_bytes:
                raise HTTPException(413, f"'{f.path}' ({side}) is larger than {settings.max_file_bytes // 1000} KB.")
            if "\x00" in text:
                raise HTTPException(422, f"'{f.path}' ({side}) looks like a binary file; only text files are supported.")
        if f.before is None and f.after is None:
            raise HTTPException(422, f"'{f.path}': provide a 'before' and/or an 'after' version.")
        merged[normalize_path(f.path)] = FileInput(path=f.path, before=f.before, after=f.after)
    if total > settings.max_total_bytes:
        raise HTTPException(413, f"The submitted code is larger than {settings.max_total_bytes // 1_000_000} MB in total.")
    return list(merged.values())


def default_title(files: list[FileInput]) -> str:
    changed = [f for f in files if f.before != f.after] or files
    first = normalize_path(changed[0].path).rsplit("/", 1)[-1]
    return first if len(changed) == 1 else f"{first} + {len(changed) - 1} more"


# --------------------------------------------------------------------------- create


def create_review(
    db: Session, payload: ReviewCreate, settings: Settings, source: dict[str, Any] | None = None
) -> Review:
    inputs = validate_payload(payload, settings)
    previous = db.get(Review, payload.previous_id) if payload.previous_id else None
    result = analyze(inputs)
    contents = {normalize_path(f.path): (normalise_text(f.before), normalise_text(f.after)) for f in inputs}

    introduced = [f for f in result.findings if f.lifecycle == "introduced"]
    max_sev = max(introduced, key=lambda f: SEVERITY_ORDER[f.severity]).severity if introduced else None
    m = result.metrics

    review = Review(
        title=(payload.title or "").strip() or default_title(inputs),
        description=(payload.description or None),
        source=source,
        previous_id=previous.id if previous else None,
        status="completed",
        risk_score=result.risk.score,
        risk_level=result.risk.level,
        recommendation=result.risk.recommendation,
        max_severity=max_sev,
        files_total=m.files_total,
        files_changed=m.files_changed,
        lines_added=m.lines_added,
        lines_removed=m.lines_removed,
        symbols_changed=m.symbols_changed,
        impacted_count=m.impacted_count,
        broken_count=m.broken_count,
        findings_introduced=m.findings_introduced,
        findings_existing=m.findings_existing,
        findings_resolved=m.findings_resolved,
        analysis={
            "engine_version": result.engine_version,
            "metrics": m.model_dump(mode="json"),
            "risk": result.risk.model_dump(mode="json"),
            "impact": result.impact.model_dump(mode="json"),
            "graph": result.graph.model_dump(mode="json"),
            "focus": [f.model_dump(mode="json") for f in result.focus],
        },
    )
    for i, fr in enumerate(result.files):
        before, after = contents.get(fr.path, (None, None))
        review.files.append(
            ReviewFile(
                position=i, path=fr.path, change_type=fr.change_type, before_content=before, after_content=after,
                lines_added=fr.lines_added, lines_removed=fr.lines_removed,
                diff=fr.diff.model_dump(mode="json"), symbols=fr.symbols.model_dump(mode="json"),
            )
        )
    for i, f in enumerate(result.findings):
        review.findings.append(
            Finding(
                position=i, file_path=f.file, rule_id=f.rule_id, title=f.title, severity=f.severity, category=f.category,
                confidence=f.confidence, message=f.message, line=f.line, end_line=f.end_line, column=f.column,
                snippet=f.snippet, symbol=f.symbol, cwe=f.cwe, fingerprint=f.fingerprint, lifecycle=f.lifecycle,
                in_changed_code=f.in_changed_code, data=f.data,
            )
        )
    if previous is not None:
        _carry_triage(db, previous, review)
    db.add(review)
    db.commit()
    db.refresh(review)
    return review


def _finding_key(f: Finding) -> str:
    return f.fingerprint or f"{f.rule_id}|{f.file_path}|{(f.snippet or '').strip()}"


def _carry_triage(db: Session, previous: Review, review: Review) -> None:
    """A finding acknowledged or dismissed in the previous run keeps that decision when it shows up again."""
    decided = {
        _finding_key(f): (f.triage, f.triage_note)
        for f in db.scalars(select(Finding).where(Finding.review_id == previous.id, Finding.triage != "open"))
    }
    for f in review.findings:
        hit = decided.get(_finding_key(f))
        if hit:
            f.triage, f.triage_note = hit


def compare_runs(db: Session, review: Review) -> RunComparison | None:
    if review.previous_id is None:
        return None
    previous = db.get(Review, review.previous_id)
    if previous is None:
        return None

    def introduced(r: Review) -> dict[str, Finding]:
        rows = db.scalars(select(Finding).where(Finding.review_id == r.id, Finding.lifecycle == "introduced")
                          .order_by(Finding.position))
        return {_finding_key(f): f for f in rows}

    before, after = introduced(previous), introduced(review)
    fixed = [f for k, f in before.items() if k not in after]
    new = [f for k, f in after.items() if k not in before]
    item = lambda f: RunFinding(rule_id=f.rule_id, title=f.title, severity=f.severity, file=f.file_path, line=f.line)  # noqa: E731
    by_sev = lambda f: -SEVERITY_ORDER.get(f.severity, 0)  # noqa: E731
    return RunComparison(
        previous_id=previous.id, previous_title=previous.title, previous_created_at=previous.created_at,
        previous_risk_score=previous.risk_score, previous_risk_level=previous.risk_level,
        fixed=len(fixed), new=len(new), still=len(after) - len(new),
        fixed_items=[item(f) for f in sorted(fixed, key=by_sev)[:10]],
        new_items=[item(f) for f in sorted(new, key=by_sev)[:10]],
    )


def review_inputs(db: Session, review: Review) -> list[dict[str, Any]]:
    rows = db.execute(
        select(ReviewFile.path, ReviewFile.before_content, ReviewFile.after_content)
        .where(ReviewFile.review_id == review.id).order_by(ReviewFile.position)
    ).all()
    return [{"path": p, "before": b, "after": a} for p, b, a in rows]


# ---------------------------------------------------------------------------- read


def get_review_or_404(db: Session, review_id: uuid.UUID) -> Review:
    review = db.get(Review, review_id)
    if review is None:
        raise HTTPException(404, "Review not found.")
    return review


def file_summaries(db: Session, review: Review) -> list[FileSummary]:
    rows = db.execute(
        select(ReviewFile.id, ReviewFile.path, ReviewFile.change_type, ReviewFile.lines_added, ReviewFile.lines_removed, ReviewFile.symbols)
        .where(ReviewFile.review_id == review.id)
        .order_by(ReviewFile.position)
    ).all()
    by_file: dict[str, list[str]] = defaultdict(list)
    for path, sev in db.execute(
        select(Finding.file_path, Finding.severity).where(Finding.review_id == review.id, Finding.lifecycle == "introduced")
    ).all():
        by_file[path].append(sev)
    out: list[FileSummary] = []
    for fid, path, ctype, la, lr, symbols in rows:
        symbols = symbols or {}
        changes = [c for c in symbols.get("changes", []) if c["status"] != "unchanged" and (c.get("semantic", True) or c["status"] != "modified")]
        sevs = by_file.get(path, [])
        out.append(
            FileSummary(
                id=fid, path=path, change_type=ctype, lines_added=la, lines_removed=lr, symbols_changed=len(changes),
                findings_introduced=len(sevs),
                max_severity=max(sevs, key=lambda s: SEVERITY_ORDER[s]) if sevs else None,
                has_syntax_error=bool(symbols.get("syntax_error_after")),
            )
        )
    return out


def to_detail(db: Session, review: Review) -> ReviewDetail:
    a = review.analysis or {}
    base = {c: getattr(review, c) for c in (
        "id", "title", "description", "status", "decision", "risk_score", "risk_level", "recommendation", "max_severity",
        "files_total", "files_changed", "lines_added", "lines_removed", "symbols_changed", "impacted_count",
        "broken_count", "findings_introduced", "findings_existing", "findings_resolved", "created_at", "updated_at",
        "decision_note", "decided_at", "source", "previous_id",
    )}
    return ReviewDetail(
        **base,
        metrics=AnalysisMetrics.model_validate(a.get("metrics", {})),
        risk=RiskAssessment.model_validate(a["risk"]),
        impact=_with_arabic(ImpactReport.model_validate(a.get("impact", {}))),
        focus=[FocusItem.model_validate(f) for f in a.get("focus", [])],
        files=file_summaries(db, review),
        engine_version=a.get("engine_version", ""),
        comparison=compare_runs(db, review),
    )


def _with_arabic(impact: ImpactReport) -> ImpactReport:
    for b in impact.broken:
        b.detail_ar = b.detail_ar or to_arabic(b.detail)
    return impact


def apply_decision(review: Review, decision: str | None, note: str | None, note_given: bool) -> None:
    if decision is not None:
        review.decision = decision
        review.decided_at = datetime.now(timezone.utc) if decision != "none" else None
    if note_given:
        review.decision_note = note or None


# ----------------------------------------------------------------------------- AI


def build_ai_context(db: Session, review: Review, settings: Settings) -> dict[str, Any]:
    files = db.execute(select(ReviewFile).where(ReviewFile.review_id == review.id).order_by(ReviewFile.position)).scalars().all()
    findings = db.execute(select(Finding).where(Finding.review_id == review.id).order_by(Finding.position)).scalars().all()
    return build_context(
        title=review.title,
        analysis=review.analysis or {},
        findings=[
            {
                "rule_id": f.rule_id, "title": f.title, "severity": f.severity, "confidence": f.confidence,
                "file_path": f.file_path, "line": f.line, "symbol": f.symbol, "message": f.message,
                "snippet": f.snippet, "lifecycle": f.lifecycle,
            }
            for f in findings
        ],
        files=[
            {
                "path": f.path, "change_type": f.change_type, "lines_added": f.lines_added, "lines_removed": f.lines_removed,
                "symbols": f.symbols, "before": f.before_content, "after": f.after_content,
            }
            for f in files
        ],
        send_code=settings.ai_send_code,
    )


def lightweight_files(db: Session, review_id: uuid.UUID) -> list[ReviewFile]:
    """Files without their (potentially large) text columns."""
    return list(
        db.execute(
            select(ReviewFile)
            .where(ReviewFile.review_id == review_id)
            .options(defer(ReviewFile.before_content), defer(ReviewFile.after_content), defer(ReviewFile.diff))
            .order_by(ReviewFile.position)
        ).scalars()
    )
