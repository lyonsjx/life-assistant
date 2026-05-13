"""Add finance import account resolution fields.

Revision ID: 0002_finance_account_resolution
Revises: 0001_initial_baseline
Create Date: 2026-05-13
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa
from sqlalchemy import inspect


revision = "0002_finance_account_resolution"
down_revision = "0001_initial_baseline"
branch_labels = None
depends_on = None


def upgrade() -> None:
    inspector = inspect(op.get_bind())
    finance_columns = {column["name"] for column in inspector.get_columns("financeimportrun")}
    raw_columns = {column["name"] for column in inspector.get_columns("importedtransactionraw")}
    if "selected_account_id" not in finance_columns:
        op.add_column("financeimportrun", sa.Column("selected_account_id", sa.Integer(), nullable=True))
    if "selected_account_name" not in finance_columns:
        op.add_column("financeimportrun", sa.Column("selected_account_name", sa.String(length=160), nullable=True))
    if "final_account_id" not in finance_columns:
        op.add_column("financeimportrun", sa.Column("final_account_id", sa.Integer(), nullable=True))
    if "account_resolution_status" not in finance_columns:
        op.add_column("financeimportrun", sa.Column("account_resolution_status", sa.String(length=60), nullable=False, server_default="unresolved"))
    if "selected_account_id" not in raw_columns:
        op.add_column("importedtransactionraw", sa.Column("selected_account_id", sa.Integer(), nullable=True))
    if "final_account_id" not in raw_columns:
        op.add_column("importedtransactionraw", sa.Column("final_account_id", sa.Integer(), nullable=True))


def downgrade() -> None:
    op.drop_column("importedtransactionraw", "final_account_id")
    op.drop_column("importedtransactionraw", "selected_account_id")
    op.drop_column("financeimportrun", "account_resolution_status")
    op.drop_column("financeimportrun", "final_account_id")
    op.drop_column("financeimportrun", "selected_account_name")
    op.drop_column("financeimportrun", "selected_account_id")
