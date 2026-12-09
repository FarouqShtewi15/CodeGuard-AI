"""Shared data types produced by the analysis engine.

Everything here is a plain Pydantic model so the engine output can be
persisted as JSONB and returned from the API without any translation layer.
"""
from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field

Severity = Literal["critical", "high", "medium", "low", "info"]
Category = Literal["security", "bug", "quality", "change"]
Confidence = Literal["high", "medium", "low"]
Lifecycle = Literal["introduced", "existing", "resolved"]
ChangeType = Literal["added", "deleted", "modified", "unchanged"]
RiskLevel = Literal["low", "medium", "high", "critical"]
Recommendation = Literal["approve", "review", "careful_review", "block"]

SEVERITY_ORDER: dict[str, int] = {"critical": 4, "high": 3, "medium": 2, "low": 1, "info": 0}
SEVERITY_WEIGHT: dict[str, float] = {
    "critical": 28.0,
    "high": 16.0,
    "medium": 7.0,
    "low": 2.5,
    "info": 0.5,
}
CONFIDENCE_FACTOR: dict[str, float] = {"high": 1.0, "medium": 0.8, "low": 0.55}


class FileInput(BaseModel):
    """One file as submitted for review. ``None`` means the file does not exist on that side."""

    path: str
    before: str | None = None
    after: str | None = None


# --------------------------------------------------------------------------- diff


class DiffBlock(BaseModel):
    """A contiguous opcode block of a line diff (0-based, half-open line indexes)."""

    op: Literal["equal", "replace", "delete", "insert"]
    a0: int
    a1: int
    b0: int
    b1: int
    # For ``replace`` blocks: per paired line, the changed character ranges on each side.
    inline: list[dict[str, list[list[int]]]] | None = None


class FileDiff(BaseModel):
    blocks: list[DiffBlock] = Field(default_factory=list)
    added: int = 0
    removed: int = 0
    hunks: int = 0
    # 1-based line numbers in the *after* / *before* file that were touched by the change.
    changed_after: list[list[int]] = Field(default_factory=list)  # [[start, end], ...]
    changed_before: list[list[int]] = Field(default_factory=list)


# ------------------------------------------------------------------------ symbols


class ParamInfo(BaseModel):
    name: str
    kind: Literal["posonly", "normal", "vararg", "kwonly", "kwarg"]
    required: bool = False
    annotation: str | None = None
    default: str | None = None


class SymbolChange(BaseModel):
    """How one symbol (function / class / method / variable / module code) changed."""

    id: str
    name: str
    kind: Literal["function", "method", "class", "variable", "module"]
    file: str
    status: Literal["added", "removed", "modified", "renamed", "unchanged"]
    # Fine-grained change kinds for modified symbols.
    changes: list[Literal["signature", "annotations", "body", "decorators", "bases", "value", "docstring", "cosmetic"]] = Field(
        default_factory=list
    )
    line_before: int | None = None
    end_line_before: int | None = None
    line_after: int | None = None
    end_line_after: int | None = None
    signature_before: str | None = None
    signature_after: str | None = None
    renamed_from: str | None = None
    complexity_before: int | None = None
    complexity_after: int | None = None
    loc_before: int | None = None
    loc_after: int | None = None
    # 0..1 — how much of the symbol was rewritten.
    churn: float | None = None
    is_public: bool = True
    # True when the new signature may reject calls that were valid before (removed / reordered / newly required params).
    breaking_signature: bool = False
    # Behavioural capabilities added / removed (network, filesystem, process, ...).
    capabilities_added: list[str] = Field(default_factory=list)
    capabilities_removed: list[str] = Field(default_factory=list)
    semantic: bool = True  # False when the change is cosmetic / docstring-only


class FileSymbols(BaseModel):
    path: str
    module: str
    changes: list[SymbolChange] = Field(default_factory=list)
    imports_added: list[str] = Field(default_factory=list)
    imports_removed: list[str] = Field(default_factory=list)
    syntax_error_before: dict[str, Any] | None = None
    syntax_error_after: dict[str, Any] | None = None


# ------------------------------------------------------------------------ findings


class Finding(BaseModel):
    rule_id: str
    title: str
    severity: Severity
    category: Category
    confidence: Confidence = "high"
    message: str
    file: str
    line: int
    end_line: int | None = None
    column: int | None = None
    snippet: str | None = None
    symbol: str | None = None
    cwe: str | None = None
    fingerprint: str = ""
    lifecycle: Lifecycle = "introduced"
    in_changed_code: bool = False
    data: dict[str, Any] = Field(default_factory=dict)


# ------------------------------------------------------------------------ graph


class GraphNode(BaseModel):
    id: str
    label: str
    kind: Literal["function", "method", "class", "variable", "module"]
    file: str
    line: int | None = None
    # changed: part of the diff; impacted: depends on changed code; dependency: used by changed code
    role: Literal["changed", "impacted", "dependency", "context"]
    status: Literal["added", "removed", "modified", "renamed", "unchanged"] = "unchanged"
    distance: int = 0
    findings: int = 0
    max_severity: Severity | None = None
    public: bool = True


class GraphEdge(BaseModel):
    source: str
    target: str
    kind: Literal["calls", "uses", "instantiates", "inherits", "decorates", "overrides", "imports"]
    confidence: Confidence = "high"
    broken: bool = False
    lines: list[int] = Field(default_factory=list)


class ImpactedSymbol(BaseModel):
    id: str
    name: str
    kind: str
    file: str
    line: int | None = None
    distance: int
    confidence: Confidence
    changed_itself: bool
    caused_by: str  # id of the changed symbol that propagates here
    path: list[str]
    relation: str
    reasons: list[dict[str, Any]] = Field(default_factory=list)


class BrokenReference(BaseModel):
    kind: Literal["signature_mismatch", "removed_symbol"]
    caller: str
    caller_file: str
    line: int
    target: str
    detail: str
    detail_ar: str | None = None  # filled in by the API (analysis/messages_ar.py)


class Graph(BaseModel):
    nodes: list[GraphNode] = Field(default_factory=list)
    edges: list[GraphEdge] = Field(default_factory=list)
    truncated: bool = False
    total_nodes: int = 0


class ImpactReport(BaseModel):
    impacted: list[ImpactedSymbol] = Field(default_factory=list)
    broken: list[BrokenReference] = Field(default_factory=list)
    modules_impacted: list[str] = Field(default_factory=list)
    new_dependencies: list[str] = Field(default_factory=list)
    removed_dependencies: list[str] = Field(default_factory=list)
    capabilities_added: dict[str, list[str]] = Field(default_factory=dict)  # capability -> symbols
    capabilities_removed: dict[str, list[str]] = Field(default_factory=dict)


# -------------------------------------------------------------------- risk / focus


class RiskComponent(BaseModel):
    key: Literal["findings", "breaking", "blast_radius", "capabilities", "size", "resolved"]
    points: float
    detail: dict[str, Any] = Field(default_factory=dict)


class RiskAssessment(BaseModel):
    score: int
    level: RiskLevel
    recommendation: Recommendation
    components: list[RiskComponent] = Field(default_factory=list)
    floor_reason: str | None = None


class FocusItem(BaseModel):
    """A place worth a reviewer's attention, ranked by priority."""

    id: str
    name: str
    kind: str
    file: str
    line: int | None = None
    priority: float
    reasons: list[dict[str, Any]] = Field(default_factory=list)


class AnalysisMetrics(BaseModel):
    files_total: int = 0
    files_changed: int = 0
    files_added: int = 0
    files_deleted: int = 0
    lines_added: int = 0
    lines_removed: int = 0
    symbols_total_before: int = 0
    symbols_total_after: int = 0
    symbols_changed: int = 0
    symbols_added: int = 0
    symbols_removed: int = 0
    symbols_modified: int = 0
    impacted_count: int = 0
    broken_count: int = 0
    findings_introduced: int = 0
    findings_existing: int = 0
    findings_resolved: int = 0
    edges_total: int = 0
    duration_ms: int = 0


class FileResult(BaseModel):
    path: str
    change_type: ChangeType
    diff: FileDiff
    symbols: FileSymbols
    lines_added: int = 0
    lines_removed: int = 0


class AnalysisResult(BaseModel):
    engine_version: str
    metrics: AnalysisMetrics
    files: list[FileResult]
    findings: list[Finding]
    graph: Graph
    impact: ImpactReport
    risk: RiskAssessment
    focus: list[FocusItem]
