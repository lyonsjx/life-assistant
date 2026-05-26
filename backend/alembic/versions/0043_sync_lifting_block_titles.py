"""Sync TimeBlock titles from their LiftingWorkout source after dedup cleanup.

Revision ID: 0043_sync_lifting_block_titles
Revises: 0042_cleanup_workout_duplicates
Create Date: 2026-05-26
"""

from __future__ import annotations

from alembic import op
from sqlmodel import Session


revision = "0043_sync_lifting_block_titles"
down_revision = "0042_cleanup_workout_duplicates"
branch_labels = None
depends_on = None


def upgrade() -> None:
    from app.fitness.plan_import import cleanup_duplicate_workouts

    bind = op.get_bind()
    with Session(bind) as session:
        cleanup_duplicate_workouts(session)


def downgrade() -> None:
    return None
