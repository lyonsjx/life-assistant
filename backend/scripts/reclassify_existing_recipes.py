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
from app.meals.reclassification import reclassify_existing_recipes  # noqa: E402


def main() -> int:
    parser = argparse.ArgumentParser(description="Reclassify existing recipes into breakfast/lunch/dinner/snack slots.")
    parser.add_argument("--dry-run", action="store_true", help="Print changes without writing to the database.")
    args = parser.parse_args()

    create_db_and_tables()
    with Session(engine) as session:
        result = reclassify_existing_recipes(session, dry_run=args.dry_run)

    print(json.dumps(result.model_dump(), default=str, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
