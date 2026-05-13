"""Add recipe site import inventory counts.

Revision ID: 0004_recipe_site_inventory
Revises: 0003_meals_site_feedback
Create Date: 2026-05-13
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


revision = "0004_recipe_site_inventory"
down_revision = "0003_meals_site_feedback"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = inspect(op.get_bind())
    if "recipesiteimportrun" not in set(inspector.get_table_names()):
        return
    columns = {column["name"] for column in inspector.get_columns("recipesiteimportrun")}
    if "sitemap_total_urls_found" not in columns:
        op.add_column("recipesiteimportrun", sa.Column("sitemap_total_urls_found", sa.Integer(), nullable=False, server_default="0"))
    if "sitemap_urls_skipped" not in columns:
        op.add_column("recipesiteimportrun", sa.Column("sitemap_urls_skipped", sa.Integer(), nullable=False, server_default="0"))
    if "non_recipe_urls_found" not in columns:
        op.add_column("recipesiteimportrun", sa.Column("non_recipe_urls_found", sa.Integer(), nullable=False, server_default="0"))


def downgrade() -> None:
    inspector = inspect(op.get_bind())
    if "recipesiteimportrun" not in set(inspector.get_table_names()):
        return
    columns = {column["name"] for column in inspector.get_columns("recipesiteimportrun")}
    if "non_recipe_urls_found" in columns:
        op.drop_column("recipesiteimportrun", "non_recipe_urls_found")
    if "sitemap_urls_skipped" in columns:
        op.drop_column("recipesiteimportrun", "sitemap_urls_skipped")
    if "sitemap_total_urls_found" in columns:
        op.drop_column("recipesiteimportrun", "sitemap_total_urls_found")
