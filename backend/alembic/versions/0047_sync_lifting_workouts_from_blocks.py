"""Sync lifting workouts from Planner blocks after direct block edits."""

from __future__ import annotations

from alembic import op
from sqlmodel import Session

revision = "0047_sync_lifting_workouts_from_blocks"
down_revision = "0046_repair_lift_plan"
branch_labels = None
depends_on = None


def upgrade() -> None:
    from app.fitness.plan_import import cleanup_duplicate_workouts

    bind = op.get_bind()
    with Session(bind) as session:
        cleanup_duplicate_workouts(session)


def downgrade() -> None:
    return None
