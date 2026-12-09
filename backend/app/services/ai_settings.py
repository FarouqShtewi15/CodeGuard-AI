"""AI provider and keys chosen in the app's Settings page.

Values saved here override the ones from ``.env``; clearing a value falls back to ``.env`` again. Keys never leave
the server: the API only reports whether one is set, where it comes from and its last four characters.
"""
from __future__ import annotations

import time
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from ..ai.base import ProviderError
from ..ai.service import build_explainer
from ..config import Settings
from ..models import AppSetting

PROVIDERS = ("gemini", "openai", "anthropic")
CHOICES = ("auto", *PROVIDERS, "offline")
_KEY = {p: f"{p}_api_key" for p in PROVIDERS}
_MODEL = {p: f"{p}_model" for p in PROVIDERS}
STORED = {"ai_provider", *_KEY.values(), *_MODEL.values()}


def stored(db: Session) -> dict[str, str]:
    return {s.key: s.value for s in db.scalars(select(AppSetting).where(AppSetting.key.in_(STORED)))}


def effective_settings(db: Session, base: Settings) -> Settings:
    """``base`` (from .env) with the values saved in the app laid over it."""
    update: dict[str, Any] = {k: v for k, v in stored(db).items() if v}
    if update.get("ai_provider") not in CHOICES:
        update.pop("ai_provider", None)
    return base.model_copy(update=update) if update else base


def _hint(key: str | None) -> str | None:
    return f"…{key[-4:]}" if key and len(key) >= 8 else ("…" if key else None)


def describe(db: Session, base: Settings) -> dict[str, Any]:
    saved = stored(db)
    eff = effective_settings(db, base)
    providers = {}
    for p in PROVIDERS:
        app_key, env_key = saved.get(_KEY[p]), getattr(base, _KEY[p])
        providers[p] = {
            "key_set": bool(app_key or env_key),
            "key_source": "app" if app_key else ("env" if env_key else None),
            "key_hint": _hint(app_key or env_key),
            "model": getattr(eff, _MODEL[p]),
            "default_model": getattr(base, _MODEL[p]),
        }
    return {
        "provider": eff.ai_provider,
        "active": eff.active_ai_provider,
        "editable": base.ai_settings_editable,
        "providers": providers,
    }


def _put(db: Session, key: str, value: str | None) -> None:
    row = db.get(AppSetting, key)
    if not value:
        if row is not None:
            db.delete(row)
        return
    if row is None:
        db.add(AppSetting(key=key, value=value))
    else:
        row.value = value


def save(db: Session, provider: str | None, keys: dict[str, str | None], models: dict[str, str | None]) -> None:
    """Only the fields present are changed. An empty key or model removes the saved value (back to .env)."""
    if provider is not None:
        _put(db, "ai_provider", provider)
    for p, v in keys.items():
        _put(db, _KEY[p], (v or "").strip() or None)
    for p, v in models.items():
        _put(db, _MODEL[p], (v or "").strip() or None)
    db.commit()


def test_provider(db: Session, base: Settings, provider: str, key: str | None, model: str | None) -> dict[str, Any]:
    """Send one tiny request with the given (or saved) key and model, and say whether it worked."""
    eff = effective_settings(db, base)
    update: dict[str, Any] = {}
    if key and key.strip():
        update[_KEY[provider]] = key.strip()
    if model and model.strip():
        update[_MODEL[provider]] = model.strip()
    cfg = eff.model_copy(update=update) if update else eff
    if not getattr(cfg, _KEY[provider]):
        return {"ok": False, "message": "No API key is set for this provider.", "model": getattr(cfg, _MODEL[provider]), "latency_ms": 0}
    started = time.perf_counter()
    try:
        answered = build_explainer(cfg, provider).ping()
    except ProviderError as e:
        return {"ok": False, "message": str(e), "model": getattr(cfg, _MODEL[provider]), "latency_ms": int((time.perf_counter() - started) * 1000)}
    except Exception as e:  # noqa: BLE001 - an SDK surprise must not become a 500
        return {"ok": False, "message": f"The request failed ({type(e).__name__}).", "model": getattr(cfg, _MODEL[provider]), "latency_ms": int((time.perf_counter() - started) * 1000)}
    return {"ok": True, "message": "", "model": answered, "latency_ms": int((time.perf_counter() - started) * 1000)}
