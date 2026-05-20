"""add ai insight evidence json column

Revision ID: 0009_insight_ai_evidence
Revises: 0008_assistant_human_preview
Create Date: 2026-05-20
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


revision = "0009_insight_ai_evidence"
down_revision = "0008_assistant_human_preview"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = inspect(bind)
    tables = set(inspector.get_table_names())
    if "insight" in tables:
        columns = {column["name"]: column for column in inspector.get_columns("insight")}
        if "evidence_json" not in columns:
            op.add_column("insight", sa.Column("evidence_json", sa.JSON(), nullable=True))
        elif bind.dialect.name == "postgresql":
            op.alter_column(
                "insight",
                "evidence_json",
                type_=sa.JSON(),
                existing_nullable=True,
                postgresql_using="NULLIF(evidence_json::text, '')::json",
            )
    if "insightrun" in tables:
        columns = {column["name"] for column in inspector.get_columns("insightrun")}
        if "notes" not in columns:
            op.add_column("insightrun", sa.Column("notes", sa.String(length=4000), nullable=True))


def downgrade() -> None:
    inspector = inspect(op.get_bind())
    tables = set(inspector.get_table_names())
    if "insight" in tables:
        columns = {column["name"] for column in inspector.get_columns("insight")}
        if "evidence_json" in columns:
            op.drop_column("insight", "evidence_json")
    if "insightrun" in tables:
        columns = {column["name"] for column in inspector.get_columns("insightrun")}
        if "notes" in columns:
            op.drop_column("insightrun", "notes")
