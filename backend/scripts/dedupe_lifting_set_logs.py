#!/usr/bin/env python3
"""Preview or remove duplicate retry records from lifting workout logs.

By default this is read-only.  It keeps the earliest record for each
(workout, exercise, set number) slot because that is the record saved before
a disconnected client retried the same set.
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path


BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))
if "DATABASE_URL" not in os.environ:
    os.chdir(BACKEND_DIR)

from sqlmodel import Session, select  # noqa: E402

from app.core.audit_log import record_audit_log  # noqa: E402
from app.database import create_db_and_tables, engine  # noqa: E402
from app.fitness.log_integrity import duplicate_lifting_set_log_groups  # noqa: E402
from app.fitness.metrics import recalculate_weekly_metrics, week_start_for  # noqa: E402
from app.models import LiftingSetLog, LiftingWorkout  # noqa: E402


def _log_payload(log: LiftingSetLog) -> dict[str, object]:
    return {
        "id": log.id,
        "created_at": log.created_at.isoformat(),
        "reps": log.reps,
        "weight": log.weight,
        "weight_unit": log.weight_unit,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="Preview or remove duplicate lifting-set retries.")
    parser.add_argument("--apply", action="store_true", help="Delete later retry rows after reviewing the default dry-run output.")
    parser.add_argument("--workout-id", type=int, help="Limit the report or cleanup to one lifting workout.")
    parser.add_argument("--verbose", action="store_true", help="Include every duplicate group in the JSON output.")
    args = parser.parse_args()

    if args.apply:
        create_db_and_tables()

    with Session(engine) as session:
        statement = select(LiftingSetLog)
        if args.workout_id is not None:
            statement = statement.where(LiftingSetLog.lifting_workout_id == args.workout_id)
        groups = duplicate_lifting_set_log_groups(session.exec(statement).all())
        workouts = {
            workout.id: workout
            for workout in session.exec(select(LiftingWorkout)).all()
            if workout.id is not None
        }
        duplicate_rows = [log for group in groups for log in group.duplicate_logs]
        result: dict[str, object] = {
            "mode": "apply" if args.apply else "dry_run",
            "duplicate_set_keys": len(groups),
            "rows_to_remove": len(duplicate_rows),
            "affected_workouts": len({group.lifting_workout_id for group in groups}),
        }
        if args.verbose:
            result["groups"] = [
                {
                    "workout_id": group.lifting_workout_id,
                    "workout_title": workouts.get(group.lifting_workout_id).title if group.lifting_workout_id in workouts else None,
                    "planned_date": workouts.get(group.lifting_workout_id).planned_date.isoformat() if group.lifting_workout_id in workouts else None,
                    "exercise_name": group.exercise_name,
                    "set_number": group.set_number,
                    "kept": _log_payload(group.canonical_log),
                    "removed": [_log_payload(log) for log in group.duplicate_logs],
                }
                for group in groups
            ]

        if not args.apply:
            print(json.dumps(result, indent=2, sort_keys=True))
            return 0

        affected_weeks: set = set()
        for group in groups:
            workout = workouts.get(group.lifting_workout_id)
            if workout is not None:
                affected_weeks.add(week_start_for(workout.planned_date))
            for log in group.duplicate_logs:
                session.delete(log)
        session.flush()
        record_audit_log(
            session,
            actor="user",
            module="fitness",
            action="deduplicate_lifting_set_log_retries",
            object_type="lifting_set_log",
            before={"duplicate_set_keys": len(groups), "removed_log_ids": [log.id for log in duplicate_rows]},
            after={"kept_log_ids": [group.canonical_log.id for group in groups], "rows_removed": len(duplicate_rows)},
        )
        for week_start in sorted(affected_weeks):
            recalculate_weekly_metrics(session, week_start)
        result["rows_removed"] = len(duplicate_rows)
        print(json.dumps(result, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
