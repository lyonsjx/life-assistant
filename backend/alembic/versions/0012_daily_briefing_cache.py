"""add daily briefing cache

Revision ID: 0012_daily_briefing_cache
Revises: 0011_recipe_possible_duplicate
Create Date: 2026-05-20
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


revision = "0012_daily_briefing_cache"
down_revision = "0011_recipe_possible_duplicate"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = inspect(op.get_bind())
    tables = set(inspector.get_table_names())
    if "dailybriefingcache" in tables:
        return
    op.create_table(
        "dailybriefingcache",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("target_date", sa.Date(), nullable=False),
        sa.Column("weather_sentence", sa.String(length=1000), nullable=True),
        sa.Column("schedule_sentence", sa.String(length=1000), nullable=True),
        sa.Column("habit_sentence", sa.String(length=1000), nullable=True),
        sa.Column("meals_sentence", sa.String(length=1000), nullable=True),
        sa.Column("finance_sentence", sa.String(length=1000), nullable=True),
        sa.Column("closing_sentence", sa.String(length=1000), nullable=True),
        sa.Column("generated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_dailybriefingcache_target_date"), "dailybriefingcache", ["target_date"], unique=False)
    op.create_index(op.f("ix_dailybriefingcache_generated_at"), "dailybriefingcache", ["generated_at"], unique=False)


def downgrade() -> None:
    inspector = inspect(op.get_bind())
    tables = set(inspector.get_table_names())
    if "dailybriefingcache" in tables:
        op.drop_index(op.f("ix_dailybriefingcache_generated_at"), table_name="dailybriefingcache")
        op.drop_index(op.f("ix_dailybriefingcache_target_date"), table_name="dailybriefingcache")
        op.drop_table("dailybriefingcache")
