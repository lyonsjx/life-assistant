"""Add pantry expiry tracking fields.

Revision ID: 0020_pantry_expiry_tracking
Revises: 0019_recipe_image_generated
Create Date: 2026-05-25
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "0020_pantry_expiry_tracking"
down_revision = "0019_recipe_image_generated"
branch_labels = None
depends_on = None


def _columns(table_name: str) -> set[str]:
    return {column["name"] for column in sa.inspect(op.get_bind()).get_columns(table_name)}


def upgrade() -> None:
    columns = _columns("pantryitem")
    if "expires_on" not in columns:
        op.add_column("pantryitem", sa.Column("expires_on", sa.Date(), nullable=True))
        if "expiration_date" in columns:
            op.execute(sa.text("UPDATE pantryitem SET expires_on = expiration_date WHERE expires_on IS NULL AND expiration_date IS NOT NULL"))
    if "added_on" not in columns:
        op.add_column("pantryitem", sa.Column("added_on", sa.Date(), nullable=False, server_default=sa.text("CURRENT_DATE")))


def downgrade() -> None:
    columns = _columns("pantryitem")
    if "added_on" in columns:
        op.drop_column("pantryitem", "added_on")
    if "expires_on" in columns:
        op.drop_column("pantryitem", "expires_on")
