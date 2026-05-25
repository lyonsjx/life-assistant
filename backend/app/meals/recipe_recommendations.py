from __future__ import annotations

import json
from datetime import date, timedelta

from sqlmodel import Session, select

from ..core.audit_log import record_audit_log
from ..models import Recipe, RecipeIngredient, RecipeRecommendation, RecipeRecommendationGenerateRequest, RecipeRecommendationRun, utc_now
from .normalization import normalize_ingredient_name
from .pantry import expiring_ingredient_names


def recipe_ingredient_names_by_recipe(session: Session, recipe_ids: set[int]) -> dict[int, set[str]]:
    if not recipe_ids:
        return {}
    lookup: dict[int, set[str]] = {}
    ingredients = session.exec(select(RecipeIngredient).where(RecipeIngredient.recipe_id.in_(recipe_ids))).all()
    for ingredient in ingredients:
        name = ingredient.normalized_ingredient_name or normalize_ingredient_name(ingredient.ingredient_name)
        if name:
            lookup.setdefault(ingredient.recipe_id, set()).add(name)
    return lookup


def score_recipe(
    recipe: Recipe,
    *,
    meal_type: str | None = None,
    max_cooking_time: int | None = None,
    exploration_ratio: float = 0.25,
    expiring_names: set[str] | None = None,
    recipe_ingredient_names: set[str] | None = None,
) -> tuple[float, dict[str, list[str]]]:
    positive: list[str] = []
    negative: list[str] = []
    if recipe.do_not_suggest or not recipe.active or recipe.user_status == "archived":
        return 0, {"positive": positive, "negative": ["do not suggest or archived"]}
    score = 35.0
    if recipe.favorite:
        score += 18
        positive.append("favorite")
    if recipe.average_overall_rating is not None:
        rating_points = recipe.average_overall_rating * 8
        score += rating_points
        positive.append(f"{recipe.average_overall_rating:g}/5 overall rating")
    if recipe.average_taste_rating is not None and recipe.average_taste_rating >= 4:
        score += 8
        positive.append("high taste rating")
    if recipe.average_ease_rating is not None and recipe.average_ease_rating >= 4:
        score += 6
        positive.append("easy to make")
    if recipe.average_meal_prep_rating is not None and recipe.average_meal_prep_rating >= 4:
        score += 5
        positive.append("meal prep friendly")
    if recipe.would_make_again_score is not None:
        score += recipe.would_make_again_score * 16
        if recipe.would_make_again_score >= 0.75:
            positive.append("make-again feedback")
        elif recipe.would_make_again_score <= 0.25:
            negative.append("low make-again feedback")
            score -= 15
    if recipe.thumbs_up_count or recipe.thumbs_down_count:
        days_since_rating = (date.today() - recipe.last_rated_at.date()).days if recipe.last_rated_at is not None else 0
        rating_decay = max(0.0, 1 - (max(0, days_since_rating) / 90))
        rating_bonus = ((recipe.thumbs_up_count * 15) - (recipe.thumbs_down_count * 40)) * rating_decay
        score += rating_bonus
        if recipe.thumbs_up_count:
            positive.append(f"{recipe.thumbs_up_count} thumbs-up")
        if recipe.thumbs_down_count:
            negative.append(f"{recipe.thumbs_down_count} thumbs-down")
    if recipe.user_status in {"candidate", "imported"} and recipe.times_made == 0:
        score += max(0, min(20, exploration_ratio * 40))
        positive.append("untried candidate")
    if recipe.times_skipped >= 2:
        penalty = min(18, recipe.times_skipped * 5)
        score -= penalty
        negative.append("skipped repeatedly")
    if recipe.last_made_at is not None and recipe.last_made_at.date() >= date.today() - timedelta(days=14):
        score -= 8
        negative.append("made recently")
    if meal_type and recipe.meal_type == meal_type:
        score += 8
        positive.append(f"matches {meal_type.replace('_', ' ')}")
    elif meal_type and recipe.meal_type not in {meal_type, "other", "unknown"}:
        score -= 6
        negative.append("different meal type")
    if max_cooking_time and recipe.total_minutes and recipe.total_minutes > max_cooking_time:
        score -= 15
        negative.append("longer than requested")
    if recipe.total_minutes is not None and recipe.total_minutes <= 30:
        score += 4
        positive.append("quick meal")
    if expiring_names and recipe_ingredient_names:
        matches = {
            ingredient_name
            for ingredient_name in recipe_ingredient_names
            for expiring_name in expiring_names
            if ingredient_name == expiring_name or ingredient_name in expiring_name or expiring_name in ingredient_name
        }
        if matches:
            score += 25 * len(matches)
            positive.append(f"uses {len(matches)} expiring pantry item{'s' if len(matches) != 1 else ''}")
    if recipe.needs_modification:
        score -= 4
        negative.append("needs modification notes")
    return max(0, round(score, 2)), {"positive": positive, "negative": negative}


def generate_recipe_recommendations(session: Session, request: RecipeRecommendationGenerateRequest) -> RecipeRecommendationRun:
    filters = request.model_dump(mode="json")
    recipes = list(session.exec(select(Recipe).where(Recipe.active == True).order_by(Recipe.title)).all())  # noqa: E712
    expiring_names = expiring_ingredient_names(session)
    ingredient_lookup = recipe_ingredient_names_by_recipe(session, {recipe.id for recipe in recipes if recipe.id is not None})
    scored: list[tuple[Recipe, float, dict[str, list[str]]]] = []
    for recipe in recipes:
        if not request.include_untried_recipes and recipe.times_made == 0:
            continue
        score, reasons = score_recipe(
            recipe,
            meal_type=request.meal_type,
            max_cooking_time=request.max_cooking_time,
            exploration_ratio=request.exploration_ratio,
            expiring_names=expiring_names,
            recipe_ingredient_names=ingredient_lookup.get(recipe.id or 0, set()),
        )
        recipe.recommendation_score = score
        recipe.updated_at = utc_now()
        session.add(recipe)
        if score > 0:
            scored.append((recipe, score, reasons))
    scored.sort(key=lambda item: (-item[1], item[0].title.lower()))
    run = RecipeRecommendationRun(
        week_start_date=request.week_start_date,
        status="completed",
        candidate_count=len(recipes),
        recommended_count=min(request.limit, len(scored)),
        filters_json=json.dumps(filters, sort_keys=True),
    )
    session.add(run)
    session.flush()
    for recipe, score, reasons in scored[: request.limit]:
        session.add(
            RecipeRecommendation(
                recommendation_run_id=run.id,
                recipe_id=recipe.id,
                meal_type=request.meal_type or recipe.meal_type,
                recommendation_score=score,
                reason_json=json.dumps(reasons, sort_keys=True),
                status="suggested",
            )
        )
    session.commit()
    session.refresh(run)
    record_audit_log(session, actor="system", module="meals", action="generate_recipe_recommendations", object_type="recipe_recommendation_run", object_id=run.id, after={"recommended_count": run.recommended_count})
    return run
