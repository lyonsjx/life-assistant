"""Add completed timestamp to shopping trips.

Revision ID: 0007_shopping_trip_completed_at
Revises: 0006_review_queue_triage
Create Date: 2026-05-20
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


revision = "0007_shopping_trip_completed_at"
down_revision = "0006_review_queue_triage"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = inspect(op.get_bind())
    if "shoppingtrip" not in set(inspector.get_table_names()):
        return
    columns = {column["name"] for column in inspector.get_columns("shoppingtrip")}
    if "completed_at" not in columns:
        op.add_column("shoppingtrip", sa.Column("completed_at", sa.DateTime(), nullable=True))


def downgrade() -> None:
    inspector = inspect(op.get_bind())
    if "shoppingtrip" not in set(inspector.get_table_names()):
        return
    columns = {column["name"] for column in inspector.get_columns("shoppingtrip")}
    if "completed_at" in columns:
        op.drop_column("shoppingtrip", "completed_at")
