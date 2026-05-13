"""Add auto max pages for recipe site imports.

Revision ID: 0005_recipe_auto_max
Revises: 0004_recipe_site_inventory
Create Date: 2026-05-13
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


revision = "0005_recipe_auto_max"
down_revision = "0004_recipe_site_inventory"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = inspect(op.get_bind())
    if "recipesiteimportrun" not in set(inspector.get_table_names()):
        return
    columns = {column["name"] for column in inspector.get_columns("recipesiteimportrun")}
    if "auto_max_pages" not in columns:
        op.add_column("recipesiteimportrun", sa.Column("auto_max_pages", sa.Boolean(), nullable=False, server_default=sa.false()))


def downgrade() -> None:
    inspector = inspect(op.get_bind())
    if "recipesiteimportrun" not in set(inspector.get_table_names()):
        return
    columns = {column["name"] for column in inspector.get_columns("recipesiteimportrun")}
    if "auto_max_pages" in columns:
        op.drop_column("recipesiteimportrun", "auto_max_pages")
