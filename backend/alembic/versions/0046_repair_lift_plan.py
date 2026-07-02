"""Repair imported lifting templates from the bundled powerlifting plan."""

from __future__ import annotations

from pathlib import Path

from alembic import op
from sqlmodel import Session

revision = "0046_repair_lift_plan"
down_revision = "0045_lift_materialize"
branch_labels = None
depends_on = None


def upgrade() -> None:
    from app.fitness.plan_import import archive_seed_default_templates, import_parsed_plan, parse_workout_plan_xlsx

    bind = op.get_bind()
    reference_path = Path(__file__).resolve().parents[2] / "scripts" / "powerlifting_v2.0.xlsx"
    with Session(bind) as session:
        if reference_path.exists():
            import_parsed_plan(session, parse_workout_plan_xlsx(reference_path), mode="merge")
        else:
            archive_seed_default_templates(session)


def downgrade() -> None:
    return None
