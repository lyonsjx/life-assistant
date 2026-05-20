"""add assistant proposal human preview

Revision ID: 0008_assistant_human_preview
Revises: 0007_shopping_trip_completed_at
Create Date: 2026-05-20
"""

from alembic import op
import sqlalchemy as sa


revision = "0008_assistant_human_preview"
down_revision = "0007_shopping_trip_completed_at"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("assistantproposal", sa.Column("human_preview", sa.String(length=400), nullable=True))
    op.execute("UPDATE featureflag SET enabled = true WHERE key = 'ai_assistant_enabled'")


def downgrade() -> None:
    op.drop_column("assistantproposal", "human_preview")
