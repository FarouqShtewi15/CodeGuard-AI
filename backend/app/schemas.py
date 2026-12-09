"""Request / response models of the HTTP API."""
from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from .ai.schemas import ExplanationContent
from .analysis.messages_ar import to_arabic
from .analysis.types import (
    AnalysisMetrics,
    FileDiff,
    FileSymbols,
    FocusItem,
    Graph,
    ImpactReport,
    RiskAssessment,
)

Language = Literal["en", "ar"]


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --------------------------------------------------------------------------- input


class FileIn(BaseModel):
    path: str = Field(min_length=1, max_length=500)
    before: str | None = None
    after: str | None = None

    @field_validator("path")
    @classmethod
    def _clean_path(cls, v: str) -> str:
        v = v.strip().replace("\\", "/")
        if ".." in v.split("/"):
            raise ValueError("path must not contain '..'")
        return v


class ReviewCreate(BaseModel):
    title: str | None = Field(default=None, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    files: list[FileIn] = Field(min_length=1)
    # set when this is a re-run of an earlier review: findings are compared with it and triage is carried over
    previous_id: uuid.UUID | None = None


class ReviewPatch(BaseModel):
    title: str | None = Field(default=None, min_length=1, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    decision: Literal["none", "approved", "changes_requested"] | None = None
    decision_note: str | None = Field(default=None, max_length=4000)


class FindingPatch(BaseModel):
    triage: Literal["open", "acknowledged", "dismissed"] | None = None
    triage_note: str | None = Field(default=None, max_length=2000)


class ExplainRequest(BaseModel):
    language: Language = "en"
    regenerate: bool = False


# -------------------------------------------------------------------------- output


class ReviewSummary(ORMModel):
    id: uuid.UUID
    title: str
    description: str | None
    status: str
    decision: str
    risk_score: int
    risk_level: str
    recommendation: str
    max_severity: str | None
    files_total: int
    files_changed: int
    lines_added: int
    lines_removed: int
    symbols_changed: int
    impacted_count: int
    broken_count: int
    findings_introduced: int
    findings_existing: int
    findings_resolved: int
    created_at: datetime
    updated_at: datetime


class ReviewList(BaseModel):
    items: list[ReviewSummary]
    total: int
    limit: int
    offset: int


class FileSummary(BaseModel):
    id: uuid.UUID
    path: str
    change_type: str
    lines_added: int
    lines_removed: int
    symbols_changed: int
    findings_introduced: int
    max_severity: str | None = None
    has_syntax_error: bool = False


class RunFinding(BaseModel):
    rule_id: str
    title: str
    severity: str
    file: str
    line: int


class RunComparison(BaseModel):
    """How this run differs from the run it was re-run from (by the findings each one introduced)."""

    previous_id: uuid.UUID
    previous_title: str
    previous_created_at: datetime
    previous_risk_score: int
    previous_risk_level: str
    fixed: int
    new: int
    still: int
    fixed_items: list[RunFinding] = []
    new_items: list[RunFinding] = []


class ReviewDetail(ReviewSummary):
    decision_note: str | None
    decided_at: datetime | None
    source: dict[str, Any] | None = None
    previous_id: uuid.UUID | None = None
    comparison: RunComparison | None = None
    metrics: AnalysisMetrics
    risk: RiskAssessment
    impact: ImpactReport
    focus: list[FocusItem]
    files: list[FileSummary]
    engine_version: str


class FileDetail(BaseModel):
    id: uuid.UUID
    path: str
    change_type: str
    before: str | None
    after: str | None
    lines_added: int
    lines_removed: int
    diff: FileDiff
    symbols: FileSymbols


class FindingOut(ORMModel):
    id: uuid.UUID
    rule_id: str
    title: str
    severity: str
    category: str
    confidence: str
    message: str
    file_path: str
    line: int
    end_line: int | None
    column: int | None
    snippet: str | None
    symbol: str | None
    cwe: str | None
    lifecycle: str
    in_changed_code: bool
    triage: str
    triage_note: str | None
    data: dict[str, Any]
    message_ar: str | None = None  # Arabic version of `message` (computed, not stored)

    @model_validator(mode="after")
    def _arabic(self) -> "FindingOut":
        if self.message_ar is None:
            self.message_ar = to_arabic(self.message)
        return self


class FindingList(BaseModel):
    items: list[FindingOut]
    total: int
    counts: dict[str, dict[str, int]]  # {"severity": {...}, "lifecycle": {...}, "category": {...}, "triage": {...}}


class ExplanationOut(BaseModel):
    review_id: uuid.UUID
    language: str
    provider: str
    model: str
    note: str | None
    content: ExplanationContent
    latency_ms: int | None
    input_tokens: int | None
    output_tokens: int | None
    created_at: datetime


class RuleOut(BaseModel):
    id: str
    title: str
    severity: str
    category: str
    cwe: str | None
    description: str
    remediation: str
    title_ar: str
    description_ar: str
    remediation_ar: str
    example_bad: str
    example_good: str
    tags: list[str]


class SampleSummary(BaseModel):
    id: str
    title: str
    title_ar: str
    description: str
    description_ar: str
    tags: list[str]
    files_count: int


class SampleDetail(SampleSummary):
    files: list[FileIn]


class StatsOut(BaseModel):
    total_reviews: int
    avg_risk: float
    reviews_by_level: dict[str, int]
    findings_by_severity: dict[str, int]
    top_rules: list[dict[str, Any]]
    trend: list[dict[str, Any]]
    totals: dict[str, int]
    recent: list[ReviewSummary]
    decisions: dict[str, int]


class AIConfig(BaseModel):
    provider: str
    model: str
    configured: bool
    sends_code: bool


class ConfigOut(BaseModel):
    app_name: str
    version: str
    ai: AIConfig
    limits: dict[str, int]
    languages: list[str]
    git_import: bool = False
    git_remote: bool = False


# ----------------------------------------------------------------------------- AI settings
AIProviderName = Literal["gemini", "openai", "anthropic"]
_KEY_FIELD = Field(default=None, max_length=400)
_MODEL_FIELD = Field(default=None, max_length=120, pattern=r"^[A-Za-z0-9._:/@-]*$")


class AIProviderSettings(BaseModel):
    key_set: bool
    key_source: Literal["app", "env"] | None
    key_hint: str | None
    model: str
    default_model: str


class AISettingsOut(BaseModel):
    provider: Literal["auto", "gemini", "openai", "anthropic", "offline"]
    active: Literal["gemini", "openai", "anthropic", "offline"]
    editable: bool
    providers: dict[str, AIProviderSettings]


class AIProviderUpdate(BaseModel):
    """Leave a field out to keep it; send an empty string to remove the saved value."""
    api_key: str | None = _KEY_FIELD
    model: str | None = _MODEL_FIELD


class AISettingsIn(BaseModel):
    provider: Literal["auto", "gemini", "openai", "anthropic", "offline"] | None = None
    gemini: AIProviderUpdate | None = None
    openai: AIProviderUpdate | None = None
    anthropic: AIProviderUpdate | None = None


class AITestIn(BaseModel):
    provider: AIProviderName
    api_key: str | None = _KEY_FIELD
    model: str | None = _MODEL_FIELD


class AITestOut(BaseModel):
    ok: bool
    message: str
    model: str
    latency_ms: int
