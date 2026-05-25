"""Add meal entry ratings and recipe thumb aggregates.

Revision ID: 0018_meal_entry_rating
Revises: 0017_profile_macro_targets
Create Date: 2026-05-25
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "0018_meal_entry_rating"
down_revision = "0017_profile_macro_targets"
branch_labels = None
depends_on = None


def _columns(table_name: str) -> set[str]:
    return {column["name"] for column in sa.inspect(op.get_bind()).get_columns(table_name)}


def upgrade() -> None:
    meal_entry_columns = _columns("mealplanentry")
    recipe_columns = _columns("recipe")
    if "rating" not in meal_entry_columns:
        op.add_column("mealplanentry", sa.Column("rating", sa.Integer(), nullable=True))
    if "thumbs_up_count" not in recipe_columns:
        op.add_column("recipe", sa.Column("thumbs_up_count", sa.Integer(), nullable=False, server_default="0"))
    if "thumbs_down_count" not in recipe_columns:
        op.add_column("recipe", sa.Column("thumbs_down_count", sa.Integer(), nullable=False, server_default="0"))
    if "last_rated_at" not in recipe_columns:
        op.add_column("recipe", sa.Column("last_rated_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    meal_entry_columns = _columns("mealplanentry")
    recipe_columns = _columns("recipe")
    if "last_rated_at" in recipe_columns:
        op.drop_column("recipe", "last_rated_at")
    if "thumbs_down_count" in recipe_columns:
        op.drop_column("recipe", "thumbs_down_count")
    if "thumbs_up_count" in recipe_columns:
        op.drop_column("recipe", "thumbs_up_count")
    if "rating" in meal_entry_columns:
        op.drop_column("mealplanentry", "rating")
