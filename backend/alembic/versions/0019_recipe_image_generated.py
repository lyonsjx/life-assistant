"""Track generated recipe image timestamps.

Revision ID: 0019_recipe_image_generated
Revises: 0018_meal_entry_rating
Create Date: 2026-05-25
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "0019_recipe_image_generated"
down_revision = "0018_meal_entry_rating"
branch_labels = None
depends_on = None


def _columns(table_name: str) -> set[str]:
    return {column["name"] for column in sa.inspect(op.get_bind()).get_columns(table_name)}


def upgrade() -> None:
    columns = _columns("recipe")
    if "image_url" not in columns:
        op.add_column("recipe", sa.Column("image_url", sa.String(length=1000), nullable=True))
    if "image_generated_at" not in columns:
        op.add_column("recipe", sa.Column("image_generated_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    columns = _columns("recipe")
    if "image_generated_at" in columns:
        op.drop_column("recipe", "image_generated_at")
