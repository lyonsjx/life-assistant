"""Repair missing planner blocks for scheduled lifting workouts.

Revision ID: 0044_repair_lifting_planner_blocks
Revises: 0043_sync_lifting_block_titles
Create Date: 2026-07-02
"""

from __future__ import annotations

from alembic import op
from sqlmodel import Session

revision = "0044_repair_lifting_planner_blocks"
down_revision = "0043_sync_lifting_block_titles"
branch_labels = None
depends_on = None


def upgrade() -> None:
    from app.fitness.scheduling_hooks import repair_lifting_planner_blocks

    bind = op.get_bind()
    with Session(bind) as session:
        repair_lifting_planner_blocks(session)


def downgrade() -> None:
    return None
