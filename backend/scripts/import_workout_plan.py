#!/usr/bin/env python3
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

from sqlmodel import Session  # noqa: E402

from app.database import create_db_and_tables, engine  # noqa: E402
from app.fitness.plan_import import import_parsed_plan, parse_workout_plan_file, preview_import_summary  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Import an .xlsx or .csv lifting workout plan into Life Assistant.")
    parser.add_argument("--file", required=True, help="Path to the workout plan .xlsx or .csv file.")
    parser.add_argument("--dry-run", action="store_true", help="Parse and summarize without writing to the database.")
    parser.add_argument("--mode", choices=["merge", "replace"], default="merge", help="Merge into existing templates or archive unmatched templates first.")
    args = parser.parse_args()

    path = Path(args.file)
    if not path.is_absolute():
        candidate = Path.cwd() / path
        if not candidate.exists():
            candidate = BACKEND_DIR.parent / path
        path = candidate
    if not path.exists():
        raise SystemExit(f"Workout plan file not found: {path}")

    parsed = parse_workout_plan_file(path, filename=path.name)
    if args.dry_run:
        summary = preview_import_summary(parsed)
    else:
        create_db_and_tables()
        with Session(engine) as session:
            summary = import_parsed_plan(session, parsed, mode=args.mode)

    print(json.dumps(summary.model_dump(), indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
