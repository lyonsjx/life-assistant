"""Add lifting plan prescriptions and program anchor date.

Revision ID: 0014_lifting_plan_prescriptions
Revises: 0013_lifting_exercise_rest
Create Date: 2026-05-21
"""

from __future__ import annotations

from alembic import op
import sqlalchemy as sa


revision = "0014_lifting_plan_prescriptions"
down_revision = "0013_lifting_exercise_rest"
branch_labels = None
depends_on = None


def upgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    tables = set(inspector.get_table_names())
    if "liftingplanprescription" not in tables:
        op.create_table(
            "liftingplanprescription",
            sa.Column("id", sa.Integer(), nullable=False),
            sa.Column("workout_template_id", sa.Integer(), nullable=True),
            sa.Column("exercise_template_id", sa.Integer(), nullable=True),
            sa.Column("lift_name", sa.String(length=180), nullable=False),
            sa.Column("weight_unit", sa.String(length=8), nullable=False),
            sa.Column("week_loads_json", sa.JSON(), nullable=False),
            sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
            sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
            sa.ForeignKeyConstraint(["exercise_template_id"], ["liftingexercisetemplate.id"]),
            sa.ForeignKeyConstraint(["workout_template_id"], ["liftingworkouttemplate.id"]),
            sa.PrimaryKeyConstraint("id"),
        )
    indexes = {index["name"] for index in inspector.get_indexes("liftingplanprescription")} if "liftingplanprescription" in set(sa.inspect(bind).get_table_names()) else set()
    if op.f("ix_liftingplanprescription_exercise_template_id") not in indexes:
        op.create_index(op.f("ix_liftingplanprescription_exercise_template_id"), "liftingplanprescription", ["exercise_template_id"], unique=False)
    if op.f("ix_liftingplanprescription_lift_name") not in indexes:
        op.create_index(op.f("ix_liftingplanprescription_lift_name"), "liftingplanprescription", ["lift_name"], unique=False)
    if op.f("ix_liftingplanprescription_workout_template_id") not in indexes:
        op.create_index(op.f("ix_liftingplanprescription_workout_template_id"), "liftingplanprescription", ["workout_template_id"], unique=False)
    fitness_columns = {column["name"] for column in inspector.get_columns("fitnesssettings")}
    if "program_anchor_date" not in fitness_columns:
        op.add_column("fitnesssettings", sa.Column("program_anchor_date", sa.Date(), nullable=True))


def downgrade() -> None:
    bind = op.get_bind()
    inspector = sa.inspect(bind)
    if "fitnesssettings" in inspector.get_table_names():
        fitness_columns = {column["name"] for column in inspector.get_columns("fitnesssettings")}
        if "program_anchor_date" in fitness_columns:
            op.drop_column("fitnesssettings", "program_anchor_date")
    if "liftingplanprescription" in inspector.get_table_names():
        indexes = {index["name"] for index in inspector.get_indexes("liftingplanprescription")}
        if op.f("ix_liftingplanprescription_workout_template_id") in indexes:
            op.drop_index(op.f("ix_liftingplanprescription_workout_template_id"), table_name="liftingplanprescription")
        if op.f("ix_liftingplanprescription_lift_name") in indexes:
            op.drop_index(op.f("ix_liftingplanprescription_lift_name"), table_name="liftingplanprescription")
        if op.f("ix_liftingplanprescription_exercise_template_id") in indexes:
            op.drop_index(op.f("ix_liftingplanprescription_exercise_template_id"), table_name="liftingplanprescription")
        op.drop_table("liftingplanprescription")
