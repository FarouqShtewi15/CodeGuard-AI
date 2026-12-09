from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class ExplanationRisk(BaseModel):
    title: str
    detail: str
    severity: Literal["critical", "high", "medium", "low", "info"] = "medium"
    location: str = ""


class ExplanationContent(BaseModel):
    headline: str
    summary: str
    what_changed: list[str] = Field(default_factory=list)
    risks: list[ExplanationRisk] = Field(default_factory=list)
    review_checklist: list[str] = Field(default_factory=list)
    suggested_tests: list[str] = Field(default_factory=list)
    recommendation: Literal["approve", "review", "careful_review", "block"] = "review"
    confidence_note: str = ""


# JSON schema handed to the model (structured outputs). Kept hand-written: strict mode needs
# `additionalProperties: false` and every property listed in `required`.
EXPLANATION_JSON_SCHEMA: dict = {
    "type": "object",
    "properties": {
        "headline": {"type": "string"},
        "summary": {"type": "string"},
        "what_changed": {"type": "array", "items": {"type": "string"}},
        "risks": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "detail": {"type": "string"},
                    "severity": {"type": "string", "enum": ["critical", "high", "medium", "low", "info"]},
                    "location": {"type": "string"},
                },
                "required": ["title", "detail", "severity", "location"],
                "additionalProperties": False,
            },
        },
        "review_checklist": {"type": "array", "items": {"type": "string"}},
        "suggested_tests": {"type": "array", "items": {"type": "string"}},
        "recommendation": {"type": "string", "enum": ["approve", "review", "careful_review", "block"]},
        "confidence_note": {"type": "string"},
    },
    "required": [
        "headline", "summary", "what_changed", "risks", "review_checklist", "suggested_tests",
        "recommendation", "confidence_note",
    ],
    "additionalProperties": False,
}
