from __future__ import annotations

from datetime import date, timedelta

from sqlmodel import Session, select

from ..core.audit_log import record_audit_log
from ..core.review_queue import create_review_item
from ..models import (
    MealMacroTargetComparison,
    MealMacroTotals,
    MealPlan,
    MealPlanEntry,
    MealPlanGenerateRequest,
    Recipe,
    RecipeTag,
    RecipeTagLink,
    ReviewItem,
    UserProfile,
    WeeklyMealMacroTotals,
    utc_now,
)
from .pantry import expiring_ingredient_names
from .recipe_recommendations import recipe_ingredient_names_by_recipe, score_recipe


MEAL_SLOT_ORDER = ["breakfast", "lunch", "dinner", "snack"]
MEAL_SLOT_TARGETS = {"breakfast": 7, "lunch": 7, "dinner": 7, "snack": 7}
RECENT_PLAN_PENALTY = 50
MACRO_KEYS = ("calories", "protein_g", "carbs_g", "fat_g")


def _rounded_macro(value: float) -> float:
    return round(value, 2)


def _add_macro_amount(totals: MealMacroTotals, key: str, amount: float) -> None:
    setattr(totals, key, _rounded_macro(float(getattr(totals, key)) + amount))


def _recipe_macro_amounts(recipe: Recipe, servings_planned: float) -> dict[str, float]:
    return {
        "calories": (recipe.calories_per_serving or 0) * servings_planned,
        "protein_g": (recipe.protein_grams or 0) * servings_planned,
        "carbs_g": (recipe.carbs_grams or 0) * servings_planned,
        "fat_g": (recipe.fat_grams or 0) * servings_planned,
    }


def _profile_macro_targets(profile: UserProfile | None) -> dict[str, float] | None:
    if profile is None:
        return None
    raw_targets = {
        "calories": profile.calories_target,
        "protein_g": profile.protein_target_g,
        "carbs_g": profile.carbs_target_g,
        "fat_g": profile.fat_target_g,
    }
    if any(value is None or value <= 0 for value in raw_targets.values()):
        return None
    return {key: float(value) * 7 for key, value in raw_targets.items() if value is not None}


def macro_target_comparison(actual: float, target: float) -> MealMacroTargetComparison:
    return MealMacroTargetComparison(
        actual=_rounded_macro(actual),
        target=_rounded_macro(target),
        percent_of_target=_rounded_macro((actual / target) * 100) if target else 0,
        deficit_or_surplus=_rounded_macro(actual - target),
    )


def meal_plan_macro_rollup(
    session: Session,
    meal_plan: MealPlan,
    entries: list[MealPlanEntry] | None = None,
) -> tuple[dict[str, MealMacroTotals], WeeklyMealMacroTotals]:
    if entries is None:
        entries = list(session.exec(select(MealPlanEntry).where(MealPlanEntry.meal_plan_id == meal_plan.id)).all())
    daily_macros = {str(meal_plan.week_start_date + timedelta(days=offset)): MealMacroTotals() for offset in range(7)}
    recipe_ids = {entry.recipe_id for entry in entries if entry.recipe_id is not None}
    recipes = {
        recipe.id: recipe
        for recipe in session.exec(select(Recipe).where(Recipe.id.in_(recipe_ids))).all()
    } if recipe_ids else {}
    weekly = WeeklyMealMacroTotals()
    for entry in entries:
        if entry.recipe_id is None:
            continue
        recipe = recipes.get(entry.recipe_id)
        if recipe is None:
            continue
        day_key = str(entry.date)
        day_totals = daily_macros.setdefault(day_key, MealMacroTotals())
        for key, amount in _recipe_macro_amounts(recipe, entry.servings_planned).items():
            _add_macro_amount(day_totals, key, amount)
            _add_macro_amount(weekly, key, amount)

    profile = session.exec(select(UserProfile).order_by(UserProfile.id)).first()
    targets = _profile_macro_targets(profile)
    if targets is not None:
        weekly.targets_configured = True
        weekly.vs_target = {
            key: macro_target_comparison(float(getattr(weekly, key)), target)
            for key, target in targets.items()
        }
    return daily_macros, weekly


def append_plan_warning(meal_plan: MealPlan, warning: str) -> None:
    existing = meal_plan.notes or ""
    if warning in existing:
        return
    meal_plan.notes = f"{existing}\n{warning}".strip()


def recently_planned_recipe_ids(session: Session, week_start: date, *, lookback_days: int = 14) -> set[int]:
    start = week_start - timedelta(days=lookback_days)
    entries = session.exec(
        select(MealPlanEntry)
        .where(
            MealPlanEntry.date >= start,
            MealPlanEntry.date < week_start,
            MealPlanEntry.recipe_id.is_not(None),
        )
    ).all()
    return {entry.recipe_id for entry in entries if entry.recipe_id is not None}


def slot_recipe_count(recipes: list[Recipe], slot: str) -> int:
    return len({recipe.id for recipe in recipes if recipe.meal_type == slot and recipe.id is not None})


def create_meal_slot_gap_review_item(session: Session, meal_plan: MealPlan, slot: str, available_count: int) -> None:
    title = f"Need more {slot} recipes — only {available_count} available"
    existing = session.exec(
        select(ReviewItem).where(
            ReviewItem.source_module == "meals",
            ReviewItem.source_object_type == "meal_plan_gap",
            ReviewItem.source_object_id == meal_plan.id,
            ReviewItem.title == title,
            ReviewItem.status == "open",
        )
    ).first()
    if existing is not None:
        return
    create_review_item(
        session,
        source_module="meals",
        source_object_type="meal_plan_gap",
        source_object_id=meal_plan.id,
        title=title,
        description=f"Import more {slot} recipes so autopilot can fill this slot without pulling from the wrong meal type.",
        severity="warning",
        action_url="/meals/recipes",
    )


def create_gap_entry(session: Session, meal_plan: MealPlan, slot: str, target_date: date, available_count: int) -> None:
    note = f"No matching recipes for this slot — import more {slot} recipes."
    session.add(
        MealPlanEntry(
            meal_plan_id=meal_plan.id,
            recipe_id=None,
            date=target_date,
            meal_slot=slot,
            servings_planned=1,
            status="needs_recipe",
            notes=note,
        )
    )
    append_plan_warning(meal_plan, note)
    create_meal_slot_gap_review_item(session, meal_plan, slot, available_count)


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
    recent_ids = recently_planned_recipe_ids(session, request.week_start_date)
    recipe_cursor = 0
    warnings: list[str] = []
    for slot in MEAL_SLOT_ORDER:
        available_count = slot_recipe_count(recipes, slot)
        if counts[slot] and available_count == 0:
            create_meal_slot_gap_review_item(session, meal_plan, slot, available_count)
        if available_count and counts[slot] > available_count:
            warning = f"Repeated {slot} recipes because only {available_count} {slot} recipes are available."
            warnings.append(warning)
            append_plan_warning(meal_plan, warning)
        for offset in range(counts[slot]):
            target_date = request.week_start_date + timedelta(days=offset % 7)
            recipe = pick_recipe(
                recipes,
                slot,
                used_ids if request.avoid_repeated_recipes else set(),
                recipe_cursor,
                recent_recipe_ids=recent_ids,
            )
            recipe_cursor += 1
            if recipe is None:
                create_gap_entry(session, meal_plan, slot, target_date, available_count)
                continue
            if request.avoid_repeated_recipes and recipe.id in used_ids:
                warning = f"Repeated '{recipe.title}' because only {available_count} {slot} recipes are available."
                warnings.append(warning)
                append_plan_warning(meal_plan, warning)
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
                    date=target_date,
                    meal_slot=slot,
                    servings_planned=recipe.servings,
                    leftovers_expected=slot in {"lunch", "dinner"} and recipe.meal_type == "meal_prep",
                )
            )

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
    expiring_names = expiring_ingredient_names(session)
    ingredient_lookup = recipe_ingredient_names_by_recipe(session, {recipe.id for recipe in matched if recipe.id is not None})
    scored: list[tuple[Recipe, float]] = []
    for recipe in matched:
        score, _ = score_recipe(
            recipe,
            max_cooking_time=request.max_cooking_time,
            exploration_ratio=request.exploration_ratio,
            expiring_names=expiring_names,
            recipe_ingredient_names=ingredient_lookup.get(recipe.id or 0, set()),
        )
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


def pick_recipe(
    recipes: list[Recipe],
    slot: str,
    used_ids: set[int],
    start_index: int,
    *,
    recent_recipe_ids: set[int] | None = None,
    skip_recipe_ids: set[int] | None = None,
) -> Recipe | None:
    recent_recipe_ids = recent_recipe_ids or set()
    skip_recipe_ids = skip_recipe_ids or set()
    candidates = [recipe for recipe in recipes if recipe.meal_type == slot and recipe.id not in skip_recipe_ids]
    if not candidates:
        return None

    def scored(recipe: Recipe) -> tuple[float, str]:
        return (-effective_recipe_score(recipe, recent_recipe_ids), recipe.title.lower())

    ordered = sorted(candidates, key=scored)
    unused = [recipe for recipe in ordered if recipe.id not in used_ids]
    pool = unused or ordered
    return pool[start_index % len(pool)] if pool else None


def effective_recipe_score(recipe: Recipe, recent_recipe_ids: set[int] | None = None) -> float:
    score = float(recipe.recommendation_score or 0)
    if recipe.id in (recent_recipe_ids or set()):
        score -= RECENT_PLAN_PENALTY
    return score


def meal_entry_swap_options(session: Session, meal_plan: MealPlan, entry: MealPlanEntry, *, limit: int = 3) -> list[tuple[Recipe, float]]:
    recipes = filter_recipes(session, MealPlanGenerateRequest(week_start_date=meal_plan.week_start_date))
    recent_ids = recently_planned_recipe_ids(session, meal_plan.week_start_date)
    plan_entries = list(session.exec(select(MealPlanEntry).where(MealPlanEntry.meal_plan_id == meal_plan.id)).all())
    used_ids = {
        existing.recipe_id
        for existing in plan_entries
        if existing.id != entry.id and existing.recipe_id is not None
    }
    skip_ids = {entry.recipe_id} if entry.recipe_id is not None else set()
    options: list[tuple[Recipe, float]] = []
    for _ in range(limit):
        recipe = pick_recipe(
            recipes,
            entry.meal_slot,
            used_ids,
            0,
            recent_recipe_ids=recent_ids,
            skip_recipe_ids=skip_ids,
        )
        if recipe is None or recipe.id is None:
            break
        options.append((recipe, effective_recipe_score(recipe, recent_ids)))
        skip_ids.add(recipe.id)
    return options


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
