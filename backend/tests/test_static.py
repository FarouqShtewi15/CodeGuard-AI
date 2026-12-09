"""The production image serves the built React app from FastAPI (SPA fallback, no path traversal)."""
from __future__ import annotations

import pytest
from fastapi.testclient import TestClient


@pytest.fixture
def spa(tmp_path, monkeypatch):
    dist = tmp_path / "dist"
    (dist / "assets").mkdir(parents=True)
    (dist / "index.html").write_text("<!doctype html><title>CodeGuard</title><div id=root></div>", encoding="utf-8")
    (dist / "assets" / "app.js").write_text("console.log('ok')", encoding="utf-8")
    (dist / "favicon.svg").write_text("<svg/>", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("top secret", encoding="utf-8")

    from app.config import get_settings

    monkeypatch.setenv("STATIC_DIR", str(dist))
    monkeypatch.setenv("AUTO_MIGRATE", "false")
    get_settings.cache_clear()
    from app.main import create_app

    yield TestClient(create_app())  # no `with`: the lifespan (database) is not needed here
    get_settings.cache_clear()


def test_root_and_client_side_routes_return_the_app_shell(spa):
    for path in ("/", "/reviews", "/reviews/3f2c/anything", "/rules"):
        r = spa.get(path)
        assert r.status_code == 200 and "CodeGuard" in r.text and "no-cache" in r.headers["cache-control"]


def test_static_assets_are_served(spa):
    assert spa.get("/assets/app.js").text == "console.log('ok')"
    assert spa.get("/favicon.svg").text == "<svg/>"


def test_unknown_api_paths_are_json_404s_not_the_app(spa):
    r = spa.get("/api/does-not-exist")
    assert r.status_code == 404 and r.json()["detail"]


def test_openapi_docs_still_work(spa):
    assert spa.get("/api/openapi.json").json()["info"]["title"].startswith("CodeGuard")


@pytest.mark.parametrize("evil", ["/../secret.txt", "/..%2fsecret.txt", "/assets/../../secret.txt", "/%2e%2e/secret.txt"])
def test_path_traversal_never_leaks_files(spa, evil):
    r = spa.get(evil)
    assert "top secret" not in r.text


def test_security_headers_and_caching(spa):
    r = spa.get("/")
    assert r.headers["x-content-type-options"] == "nosniff" and r.headers["x-frame-options"] == "DENY"
    assert "immutable" in spa.get("/assets/app.js").headers["cache-control"]
    api = spa.get("/api/health")
    assert api.headers["cache-control"] == "no-store" and api.headers["x-content-type-options"] == "nosniff"
