"""Git import: read two points of a local repository's history and analyse the difference."""
from __future__ import annotations

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..config import Settings, get_settings
from ..database import get_db
from ..schemas import FileIn, ReviewCreate, ReviewDetail
from ..services import git_import as gi
from ..services import review_service as svc

router = APIRouter(prefix="/git", tags=["git"])

DB = Annotated[Session, Depends(get_db)]
Cfg = Annotated[Settings, Depends(get_settings)]


class RepoIn(BaseModel):
    path: str = Field(min_length=1, max_length=1000)


class RangeIn(RepoIn):
    base: str = Field(min_length=1, max_length=200)
    head: str = Field(min_length=1, max_length=200)


class GitReviewIn(RangeIn):
    title: str | None = Field(default=None, max_length=200)
    description: str | None = Field(default=None, max_length=4000)
    previous_id: uuid.UUID | None = None


class BrowseIn(BaseModel):
    path: str | None = Field(default=None, max_length=1000)


def _enabled(settings: Settings, source: str | None = None) -> None:
    """Local folders and remote URLs have separate switches (Docker can't see local folders but can clone)."""
    if source is not None and gi.is_remote(source):
        if not settings.git_remote_enabled:
            raise HTTPException(403, "Reviewing repositories by URL is turned off on this server (GIT_REMOTE_ENABLED=false).")
    elif not settings.git_import_enabled:
        raise HTTPException(403, "Git import is turned off on this server (GIT_IMPORT_ENABLED=false).")


class GitHTTPError(HTTPException):
    def __init__(self, err: gi.GitError):
        super().__init__(err.status, err.message)
        self.code = err.code
        self.params = err.params


async def git_error_handler(_request: Request, exc: GitHTTPError) -> JSONResponse:
    """``detail`` stays a readable English sentence; ``code`` + ``params`` let the UI translate it."""
    return JSONResponse({"detail": exc.detail, "code": exc.code, "params": exc.params}, status_code=exc.status_code)


def _call(fn, *args):  # noqa: ANN001, ANN202
    try:
        return fn(*args)
    except gi.GitError as e:
        raise GitHTTPError(e) from e


@router.post("/inspect")
def inspect_repo(body: RepoIn, settings: Cfg) -> dict:
    _enabled(settings, body.path)
    return _call(gi.inspect, body.path, settings)


@router.post("/browse")
def browse(body: BrowseIn, settings: Cfg) -> dict:
    """List the folders of a directory on the API's machine (for the folder picker)."""
    _enabled(settings)
    return _call(gi.browse, body.path)


@router.post("/preview")
def preview(body: RangeIn, settings: Cfg) -> dict:
    _enabled(settings, body.path)
    col: gi.Collected = _call(gi.collect, body.path, body.base, body.head, settings)
    return {
        "root": col.root,
        "title": col.title,
        "files": [
            {
                "path": f["path"], "role": f["role"], "status": f["status"],
                "lines_before": (f["before"] or "").count("\n"), "lines_after": (f["after"] or "").count("\n"),
            }
            for f in col.files
        ],
        "skipped": col.skipped,
        "counts": {
            "changed": sum(1 for f in col.files if f["role"] == "changed"),
            "context": sum(1 for f in col.files if f["role"] == "context"),
            "skipped": len(col.skipped),
        },
    }


@router.post("/review", response_model=ReviewDetail, status_code=201)
def create_from_git(body: GitReviewIn, db: DB, settings: Cfg) -> ReviewDetail:
    _enabled(settings, body.path)
    return _review(db, settings, body.path, body.base, body.head, body.title, body.description, body.previous_id)


@router.post("/rerun/{review_id}", response_model=ReviewDetail, status_code=201)
def rerun(review_id: uuid.UUID, db: DB, settings: Cfg) -> ReviewDetail:
    """Analyse the same Git range again (uncommitted work and branch tips are read afresh) and compare."""
    previous = svc.get_review_or_404(db, review_id)
    src = previous.source or {}
    if src.get("kind") != "git":
        raise GitHTTPError(gi.GitError("Only reviews imported from Git can be re-run here.", code="rerun_manual"))
    _enabled(settings, src["path"])
    return _review(db, settings, src["path"], src["base"], src["head"], previous.title, previous.description, previous.id)


def _review(db: Session, settings: Settings, path: str, base: str, head: str, title: str | None,
            description: str | None, previous_id: uuid.UUID | None) -> ReviewDetail:
    col: gi.Collected = _call(gi.collect, path, base, head, settings)
    payload = ReviewCreate(
        title=(title or "").strip() or col.title,
        description=description,
        files=[FileIn(path=f["path"], before=f["before"], after=f["after"]) for f in col.files],
        previous_id=previous_id,
    )
    source = {"kind": "git", "path": col.root, "base": base.strip(), "head": head.strip()}
    review = svc.create_review(db, payload, settings, source=source)
    return svc.to_detail(db, review)
