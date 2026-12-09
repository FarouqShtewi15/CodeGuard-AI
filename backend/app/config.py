from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Annotated, Literal

from pydantic import field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

BACKEND_DIR = Path(__file__).resolve().parent.parent
ROOT_DIR = BACKEND_DIR.parent


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(str(ROOT_DIR / ".env"), str(BACKEND_DIR / ".env")),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "CodeGuard AI"
    app_version: str = "1.0.0"
    environment: Literal["development", "production", "test"] = "development"

    # --- database (PostgreSQL)
    database_url: str = "postgresql+psycopg://codeguard:codeguard@localhost:5432/codeguard"
    auto_migrate: bool = True

    # --- http
    cors_origins: Annotated[list[str], NoDecode] = ["http://localhost:5173", "http://127.0.0.1:5173"]
    static_dir: str | None = None  # built frontend (frontend/dist); served by FastAPI when present

    # --- input limits
    max_files: int = 200
    max_file_bytes: int = 500_000
    max_total_bytes: int = 12_000_000

    # --- Git import (reads repositories on the machine running the API; off in Docker, where it can't see them)
    git_import_enabled: bool = True
    # Reviews of remote repositories / GitHub pull requests by URL (cloned without file contents into a cache,
    # then only the files a review needs are downloaded). Independent of the local-folder switch above.
    git_remote_enabled: bool = True
    git_cache_dir: str = str(ROOT_DIR / ".devdata" / "repos")

    # --- AI explanation (keys can also be entered in the app's Settings page; those take precedence)
    ai_provider: Literal["auto", "gemini", "openai", "anthropic", "offline"] = "auto"
    # Let the Settings page change the provider and store keys. Turn off for a shared deployment.
    ai_settings_editable: bool = True
    anthropic_api_key: str | None = None
    anthropic_model: str = "claude-opus-5-5"
    anthropic_effort: Literal["low", "medium", "high", "xhigh", "max"] = "medium"
    anthropic_max_tokens: int = 4096
    anthropic_use_fallbacks: bool = True
    gemini_api_key: str | None = None
    gemini_model: str = "gemini-3.5-flash-lite"
    # Tried when the primary model is retired / overloaded / rate limited. Empty string disables it.
    gemini_fallback_model: str | None = "gemini-3.5-flash"
    # low | minimal | medium | high — empty string omits the setting (for models that do not support it).
    gemini_thinking_level: str = "low"
    openai_api_key: str | None = None
    openai_model: str = "gpt-6.2-sol"
    # none | low | medium | high … — empty string omits it (for models without reasoning settings).
    openai_reasoning_effort: str = "low"
    ai_timeout_seconds: float = 90.0
    ai_send_code: bool = True  # include short diff excerpts in the prompt (set false for metadata-only)

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, v):  # noqa: ANN001
        if isinstance(v, str):
            v = v.strip()
            if v.startswith("["):
                import json

                return json.loads(v)
            return [o.strip() for o in v.split(",") if o.strip()]
        return v

    @field_validator("anthropic_api_key", "gemini_api_key", "openai_api_key", "gemini_fallback_model", mode="before")
    @classmethod
    def _blank_key_is_none(cls, v):  # noqa: ANN001
        return v or None

    @property
    def sqlalchemy_url(self) -> str:
        url = self.database_url
        for prefix in ("postgresql://", "postgres://"):
            if url.startswith(prefix):
                return "postgresql+psycopg://" + url[len(prefix):]
        return url

    @property
    def active_ai_provider(self) -> Literal["gemini", "openai", "anthropic", "offline"]:
        """Which explainer is used: the chosen one if it has a key; ``auto`` takes the first provider with a key
        (Gemini, OpenAI, Anthropic); with no key anywhere, the built-in offline explainer."""
        keys = {"gemini": self.gemini_api_key, "openai": self.openai_api_key, "anthropic": self.anthropic_api_key}
        p = self.ai_provider
        if p in keys:
            return p if keys[p] else "offline"  # type: ignore[return-value]
        if p == "auto":
            for name, key in keys.items():
                if key:
                    return name  # type: ignore[return-value]
        return "offline"

    @property
    def anthropic_enabled(self) -> bool:
        return self.active_ai_provider == "anthropic"

    @property
    def gemini_enabled(self) -> bool:
        return self.active_ai_provider == "gemini"

    @property
    def openai_enabled(self) -> bool:
        return self.active_ai_provider == "openai"


@lru_cache
def get_settings() -> Settings:
    return Settings()
