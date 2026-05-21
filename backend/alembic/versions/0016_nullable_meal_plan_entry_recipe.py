"""Allow meal plan gap entries without a recipe.

Revision ID: 0016_nullable_meal_plan_entry_recipe
Revises: 0015_pantry_closed_loop
Create Date: 2026-05-21
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "0016_nullable_meal_plan_entry_recipe"
down_revision = "0015_pantry_closed_loop"
branch_labels = None
depends_on = None


def upgrade() -> None:
    with op.batch_alter_table("mealplanentry") as batch_op:
        batch_op.alter_column("recipe_id", existing_type=sa.Integer(), nullable=True)


def downgrade() -> None:
    with op.batch_alter_table("mealplanentry") as batch_op:
        batch_op.alter_column("recipe_id", existing_type=sa.Integer(), nullable=False)
