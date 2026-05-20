"""add recipe possible duplicate table

Revision ID: 0011_recipe_possible_duplicate
Revises: 0010_habit_unlocks
Create Date: 2026-05-20
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


revision = "0011_recipe_possible_duplicate"
down_revision = "0010_habit_unlocks"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = inspect(op.get_bind())
    tables = set(inspector.get_table_names())
    if "recipepossibleduplicate" in tables:
        return
    op.create_table(
        "recipepossibleduplicate",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("recipe_id", sa.Integer(), nullable=False),
        sa.Column("candidate_recipe_id", sa.Integer(), nullable=False),
        sa.Column("similarity_score", sa.Float(), nullable=False),
        sa.Column("status", sa.String(length=40), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["candidate_recipe_id"], ["recipe.id"]),
        sa.ForeignKeyConstraint(["recipe_id"], ["recipe.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(op.f("ix_recipepossibleduplicate_recipe_id"), "recipepossibleduplicate", ["recipe_id"], unique=False)
    op.create_index(op.f("ix_recipepossibleduplicate_candidate_recipe_id"), "recipepossibleduplicate", ["candidate_recipe_id"], unique=False)


def downgrade() -> None:
    inspector = inspect(op.get_bind())
    tables = set(inspector.get_table_names())
    if "recipepossibleduplicate" in tables:
        op.drop_index(op.f("ix_recipepossibleduplicate_candidate_recipe_id"), table_name="recipepossibleduplicate")
        op.drop_index(op.f("ix_recipepossibleduplicate_recipe_id"), table_name="recipepossibleduplicate")
        op.drop_table("recipepossibleduplicate")
