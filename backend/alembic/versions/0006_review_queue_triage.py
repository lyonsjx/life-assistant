"""Add review queue triage fields and action log.

Revision ID: 0006_review_queue_triage
Revises: 0005_recipe_auto_max
Create Date: 2026-05-13
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


revision = "0006_review_queue_triage"
down_revision = "0005_recipe_auto_max"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = inspect(op.get_bind())
    tables = set(inspector.get_table_names())
    if "reviewitem" in tables:
        columns = {column["name"] for column in inspector.get_columns("reviewitem")}
        if "snoozed_until" not in columns:
            op.add_column("reviewitem", sa.Column("snoozed_until", sa.DateTime(), nullable=True))
        if "dismissed_reason" not in columns:
            op.add_column("reviewitem", sa.Column("dismissed_reason", sa.String(length=500), nullable=True))
        if "resolved_reason" not in columns:
            op.add_column("reviewitem", sa.Column("resolved_reason", sa.String(length=500), nullable=True))
        if "last_seen_at" not in columns:
            op.add_column("reviewitem", sa.Column("last_seen_at", sa.DateTime(), nullable=True))
        if "pinned" not in columns:
            op.add_column("reviewitem", sa.Column("pinned", sa.Boolean(), nullable=False, server_default=sa.false()))
        if "priority_score" not in columns:
            op.add_column("reviewitem", sa.Column("priority_score", sa.Integer(), nullable=False, server_default="0"))
        if "action_taken_at" not in columns:
            op.add_column("reviewitem", sa.Column("action_taken_at", sa.DateTime(), nullable=True))

    if "reviewitemaction" not in tables:
        op.create_table(
            "reviewitemaction",
            sa.Column("review_item_id", sa.Integer(), nullable=False),
            sa.Column("action_type", sa.String(length=80), nullable=False),
            sa.Column("actor", sa.String(length=40), nullable=False),
            sa.Column("notes", sa.String(length=1000), nullable=True),
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("created_at", sa.DateTime(), nullable=False),
            sa.ForeignKeyConstraint(["review_item_id"], ["reviewitem.id"]),
            sa.PrimaryKeyConstraint("id"),
        )


def downgrade() -> None:
    inspector = inspect(op.get_bind())
    tables = set(inspector.get_table_names())
    if "reviewitemaction" in tables:
        op.drop_table("reviewitemaction")
    if "reviewitem" not in tables:
        return
    columns = {column["name"] for column in inspector.get_columns("reviewitem")}
    for column in ["action_taken_at", "priority_score", "pinned", "last_seen_at", "resolved_reason", "dismissed_reason", "snoozed_until"]:
        if column in columns:
            op.drop_column("reviewitem", column)

