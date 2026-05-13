"""Initial baseline schema.

Revision ID: 0001_initial_baseline
Revises:
Create Date: 2026-05-12
"""

from __future__ import annotations

from alembic import op
from sqlmodel import SQLModel

from app import models  # noqa: F401


revision = "0001_initial_baseline"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    SQLModel.metadata.create_all(bind=op.get_bind())


def downgrade() -> None:
    # Baseline migration is intentionally non-destructive for local-first data.
    pass
