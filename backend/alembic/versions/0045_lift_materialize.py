"""Materialize missing lifting workouts before planner repair."""

from __future__ import annotations

from alembic import op
from sqlmodel import Session

revision = "0045_lift_materialize"
down_revision = "0044_lift_blocks_repair"
branch_labels = None
depends_on = None


def upgrade() -> None:
    from app.fitness.scheduling_hooks import repair_lifting_planner_blocks

    bind = op.get_bind()
    with Session(bind) as session:
        repair_lifting_planner_blocks(session)


def downgrade() -> None:
    return None
