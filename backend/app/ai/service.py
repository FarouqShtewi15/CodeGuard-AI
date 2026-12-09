"""Picks the explainer (Gemini, OpenAI, Anthropic or offline) and never lets an AI failure break the review."""
from __future__ import annotations

import logging
import time
from dataclasses import dataclass
from typing import Any, Protocol

from ..config import Settings
from .base import ProviderError, ProviderResult
from .offline import explain_offline
from .schemas import ExplanationContent

log = logging.getLogger("codeguard.ai")

OFFLINE_MODEL = "heuristic-v1"


class Explainer(Protocol):
    def explain(self, ctx: dict[str, Any], language: str) -> ProviderResult: ...


@dataclass
class ExplainResult:
    content: ExplanationContent
    provider: str  # gemini | openai | anthropic | offline
    model: str
    note: str | None
    input_tokens: int | None
    output_tokens: int | None
    latency_ms: int


def provider_status(settings: Settings) -> dict[str, Any]:
    active = settings.active_ai_provider
    if active == "anthropic":
        return {"provider": "anthropic", "model": settings.anthropic_model, "configured": True}
    if active == "gemini":
        return {"provider": "gemini", "model": settings.gemini_model, "configured": True}
    if active == "openai":
        return {"provider": "openai", "model": settings.openai_model, "configured": True}
    return {"provider": "offline", "model": OFFLINE_MODEL, "configured": False}


def build_explainer(settings: Settings, provider: str | None = None) -> Any:
    """The explainer for ``provider`` (default: the active one), or None for the offline explainer."""
    active = provider or settings.active_ai_provider
    if active == "openai":
        from .openai_provider import OpenAIExplainer

        return OpenAIExplainer(settings)
    if active == "anthropic":
        from .anthropic_provider import AnthropicExplainer

        return AnthropicExplainer(settings)
    if active == "gemini":
        from .gemini_provider import GeminiExplainer

        return GeminiExplainer(settings)
    return None


def generate_explanation(
    ctx: dict[str, Any], language: str, settings: Settings, explainer: Explainer | None = None
) -> ExplainResult:
    language = "ar" if language == "ar" else "en"
    note: str | None = None
    active = settings.active_ai_provider
    if active != "offline":
        try:
            exp = explainer or build_explainer(settings)
            assert exp is not None
            res = exp.explain(ctx, language)
            return ExplainResult(res.content, active, res.model, None, res.input_tokens, res.output_tokens, res.latency_ms)
        except ProviderError as e:
            note = f"{e} Showing the offline explanation instead."
            log.warning("%s explainer failed: %s", active, e)
        except Exception as e:  # noqa: BLE001 - never let an unexpected SDK error break the page
            note = "The AI provider failed unexpectedly. Showing the offline explanation instead."
            log.exception("unexpected explainer failure: %s", e)
    started = time.perf_counter()
    content = explain_offline(ctx, language)
    return ExplainResult(
        content, "offline", OFFLINE_MODEL, note, None, None, int((time.perf_counter() - started) * 1000)
    )
