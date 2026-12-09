from __future__ import annotations

import logging
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.exc import SQLAlchemyError

from .api import git, meta, reviews, settings as settings_api
from .config import ROOT_DIR, get_settings
from .database import check_database, run_migrations

log = logging.getLogger("codeguard")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")


class ImmutableStaticFiles(StaticFiles):
    """Vite fingerprints every file in /assets, so browsers may cache them forever."""

    def file_response(self, *args, **kwargs):  # type: ignore[no-untyped-def]
        resp = super().file_response(*args, **kwargs)
        resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
        return resp


_SECURITY_HEADERS = {
    "X-Content-Type-Options": "nosniff",
    "X-Frame-Options": "DENY",
    "Referrer-Policy": "strict-origin-when-cross-origin",
    "Permissions-Policy": "camera=(), microphone=(), geolocation=()",
}


def _wait_for_database(attempts: int = 20, delay: float = 1.5) -> bool:
    for i in range(attempts):
        if check_database():
            return True
        log.info("waiting for the database (%d/%d)…", i + 1, attempts)
        time.sleep(delay)
    return False


@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = get_settings()
    if settings.auto_migrate:
        if _wait_for_database():
            run_migrations()
            log.info("database is up to date")
        else:
            log.error("database is unreachable; the API will report 'degraded' until it comes back")
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=f"{settings.app_name} API",
        version=settings.app_version,
        description="Code change review and impact analysis for Python projects.",
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )
    app.add_middleware(GZipMiddleware, minimum_size=1024)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=False,
        allow_methods=["*"],
        allow_headers=["*"],
        expose_headers=["Content-Disposition"],
    )

    @app.middleware("http")
    async def security_headers(request: Request, call_next):  # noqa: ANN202
        response = await call_next(request)
        for k, v in _SECURITY_HEADERS.items():
            response.headers.setdefault(k, v)
        if request.url.path.startswith("/api/") and request.url.path not in ("/api/docs", "/api/openapi.json"):
            response.headers.setdefault("Cache-Control", "no-store")
        return response

    @app.exception_handler(SQLAlchemyError)
    async def db_error(_: Request, exc: SQLAlchemyError) -> JSONResponse:
        log.exception("database error: %s", exc)
        return JSONResponse({"detail": "The database is unavailable or returned an error. Please try again."}, status_code=503)

    @app.exception_handler(RequestValidationError)
    async def validation_error(_: Request, exc: RequestValidationError) -> JSONResponse:
        errors = []
        for e in exc.errors():
            loc = ".".join(str(p) for p in e["loc"] if p != "body")
            errors.append(f"{loc}: {e['msg']}" if loc else e["msg"])
        return JSONResponse({"detail": "; ".join(errors[:5]) or "Invalid request."}, status_code=422)

    app.include_router(meta.router, prefix="/api")
    app.include_router(reviews.router, prefix="/api")
    app.include_router(git.router, prefix="/api")
    app.include_router(settings_api.router, prefix="/api")
    app.add_exception_handler(git.GitHTTPError, git.git_error_handler)  # type: ignore[arg-type]

    _mount_frontend(app)
    return app


def _mount_frontend(app: FastAPI) -> None:
    settings = get_settings()
    dist = Path(settings.static_dir) if settings.static_dir else ROOT_DIR / "frontend" / "dist"
    index = dist / "index.html"
    if not index.is_file():
        return
    assets = dist / "assets"
    if assets.is_dir():
        app.mount("/assets", ImmutableStaticFiles(directory=assets), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    async def spa(path: str):  # noqa: ANN202
        if path.startswith("api/"):
            return JSONResponse({"detail": "Not found."}, status_code=404)
        candidate = (dist / path).resolve()
        if path and candidate.is_file() and dist.resolve() in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(index, headers={"Cache-Control": "no-cache"})


app = create_app()
