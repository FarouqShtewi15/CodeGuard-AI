"""Test configuration.

Engine tests need nothing. API tests need a real PostgreSQL: set TEST_DATABASE_URL, or let the suite start
the local dev server (scripts/dev_db.py) and use a throw-away ``codeguard_test`` database on it.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

BACKEND = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BACKEND))

# Hermetic: never talk to a real LLM from tests, whatever the developer's .env says.
os.environ["ANTHROPIC_API_KEY"] = ""
os.environ["GEMINI_API_KEY"] = ""
os.environ["OPENAI_API_KEY"] = ""
os.environ["AI_PROVIDER"] = "offline"
os.environ["ENVIRONMENT"] = "test"


def _database_url() -> str | None:
    url = os.environ.get("TEST_DATABASE_URL")
    if url:
        return url
    try:
        from scripts import dev_db

        dev_db.start()
        dev_db.ensure_database("codeguard_test", recreate=True)
        return dev_db.app_url("codeguard_test")
    except Exception as exc:  # noqa: BLE001
        print(f"[tests] PostgreSQL unavailable: {exc}")
        return None


@pytest.fixture(scope="session")
def database_url() -> str:
    url = _database_url()
    if not url:
        pytest.skip("PostgreSQL is not available (set TEST_DATABASE_URL or run scripts/dev_db.py start)")
    return url


@pytest.fixture(scope="session")
def app(database_url: str):
    os.environ["DATABASE_URL"] = database_url
    from app.config import get_settings
    from app.database import reset_engine

    get_settings.cache_clear()
    reset_engine()
    from app.main import create_app

    return create_app()


@pytest.fixture(scope="session")
def client(app):
    from fastapi.testclient import TestClient

    with TestClient(app) as c:  # runs the lifespan => applies the Alembic migrations
        yield c


@pytest.fixture(autouse=True)
def _clean_tables(request):
    if "client" not in request.fixturenames:
        yield
        return
    from sqlalchemy import text

    from app.database import get_engine

    with get_engine().begin() as conn:
        conn.execute(text("TRUNCATE ai_explanations, findings, review_files, reviews, app_settings CASCADE"))
    yield
