"""The app's Settings page: which AI writes the explanations, and the keys it uses."""
from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session

from ..config import Settings, get_settings
from ..database import get_db
from ..schemas import AISettingsIn, AISettingsOut, AITestIn, AITestOut
from ..services import ai_settings

router = APIRouter(prefix="/settings", tags=["settings"])

DB = Annotated[Session, Depends(get_db)]
Cfg = Annotated[Settings, Depends(get_settings)]


@router.get("/ai", response_model=AISettingsOut)
def read_ai_settings(db: DB, settings: Cfg) -> AISettingsOut:
    return AISettingsOut(**ai_settings.describe(db, settings))


@router.put("/ai", response_model=AISettingsOut)
def update_ai_settings(payload: AISettingsIn, db: DB, settings: Cfg) -> AISettingsOut:
    if not settings.ai_settings_editable:
        raise HTTPException(403, "AI settings can only be changed in the server configuration (.env).")
    keys: dict[str, str | None] = {}
    models: dict[str, str | None] = {}
    for p in ai_settings.PROVIDERS:
        upd = getattr(payload, p)
        if upd is None:
            continue
        fields = upd.model_fields_set
        if "api_key" in fields:
            keys[p] = upd.api_key
        if "model" in fields:
            models[p] = upd.model
    ai_settings.save(db, payload.provider, keys, models)
    return AISettingsOut(**ai_settings.describe(db, settings))


@router.post("/ai/test", response_model=AITestOut)
def test_ai_settings(payload: AITestIn, db: DB, settings: Cfg) -> AITestOut:
    if not settings.ai_settings_editable:
        raise HTTPException(403, "AI settings can only be changed in the server configuration (.env).")
    return AITestOut(**ai_settings.test_provider(db, settings, payload.provider, payload.api_key, payload.model))
