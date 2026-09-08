"""Compatibility shim for the original lifting planner repair revision id."""

from __future__ import annotations

revision = "0044_repair_lifting_planner_blocks"
down_revision = "0043_sync_lifting_block_titles"
branch_labels = None
depends_on = None


def upgrade() -> None:
    return None


def downgrade() -> None:
    return None
