from __future__ import annotations

from collections import Counter
from datetime import date, timedelta

from sqlmodel import Session, select

from ..core.review_queue import create_review_item
from ..models import MealPlan, MealPlanEntry, Recipe, ReviewItem, UserProfile
from .meal_planning import meal_plan_macro_rollup


MACRO_LABELS = {
    "calories": "Calories",
    "protein_g": "Protein",
    "carbs_g": "Carbs",
    "fat_g": "Fat",
}
DAILY_TARGET_FIELDS = {
    "calories": "calories_target",
    "protein_g": "protein_target_g",
    "carbs_g": "carbs_target_g",
    "fat_g": "fat_target_g",
}


def _weekly_review_title(week_start: date) -> str:
    return f"Nutrition review: week of {week_start.isoformat()}"


def _meal_plan_for_week(session: Session, week_start: date) -> MealPlan | None:
    plans = list(
        session.exec(
            select(MealPlan)
            .where(
                MealPlan.week_start_date == week_start,
                MealPlan.status.in_(["active", "draft", "completed"]),
            )
            .order_by(MealPlan.created_at.desc())
        ).all()
    )
    if not plans:
        return None
    status_rank = {"active": 0, "completed": 1, "draft": 2}
    return sorted(plans, key=lambda plan: status_rank.get(plan.status, 99))[0]


def _daily_targets(session: Session) -> dict[str, float]:
    profile = session.exec(select(UserProfile).order_by(UserProfile.id)).first()
    if profile is None:
        return {}
    targets: dict[str, float] = {}
    for macro_key, field_name in DAILY_TARGET_FIELDS.items():
        value = getattr(profile, field_name, None)
        if value is not None and value > 0:
            targets[macro_key] = float(value)
    return targets


def _target_hit_counts(daily_macros: dict[str, object], targets: dict[str, float]) -> dict[str, int]:
    hit_counts: dict[str, int] = {}
    for macro_key, target in targets.items():
        threshold = target * 0.9
        hit_counts[macro_key] = sum(
            1
            for totals in daily_macros.values()
            if float(getattr(totals, macro_key, 0) or 0) >= threshold
        )
    return hit_counts


def _biggest_shortfall(daily_macros: dict[str, object], targets: dict[str, float], macro_key: str) -> tuple[str, float] | None:
    target = targets.get(macro_key)
    if not target:
        return None
    shortfalls: list[tuple[str, float]] = []
    for day_key, totals in daily_macros.items():
        actual = float(getattr(totals, macro_key, 0) or 0)
        if actual < target:
            shortfalls.append((day_key, round(target - actual, 1)))
    if not shortfalls:
        return None
    return max(shortfalls, key=lambda item: item[1])


def _recipe_stats(session: Session, entries: list[MealPlanEntry]) -> tuple[str | None, int]:
    recipe_ids = [entry.recipe_id for entry in entries if entry.recipe_id is not None]
    if not recipe_ids:
        return None, 0
    recipes = {
        recipe.id: recipe.title
        for recipe in session.exec(select(Recipe).where(Recipe.id.in_(recipe_ids))).all()
        if recipe.id is not None
    }
    counts = Counter(recipe_ids)
    recipe_id, repeated_count = counts.most_common(1)[0]
    if repeated_count <= 1:
        return None, len(set(recipe_ids))
    title = recipes.get(recipe_id, f"Recipe {recipe_id}")
    return f"{title} ({repeated_count} times)", len(set(recipe_ids))


def _needs_recipe_gaps(entries: list[MealPlanEntry]) -> list[str]:
    gaps: list[str] = []
    for entry in entries:
        notes = (entry.notes or "").lower()
        if entry.recipe_id is None or "no matching recipes" in notes or "need more" in notes:
            gaps.append(f"{entry.date.isoformat()} {entry.meal_slot}")
    return gaps


def _existing_review(session: Session, meal_plan: MealPlan, title: str) -> ReviewItem | None:
    return session.exec(
        select(ReviewItem).where(
            ReviewItem.source_module == "meals",
            ReviewItem.source_object_type == "weekly_nutrition_review",
            ReviewItem.source_object_id == meal_plan.id,
            ReviewItem.title == title,
        )
    ).first()


def _build_description(
    *,
    week_start: date,
    daily_macros: dict[str, object],
    targets: dict[str, float],
    hit_counts: dict[str, int],
    most_repeated_recipe: str | None,
    distinct_recipe_count: int,
    gaps: list[str],
) -> str:
    lines = [f"### Week of {week_start.isoformat()}", ""]
    if targets:
        lines.append("**Target hit days**")
        for macro_key in ("calories", "protein_g", "carbs_g", "fat_g"):
            if macro_key in targets:
                lines.append(f"- {MACRO_LABELS[macro_key]}: {hit_counts.get(macro_key, 0)}/7 days at or above 90% of target")
    else:
        lines.append("No nutrition targets are set yet, so this review only summarizes meal-plan variety and gaps.")

    lines.extend(
        [
            "",
            "**Variety**",
            f"- Distinct recipes used: {distinct_recipe_count}",
            f"- Most repeated recipe: {most_repeated_recipe or 'none'}",
        ]
    )
    if gaps:
        shown = ", ".join(gaps[:5])
        suffix = "..." if len(gaps) > 5 else ""
        lines.append(f"- Needs-recipe gaps: {len(gaps)} ({shown}{suffix})")
    else:
        lines.append("- Needs-recipe gaps: 0")

    patterns: list[str] = []
    if "protein_g" in hit_counts:
        protein_hits = hit_counts["protein_g"]
        if protein_hits >= 5:
            patterns.append(f"Protein hit target {protein_hits}/7 days.")
        else:
            shortfall = _biggest_shortfall(daily_macros, targets, "protein_g")
            if shortfall:
                patterns.append(f"Protein missed target on {7 - protein_hits}/7 days; {shortfall[0]} was {shortfall[1]:g}g short.")
    if "calories" in hit_counts:
        calorie_hits = hit_counts["calories"]
        if calorie_hits >= 6:
            patterns.append(f"Calories tracked close to target {calorie_hits}/7 days.")
        elif calorie_hits <= 3:
            shortfall = _biggest_shortfall(daily_macros, targets, "calories")
            if shortfall:
                patterns.append(f"Calories were under target most days; {shortfall[0]} was {shortfall[1]:g} calories short.")
    if not patterns and gaps:
        patterns.append("Meal planning gaps were the main pattern this week.")
    if not patterns:
        patterns.append("No strong nutrition pattern stood out this week.")

    lines.extend(["", "**Patterns**"])
    lines.extend(f"- {pattern}" for pattern in patterns[:2])
    return "\n".join(lines)


def generate_weekly_review(session: Session, week_start: date) -> ReviewItem | None:
    meal_plan = _meal_plan_for_week(session, week_start)
    if meal_plan is None or meal_plan.id is None:
        return None

    title = _weekly_review_title(week_start)
    existing = _existing_review(session, meal_plan, title)
    if existing is not None:
        return existing

    entries = list(
        session.exec(
            select(MealPlanEntry)
            .where(MealPlanEntry.meal_plan_id == meal_plan.id)
            .order_by(MealPlanEntry.date, MealPlanEntry.meal_slot, MealPlanEntry.created_at)
        ).all()
    )
    daily_macros, _weekly = meal_plan_macro_rollup(session, meal_plan, entries)
    targets = _daily_targets(session)
    most_repeated_recipe, distinct_recipe_count = _recipe_stats(session, entries)
    description = _build_description(
        week_start=week_start,
        daily_macros=daily_macros,
        targets=targets,
        hit_counts=_target_hit_counts(daily_macros, targets),
        most_repeated_recipe=most_repeated_recipe,
        distinct_recipe_count=distinct_recipe_count,
        gaps=_needs_recipe_gaps(entries),
    )

    return create_review_item(
        session,
        source_module="meals",
        source_object_type="weekly_nutrition_review",
        source_object_id=meal_plan.id,
        title=title,
        description=description,
        severity="info",
        action_url="/meals",
    )


def run_due_weekly_nutrition_review(session: Session, today: date | None = None) -> ReviewItem | None:
    current = today or date.today()
    if current.weekday() != 0:
        return None
    return generate_weekly_review(session, current - timedelta(days=7))
