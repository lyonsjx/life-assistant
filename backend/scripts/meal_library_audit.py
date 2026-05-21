#!/usr/bin/env python3
from __future__ import annotations

import argparse
import os
import sys
from collections import Counter
from datetime import date, datetime
from pathlib import Path

from sqlmodel import Session, select


BACKEND_DIR = Path(__file__).resolve().parents[1]
REPO_ROOT = BACKEND_DIR.parent
DEFAULT_DOC_PATH = REPO_ROOT / "docs" / "meal-library-audit-2026-05-21.md"

if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))
if "DATABASE_URL" not in os.environ:
    os.chdir(BACKEND_DIR)

from app.database import create_db_and_tables, engine  # noqa: E402
from app.models import MealPlan, MealPlanEntry, Recipe  # noqa: E402


BREAKFAST_WORDS = {
    "oat",
    "oatmeal",
    "pancake",
    "waffle",
    "yogurt",
    "granola",
    "smoothie",
    "egg",
    "omelette",
    "omelet",
    "frittata",
    "bagel",
    "cereal",
    "chia pudding",
    "overnight oats",
    "french toast",
    "breakfast",
}
MEAL_SLOTS = ["breakfast", "lunch", "dinner", "snack"]


def normalized_type(value: str | None) -> str:
    if value in MEAL_SLOTS:
        return value
    return "unknown"


def has_breakfast_word(title: str) -> bool:
    lowered = title.lower()
    return any(word in lowered for word in BREAKFAST_WORDS)


def audit(session: Session) -> str:
    recipes = list(session.exec(select(Recipe).where(Recipe.active == True).order_by(Recipe.title)).all())  # noqa: E712
    counts = Counter(normalized_type(recipe.meal_type) for recipe in recipes)
    mistyped = [recipe for recipe in recipes if recipe.meal_type == "dinner" and has_breakfast_word(recipe.title)]

    recent_plans = list(
        session.exec(
            select(MealPlan)
            .order_by(MealPlan.week_start_date.desc(), MealPlan.created_at.desc())
            .limit(3)
        ).all()
    )

    lines = [
        "# Meal Library Audit - 2026-05-21",
        "",
        f"Generated at: {datetime.now().isoformat(timespec='seconds')}",
        f"Database anchor date: {date.today().isoformat()}",
        "",
        "## Recipe Counts By Meal Type",
        "",
        "| Meal type | Count | Gap vs 7-day target |",
        "| --- | ---: | ---: |",
    ]
    for slot in [*MEAL_SLOTS, "unknown"]:
        count = counts.get(slot, 0)
        gap = max(0, 7 - count) if slot in MEAL_SLOTS else ""
        lines.append(f"| {slot} | {count} | {gap} |")

    lines.extend(["", "## Dinner Recipes With Breakfast-y Titles", ""])
    if mistyped:
        lines.extend(["| Recipe ID | Title | Current meal_type |", "| ---: | --- | --- |"])
        for recipe in mistyped:
            lines.append(f"| {recipe.id} | {recipe.title} | {recipe.meal_type} |")
    else:
        lines.append("No dinner-tagged recipes with breakfast-y titles found.")

    lines.extend(["", "## Slot Availability", ""])
    lines.extend(["| Slot | Distinct active recipes | Gap vs 7-day target |", "| --- | ---: | ---: |"])
    for slot in MEAL_SLOTS:
        count = counts.get(slot, 0)
        lines.append(f"| {slot} | {count} | {max(0, 7 - count)} |")

    lines.extend(["", "## Last 3 Meal Plans - Repeats", ""])
    if not recent_plans:
        lines.append("No meal plans found.")
    for plan in recent_plans:
        entries = list(
            session.exec(
                select(MealPlanEntry)
                .where(MealPlanEntry.meal_plan_id == plan.id)
                .order_by(MealPlanEntry.date, MealPlanEntry.meal_slot)
            ).all()
        )
        recipe_counts = Counter(entry.recipe_id for entry in entries)
        repeated = {recipe_id: count for recipe_id, count in recipe_counts.items() if count > 1}
        lines.extend(
            [
                f"### {plan.name} ({plan.week_start_date.isoformat()})",
                "",
                f"Entries: {len(entries)}",
            ]
        )
        if repeated:
            lines.extend(["", "| Recipe ID | Times planned |", "| ---: | ---: |"])
            for recipe_id, count in sorted(repeated.items(), key=lambda item: (-item[1], item[0] or 0)):
                lines.append(f"| {recipe_id} | {count} |")
        else:
            lines.append("")
            lines.append("No repeated recipe IDs.")
        lines.append("")

    lines.extend(
        [
            "## Findings",
            "",
            "- Breakfast/lunch/snack gaps are the key risk if their counts are below seven; the current generator can fill those slots with dinner recipes because it falls back to the broad pool.",
            "- Repeated recipe IDs in recent plans indicate whether variety enforcement needs to look beyond the current week.",
            "- Dinner recipes with breakfast-y titles should be reclassified before changing planner behavior, otherwise the stricter planner will expose avoidable gaps.",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description="Audit meal library composition and recent meal-plan repetition.")
    parser.add_argument("--write-doc", action="store_true", help=f"Write the audit to {DEFAULT_DOC_PATH}.")
    parser.add_argument("--doc-path", type=Path, default=DEFAULT_DOC_PATH)
    args = parser.parse_args()

    create_db_and_tables()
    with Session(engine) as session:
        report = audit(session)

    if args.write_doc:
        args.doc_path.parent.mkdir(parents=True, exist_ok=True)
        args.doc_path.write_text(report + "\n", encoding="utf-8")
    print(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
