"""Cancel duplicate Planner blocks belonging to the same lifting workout.

Revision ID: 0049_dedupe_lifting_blocks
Revises: 0048_retire_seed_routines
Create Date: 2026-11-04
"""

from __future__ import annotations

from alembic import op
from sqlmodel import Session


revision = "0049_dedupe_lifting_blocks"
down_revision = "0048_retire_seed_routines"
branch_labels = None
depends_on = None


def upgrade() -> None:
    from app.fitness.scheduling_hooks import deduplicate_lifting_workout_time_blocks

    bind = op.get_bind()
    with Session(bind) as session:
        deduplicate_lifting_workout_time_blocks(session)


def downgrade() -> None:
    return None
