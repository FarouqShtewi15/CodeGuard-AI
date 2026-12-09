"""Types shared by every AI provider."""
from __future__ import annotations

from dataclasses import dataclass

from .schemas import ExplanationContent


class ProviderError(RuntimeError):
    """The provider could not produce a valid explanation (the caller falls back to the offline explainer)."""

    def __init__(self, message: str, *, retriable: bool = False):
        super().__init__(message)
        # True when trying another model could help (model retired, overloaded, rate limited, timed out).
        self.retriable = retriable


@dataclass
class ProviderResult:
    content: ExplanationContent
    model: str
    input_tokens: int | None
    output_tokens: int | None
    latency_ms: int
