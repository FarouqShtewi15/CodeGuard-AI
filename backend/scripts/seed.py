"""Load the demo scenarios as ready-made reviews (handy for a first look or a presentation).

    python scripts/seed.py            # add any scenario that is not in the database yet
    python scripts/seed.py --reset    # delete every review first
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy import delete, select  # noqa: E402

from app.analysis.samples import SAMPLES  # noqa: E402
from app.config import get_settings  # noqa: E402
from app.database import get_session_factory, run_migrations  # noqa: E402
from app.models import Review  # noqa: E402
from app.schemas import FileIn, ReviewCreate  # noqa: E402
from app.services.review_service import create_review  # noqa: E402


def main(reset: bool) -> None:
    settings = get_settings()
    run_migrations()
    with get_session_factory()() as db:
        if reset:
            db.execute(delete(Review))
            db.commit()
            print("Deleted all reviews.")
        existing = set(db.scalars(select(Review.title)).all())
        for s in SAMPLES:
            if s["title"] in existing:
                print(f"= {s['title']} (already there)")
                continue
            review = create_review(
                db,
                ReviewCreate(title=s["title"], files=[FileIn(**f) for f in s["files"]]),
                settings,
            )
            print(f"+ {review.title}: risk {review.risk_score} ({review.risk_level})")


if __name__ == "__main__":
    main("--reset" in sys.argv)
