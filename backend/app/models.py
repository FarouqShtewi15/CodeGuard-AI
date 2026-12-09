from __future__ import annotations

import uuid
from datetime import datetime, timezone
from typing import Any

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .database import Base


def _now() -> datetime:
    return datetime.now(timezone.utc)


class Review(Base):
    """One comparison of a "before" and an "after" version of a code base."""

    __tablename__ = "reviews"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    title: Mapped[str] = mapped_column(String(200))
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="completed")
    error: Mapped[str | None] = mapped_column(Text, nullable=True)

    # developer decision
    decision: Mapped[str] = mapped_column(String(24), default="none")  # none | approved | changes_requested
    decision_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # headline numbers (denormalised for fast list / dashboard queries)
    risk_score: Mapped[int] = mapped_column(Integer, default=0)
    risk_level: Mapped[str] = mapped_column(String(10), default="low")
    recommendation: Mapped[str] = mapped_column(String(20), default="approve")
    max_severity: Mapped[str | None] = mapped_column(String(10), nullable=True)
    files_total: Mapped[int] = mapped_column(Integer, default=0)
    files_changed: Mapped[int] = mapped_column(Integer, default=0)
    lines_added: Mapped[int] = mapped_column(Integer, default=0)
    lines_removed: Mapped[int] = mapped_column(Integer, default=0)
    symbols_changed: Mapped[int] = mapped_column(Integer, default=0)
    impacted_count: Mapped[int] = mapped_column(Integer, default=0)
    broken_count: Mapped[int] = mapped_column(Integer, default=0)
    findings_introduced: Mapped[int] = mapped_column(Integer, default=0)
    findings_existing: Mapped[int] = mapped_column(Integer, default=0)
    findings_resolved: Mapped[int] = mapped_column(Integer, default=0)

    # everything the engine computed that is not a table of its own: metrics, risk, impact, graph, focus
    analysis: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)

    # where the inputs came from ({"kind": "git", "path", "base", "head"} for Git imports; null for pasted code)
    source: Mapped[dict[str, Any] | None] = mapped_column(JSONB, nullable=True)
    # the earlier run of the same change this review was re-run from (for "compared with the last run")
    previous_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("reviews.id", ondelete="SET NULL"), nullable=True, index=True
    )

    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=_now, onupdate=_now, server_default=func.now()
    )

    files: Mapped[list["ReviewFile"]] = relationship(
        back_populates="review", cascade="all, delete-orphan", order_by="ReviewFile.position"
    )
    findings: Mapped[list["Finding"]] = relationship(
        back_populates="review", cascade="all, delete-orphan", order_by="Finding.position"
    )
    explanations: Mapped[list["AIExplanation"]] = relationship(back_populates="review", cascade="all, delete-orphan")

    __table_args__ = (
        Index("ix_reviews_created_at", "created_at"),
        Index("ix_reviews_risk", "risk_level", "risk_score"),
    )


class ReviewFile(Base):
    __tablename__ = "review_files"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    review_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("reviews.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer, default=0)
    path: Mapped[str] = mapped_column(String(500))
    change_type: Mapped[str] = mapped_column(String(12))  # added | deleted | modified | unchanged
    before_content: Mapped[str | None] = mapped_column(Text, nullable=True)
    after_content: Mapped[str | None] = mapped_column(Text, nullable=True)
    lines_added: Mapped[int] = mapped_column(Integer, default=0)
    lines_removed: Mapped[int] = mapped_column(Integer, default=0)
    diff: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    symbols: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)

    review: Mapped[Review] = relationship(back_populates="files")

    __table_args__ = (UniqueConstraint("review_id", "path", name="uq_review_file_path"),)


class Finding(Base):
    __tablename__ = "findings"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    review_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("reviews.id", ondelete="CASCADE"), index=True)
    position: Mapped[int] = mapped_column(Integer, default=0)
    file_path: Mapped[str] = mapped_column(String(500))
    rule_id: Mapped[str] = mapped_column(String(20), index=True)
    title: Mapped[str] = mapped_column(String(200))
    severity: Mapped[str] = mapped_column(String(10))
    category: Mapped[str] = mapped_column(String(12))
    confidence: Mapped[str] = mapped_column(String(8), default="high")
    message: Mapped[str] = mapped_column(Text)
    line: Mapped[int] = mapped_column(Integer, default=1)
    end_line: Mapped[int | None] = mapped_column(Integer, nullable=True)
    column: Mapped[int | None] = mapped_column(Integer, nullable=True)
    snippet: Mapped[str | None] = mapped_column(Text, nullable=True)
    symbol: Mapped[str | None] = mapped_column(String(500), nullable=True)
    cwe: Mapped[str | None] = mapped_column(String(20), nullable=True)
    fingerprint: Mapped[str] = mapped_column(String(40), default="")
    lifecycle: Mapped[str] = mapped_column(String(12), default="introduced")  # introduced | existing | resolved
    in_changed_code: Mapped[bool] = mapped_column(Boolean, default=False)
    data: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)

    # triage state set by the developer
    triage: Mapped[str] = mapped_column(String(16), default="open")  # open | acknowledged | dismissed
    triage_note: Mapped[str | None] = mapped_column(Text, nullable=True)

    review: Mapped[Review] = relationship(back_populates="findings")

    __table_args__ = (Index("ix_findings_review_sev", "review_id", "severity"),)


class AIExplanation(Base):
    __tablename__ = "ai_explanations"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    review_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("reviews.id", ondelete="CASCADE"), index=True)
    language: Mapped[str] = mapped_column(String(5))
    provider: Mapped[str] = mapped_column(String(20))  # gemini | openai | anthropic | offline
    model: Mapped[str] = mapped_column(String(80))
    content: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    note: Mapped[str | None] = mapped_column(Text, nullable=True)  # e.g. why the offline fallback was used
    input_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    output_tokens: Mapped[int | None] = mapped_column(Integer, nullable=True)
    latency_ms: Mapped[int | None] = mapped_column(Integer, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=_now, server_default=func.now())

    review: Mapped[Review] = relationship(back_populates="explanations")

    __table_args__ = (UniqueConstraint("review_id", "language", name="uq_explanation_review_lang"),)


class AppSetting(Base):
    """Settings changed from the app (AI provider, keys, models). They override the values from ``.env``."""

    __tablename__ = "app_settings"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    value: Mapped[str] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now())
