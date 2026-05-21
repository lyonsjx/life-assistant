"""Add pantry sync flags for meals closed loop.

Revision ID: 0015_pantry_closed_loop
Revises: 0014_lifting_plan_prescriptions
Create Date: 2026-05-21
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "0015_pantry_closed_loop"
down_revision = "0014_lifting_plan_prescriptions"
branch_labels = None
depends_on = None


def _columns(table_name: str) -> set[str]:
    return {column["name"] for column in sa.inspect(op.get_bind()).get_columns(table_name)}


def upgrade() -> None:
    if "pantry_synced" not in _columns("grocerylistitem"):
        op.add_column("grocerylistitem", sa.Column("pantry_synced", sa.Boolean(), nullable=False, server_default=sa.false()))
    if "pantry_synced" not in _columns("mealplanentry"):
        op.add_column("mealplanentry", sa.Column("pantry_synced", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    if "pantry_synced" in _columns("mealplanentry"):
        op.drop_column("mealplanentry", "pantry_synced")
    if "pantry_synced" in _columns("grocerylistitem"):
        op.drop_column("grocerylistitem", "pantry_synced")
