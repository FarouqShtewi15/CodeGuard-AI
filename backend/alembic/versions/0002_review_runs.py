"""review source and previous run

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-05 22:30:00
"""
from __future__ import annotations

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("reviews", sa.Column("source", postgresql.JSONB(astext_type=sa.Text()), nullable=True))
    op.add_column("reviews", sa.Column("previous_id", sa.UUID(), nullable=True))
    op.create_foreign_key("fk_reviews_previous_id", "reviews", "reviews", ["previous_id"], ["id"], ondelete="SET NULL")
    op.create_index("ix_reviews_previous_id", "reviews", ["previous_id"])


def downgrade() -> None:
    op.drop_index("ix_reviews_previous_id", table_name="reviews")
    op.drop_constraint("fk_reviews_previous_id", "reviews", type_="foreignkey")
    op.drop_column("reviews", "previous_id")
    op.drop_column("reviews", "source")
