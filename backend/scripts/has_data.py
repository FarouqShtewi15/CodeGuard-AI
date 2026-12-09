"""Prints True when the database already contains reviews (used by start.ps1 to decide on seeding)."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sqlalchemy import text  # noqa: E402

from app.database import get_engine  # noqa: E402

try:
    with get_engine().connect() as c:
        print(bool(c.execute(text("select to_regclass('reviews') is not null and (select count(*) from reviews) > 0")).scalar()))
except Exception:
    print(False)
