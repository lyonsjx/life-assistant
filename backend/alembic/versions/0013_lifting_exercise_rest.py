"""Add lifting exercise rest defaults and timer settings.

Revision ID: 0013_lifting_exercise_rest
Revises: 0012_daily_briefing_cache
Create Date: 2026-05-21
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "0013_lifting_exercise_rest"
down_revision = "0012_daily_briefing_cache"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("liftingexercisetemplate", sa.Column("default_rest_seconds", sa.Integer(), nullable=True))
    op.add_column("fitnesssettings", sa.Column("rest_timer_enabled", sa.Boolean(), nullable=False, server_default=sa.true()))
    op.add_column("fitnesssettings", sa.Column("rest_timer_audio_enabled", sa.Boolean(), nullable=False, server_default=sa.true()))


def downgrade() -> None:
    op.drop_column("fitnesssettings", "rest_timer_audio_enabled")
    op.drop_column("fitnesssettings", "rest_timer_enabled")
    op.drop_column("liftingexercisetemplate", "default_rest_seconds")
