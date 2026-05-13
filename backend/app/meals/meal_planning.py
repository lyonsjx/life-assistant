from __future__ import annotations

from datetime import timedelta

from sqlmodel import Session, select

from ..core.audit_log import record_audit_log
from ..core.review_queue import create_review_item
from ..models import MealPlan, MealPlanEntry, MealPlanGenerateRequest, Recipe, RecipeTag, RecipeTagLink, utc_now
from .recipe_recommendations import score_recipe


MEAL_SLOT_ORDER = ["breakfast", "lunch", "dinner", "snack"]


def generate_simple_meal_plan(session: Session, request: MealPlanGenerateRequest) -> MealPlan:
    meal_plan = MealPlan(
        week_start_date=request.week_start_date,
        name=f"Meal Plan {request.week_start_date.isoformat()}",
        status="draft",
    )
    session.add(meal_plan)
    session.flush()

    recipes = filter_recipes(session, request)
    if not recipes:
        session.commit()
        session.refresh(meal_plan)
        create_review_item(
            session,
            source_module="meals",
            source_object_type="meal_plan",
            source_object_id=meal_plan.id,
            title="Meal plan generator found no matching recipes",
            description="Add recipes or loosen the meal plan filters before generating again.",
            severity="warning",
            action_url="/meals",
        )
        return meal_plan

    counts = {
        "breakfast": request.breakfasts,
        "lunch": request.lunches,
        "dinner": request.dinners,
        "snack": request.snacks,
    }
    total_requested = sum(counts.values())
    if request.avoid_repeated_recipes and len(recipes) < total_requested:
        create_review_item(
            session,
            source_module="meals",
            source_object_type="meal_plan",
            source_object_id=meal_plan.id,
            title="Meal plan generator needs more matching recipes",
            description=f"{total_requested} meals were requested, but only {len(recipes)} matching recipes are available without repeats.",
            severity="info",
            action_url="/meals",
        )
    used_ids: set[int] = set()
    recipe_cursor = 0
    day_cursor = 0
    for slot in MEAL_SLOT_ORDER:
        for _ in range(counts[slot]):
            recipe = pick_recipe(recipes, slot, used_ids if request.avoid_repeated_recipes else set(), recipe_cursor)
            if recipe is None:
                recipe = recipes[recipe_cursor % len(recipes)]
            recipe_cursor += 1
            if recipe.id is not None:
                used_ids.add(recipe.id)
                recipe.times_planned += 1
                recipe.last_planned_at = utc_now()
                recipe.user_status = "planned" if recipe.user_status in {"candidate", "imported"} else recipe.user_status
                recipe.updated_at = utc_now()
                session.add(recipe)
            session.add(
                MealPlanEntry(
                    meal_plan_id=meal_plan.id,
                    recipe_id=recipe.id,
                    date=request.week_start_date + timedelta(days=day_cursor % 7),
                    meal_slot=slot,
                    servings_planned=recipe.servings,
                    leftovers_expected=slot in {"lunch", "dinner"} and recipe.meal_type == "meal_prep",
                )
            )
            day_cursor += 1

    session.commit()
    session.refresh(meal_plan)
    record_audit_log(
        session,
        actor="system",
        module="meals",
        action="generate_meal_plan",
        object_type="meal_plan",
        object_id=meal_plan.id,
        after={"week_start_date": meal_plan.week_start_date, "entries_requested": total_requested},
    )
    return meal_plan


def filter_recipes(session: Session, request: MealPlanGenerateRequest) -> list[Recipe]:
    recipes = list(session.exec(select(Recipe).where(Recipe.active == True, Recipe.do_not_suggest == False)).all())  # noqa: E712
    recipe_tags = recipe_tag_lookup(session)

    def matches(recipe: Recipe) -> bool:
        tags = recipe_tags.get(recipe.id, set())
        if request.high_protein and (recipe.protein_grams or 0) < 25 and "high protein" not in tags:
            return False
        if request.quick_meals and (recipe.total_minutes or 999) > 30 and "quick meals" not in tags:
            return False
        if request.meal_prep_friendly and recipe.meal_type != "meal_prep" and "meal prep friendly" not in tags:
            return False
        if request.vegetarian and "vegetarian" not in tags:
            return False
        if request.max_cooking_time is not None and (recipe.total_minutes or 999) > request.max_cooking_time:
            return False
        return True

    matched = [recipe for recipe in recipes if matches(recipe)]
    scored: list[tuple[Recipe, float]] = []
    for recipe in matched:
        score, _ = score_recipe(recipe, max_cooking_time=request.max_cooking_time, exploration_ratio=request.exploration_ratio)
        recipe.recommendation_score = score
        session.add(recipe)
        scored.append((recipe, score))
    session.flush()
    return [recipe for recipe, _ in sorted(scored, key=lambda item: (-item[1], item[0].title.lower()))]


def recipe_tag_lookup(session: Session) -> dict[int | None, set[str]]:
    tags = {tag.id: tag.name for tag in session.exec(select(RecipeTag)).all()}
    lookup: dict[int | None, set[str]] = {}
    for link in session.exec(select(RecipeTagLink)).all():
        lookup.setdefault(link.recipe_id, set()).add(tags.get(link.tag_id, ""))
    return lookup


def pick_recipe(recipes: list[Recipe], slot: str, used_ids: set[int], start_index: int) -> Recipe | None:
    preferred = [recipe for recipe in recipes if recipe.meal_type == slot and recipe.id not in used_ids]
    if preferred:
        return preferred[start_index % len(preferred)]
    candidates = [recipe for recipe in recipes if recipe.id not in used_ids]
    if candidates:
        return candidates[start_index % len(candidates)]
    return None


def duplicate_meal_plan(session: Session, meal_plan_id: int) -> MealPlan:
    source_plan = session.get(MealPlan, meal_plan_id)
    if source_plan is None:
        raise ValueError("Meal plan not found.")
    new_week = source_plan.week_start_date + timedelta(days=7)
    new_plan = MealPlan(
        week_start_date=new_week,
        name=f"{source_plan.name} copy",
        status="draft",
        notes=source_plan.notes,
    )
    session.add(new_plan)
    session.flush()
    entries = session.exec(select(MealPlanEntry).where(MealPlanEntry.meal_plan_id == meal_plan_id)).all()
    for entry in entries:
        session.add(
            MealPlanEntry(
                meal_plan_id=new_plan.id,
                recipe_id=entry.recipe_id,
                date=entry.date + timedelta(days=7),
                meal_slot=entry.meal_slot,
                servings_planned=entry.servings_planned,
                leftovers_expected=entry.leftovers_expected,
                status="planned",
                notes=entry.notes,
            )
        )
    session.commit()
    session.refresh(new_plan)
    return new_plan


def mark_meal_plan_updated(meal_plan: MealPlan) -> None:
    meal_plan.updated_at = utc_now()
