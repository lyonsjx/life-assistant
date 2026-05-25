"""Add nutrition target fields to user profile.

Revision ID: 0017_profile_macro_targets
Revises: 0016_meal_entry_recipe_null
Create Date: 2026-05-25
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "0017_profile_macro_targets"
down_revision = "0016_meal_entry_recipe_null"
branch_labels = None
depends_on = None


def _columns(table_name: str) -> set[str]:
    return {column["name"] for column in sa.inspect(op.get_bind()).get_columns(table_name)}


def upgrade() -> None:
    existing = _columns("userprofile")
    for name in ("calories_target", "protein_target_g", "carbs_target_g", "fat_target_g"):
        if name not in existing:
            op.add_column("userprofile", sa.Column(name, sa.Float(), nullable=True))


def downgrade() -> None:
    existing = _columns("userprofile")
    for name in ("fat_target_g", "carbs_target_g", "protein_target_g", "calories_target"):
        if name in existing:
            op.drop_column("userprofile", name)
