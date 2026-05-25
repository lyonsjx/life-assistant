"""Clean up duplicate imported lifting workouts.

Revision ID: 0042_cleanup_workout_duplicates
Revises: 0020_pantry_expiry_tracking
Create Date: 2026-05-25
"""

from __future__ import annotations

from alembic import op
from sqlmodel import Session


revision = "0042_cleanup_workout_duplicates"
down_revision = "0020_pantry_expiry_tracking"
branch_labels = None
depends_on = None


def upgrade() -> None:
    from app.fitness.plan_import import cleanup_duplicate_workouts

    bind = op.get_bind()
    with Session(bind) as session:
        cleanup_duplicate_workouts(session)


def downgrade() -> None:
    # One-off data cleanup; restoring duplicates would be more harmful than helpful.
    return None
