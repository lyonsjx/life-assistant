"""add habit unlock placeholder

Revision ID: 0010_habit_unlocks
Revises: 0009_insight_ai_evidence
Create Date: 2026-05-20
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


revision = "0010_habit_unlocks"
down_revision = "0009_insight_ai_evidence"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = inspect(op.get_bind())
    tables = set(inspector.get_table_names())
    if "habit" not in tables:
        return
    columns = {column["name"] for column in inspector.get_columns("habit")}
    if "unlocks_habit_id" not in columns:
        op.add_column("habit", sa.Column("unlocks_habit_id", sa.Integer(), nullable=True))


def downgrade() -> None:
    inspector = inspect(op.get_bind())
    tables = set(inspector.get_table_names())
    if "habit" not in tables:
        return
    columns = {column["name"] for column in inspector.get_columns("habit")}
    if "unlocks_habit_id" in columns:
        op.drop_column("habit", "unlocks_habit_id")
