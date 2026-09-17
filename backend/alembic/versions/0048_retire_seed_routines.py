"""Retire generic starter training routines after workout-plan imports.

Revision ID: 0048_retire_seed_routines
Revises: 0047_lift_block_sync
Create Date: 2026-09-17
"""

from __future__ import annotations

from alembic import op
from sqlmodel import Session


revision = "0048_retire_seed_routines"
down_revision = "0047_lift_block_sync"
branch_labels = None
depends_on = None


def upgrade() -> None:
    from app.fitness.plan_import import retire_legacy_seeded_training_routines

    bind = op.get_bind()
    with Session(bind) as session:
        retire_legacy_seeded_training_routines(session)


def downgrade() -> None:
    return None
