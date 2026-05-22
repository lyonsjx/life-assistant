from __future__ import annotations

import importlib
import json
import os
from datetime import datetime, timedelta, timezone
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from ..assistant.openai_client import ai_assistant_available
from ..assistant.safety import scrub_secrets
from ..core.audit_log import record_audit_log
from ..core.feature_flags import is_feature_enabled
from ..core.system_log import record_system_log
from ..database import get_session
from ..models import Recipe, RecipeIngredient, RecipeInstruction, RecipeTag, RecipeTagLink, utc_now
from .meal_type_classifier import infer_meal_type
from .normalization import parse_ingredient_line


router = APIRouter(prefix="/meals/library", tags=["meals"])

BOOTSTRAP_MODEL = "gpt-4.1-mini"
BOOTSTRAP_RATE_LIMIT = timedelta(minutes=1)
_LAST_BOOTSTRAP_SUGGEST_AT: datetime | None = None


class BootstrapCounts(BaseModel):
    breakfast: int = Field(default=7, ge=0, le=20)
    lunch: int = Field(default=5, ge=0, le=20)
    dinner: int = Field(default=10, ge=0, le=30)
    snack: int = Field(default=3, ge=0, le=20)


class BootstrapSuggestRequest(BaseModel):
    high_protein: bool = True
    dietary_restrictions: list[str] = Field(default_factory=list, max_length=12)
    cooking_time_max_minutes: int = Field(default=45, ge=5, le=180)
    preferred_cuisines: list[str] = Field(default_factory=list, max_length=12)
    counts: BootstrapCounts = Field(default_factory=BootstrapCounts)


class BootstrapIngredient(BaseModel):
    name: str = Field(min_length=1, max_length=220)
    quantity: float | None = Field(default=None, ge=0)
    unit: str | None = Field(default=None, max_length=40)


class BootstrapSuggestion(BaseModel):
    title: str = Field(min_length=1, max_length=220)
    meal_type: Literal["breakfast", "lunch", "dinner", "snack"]
    cuisine: str | None = Field(default=None, max_length=100)
    servings: float = Field(default=4, gt=0, le=20)
    prep_minutes: int | None = Field(default=None, ge=0, le=240)
    cook_minutes: int | None = Field(default=None, ge=0, le=240)
    ingredients: list[BootstrapIngredient] = Field(default_factory=list, min_length=1, max_length=40)
    instructions: list[str] = Field(default_factory=list, min_length=1, max_length=30)
    calories_per_serving: float | None = Field(default=None, ge=0)
    protein_grams: float | None = Field(default=None, ge=0)
    carbs_grams: float | None = Field(default=None, ge=0)
    fat_grams: float | None = Field(default=None, ge=0)
    fiber_grams: float | None = Field(default=None, ge=0)


class BootstrapSuggestionPayload(BaseModel):
    suggestions: list[BootstrapSuggestion] = Field(default_factory=list, max_length=60)


class BootstrapAcceptRequest(BaseModel):
    suggestions: list[BootstrapSuggestion] = Field(min_length=1, max_length=60)


class BootstrapAcceptResponse(BaseModel):
    recipe_ids: list[int] = Field(default_factory=list)
    imported_count: int = 0


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _bootstrap_prompt(request: BootstrapSuggestRequest) -> str:
    total = request.counts.breakfast + request.counts.lunch + request.counts.dinner + request.counts.snack
    return f"""You are expanding one person's practical recipe library for weekly meal planning.
Generate exactly {total} complete recipes, distributed by meal_type exactly as requested:
breakfast={request.counts.breakfast}, lunch={request.counts.lunch}, dinner={request.counts.dinner}, snack={request.counts.snack}.

Constraints:
- High protein preferred: {request.high_protein}
- Max total cooking time: {request.cooking_time_max_minutes} minutes
- Dietary restrictions: {request.dietary_restrictions or ["none"]}
- Preferred cuisines: {request.preferred_cuisines or ["any"]}

Return only JSON shaped like:
{{"suggestions":[{{"title":"...","meal_type":"breakfast|lunch|dinner|snack","cuisine":"...","servings":4,"prep_minutes":10,"cook_minutes":20,"ingredients":[{{"name":"chicken breast","quantity":1,"unit":"lb"}}],"instructions":["..."],"calories_per_serving":500,"protein_grams":35,"carbs_grams":45,"fat_grams":18,"fiber_grams":8}}]}}.

Rules:
- No URLs, no scraped source names, no image fields.
- Recipes must be realistic, fully cookable, and not duplicates of each other.
- Ingredients should be grocery-list friendly: plain names, numeric quantities when possible, conventional units.
- Instructions should be concise, ordered steps.
- Match the requested meal_type. Do not put oatmeal, yogurt, smoothies, pancakes, or egg breakfasts in dinner.
- Prefer repeatable everyday food over novelty."""


def _usage_details(response: Any, model_name: str) -> dict[str, Any]:
    usage = getattr(response, "usage", None)
    return {
        "model": model_name,
        "prompt_tokens": getattr(usage, "prompt_tokens", None),
        "completion_tokens": getattr(usage, "completion_tokens", None),
        "total_tokens": getattr(usage, "total_tokens", None),
    }


def _call_openai_recipe_bootstrap(request: BootstrapSuggestRequest) -> tuple[dict[str, Any], dict[str, Any]]:
    if not ai_assistant_available():
        raise RuntimeError("OPENAI_API_KEY is not configured.")
    try:
        openai_module = importlib.import_module("openai")
    except ImportError as exc:  # pragma: no cover - depends on local optional package.
        raise RuntimeError("The openai Python package is not installed.") from exc

    model_name = os.environ.get("RECIPE_BOOTSTRAP_MODEL") or BOOTSTRAP_MODEL
    client = openai_module.OpenAI(api_key=os.environ.get("OPENAI_API_KEY"))
    response = client.chat.completions.create(  # pragma: no cover - exercised only with optional API key.
        model=model_name,
        messages=[
            {
                "role": "system",
                "content": "Return only valid JSON. Do not include URLs or sources. Do not include prose outside JSON.",
            },
            {"role": "user", "content": json.dumps({"request": request.model_dump(), "prompt": _bootstrap_prompt(request)}, default=str)},
        ],
        response_format={"type": "json_object"},
    )
    content = response.choices[0].message.content or "{}"
    parsed = json.loads(content)
    if not isinstance(parsed, dict):
        raise RuntimeError("OpenAI response was not a JSON object.")
    return scrub_secrets(parsed), _usage_details(response, model_name)


def _bootstrap_tags_for_suggestion(suggestion: BootstrapSuggestion, restrictions: list[str] | None = None) -> list[tuple[str, str]]:
    tags: list[tuple[str, str]] = []
    if (suggestion.protein_grams or 0) >= 25:
        tags.append(("high protein", "goal"))
    total_minutes = (suggestion.prep_minutes or 0) + (suggestion.cook_minutes or 0)
    if total_minutes and total_minutes <= 30:
        tags.append(("quick meals", "prep_style"))
    if suggestion.cuisine:
        tags.append((suggestion.cuisine.strip().lower(), "cuisine"))
    for restriction in restrictions or []:
        cleaned = restriction.strip().lower()
        if cleaned:
            tags.append((cleaned, "diet"))
    return tags


def _add_recipe_tag(session: Session, recipe_id: int, name: str, tag_type: str) -> None:
    cleaned = " ".join(name.lower().strip().split())
    if not cleaned:
        return
    tag = session.exec(select(RecipeTag).where(RecipeTag.name == cleaned)).first()
    if tag is None:
        tag = RecipeTag(name=cleaned, tag_type=tag_type)
        session.add(tag)
        session.flush()
    existing = session.exec(select(RecipeTagLink).where(RecipeTagLink.recipe_id == recipe_id, RecipeTagLink.tag_id == tag.id)).first()
    if existing is None:
        session.add(RecipeTagLink(recipe_id=recipe_id, tag_id=tag.id))


def _resolved_meal_type(suggestion: BootstrapSuggestion) -> str:
    inferred = infer_meal_type(
        suggestion.title,
        [ingredient.name for ingredient in suggestion.ingredients],
        {suggestion.meal_type, suggestion.cuisine or ""},
    )
    if inferred != suggestion.meal_type and inferred != "dinner":
        return inferred
    return suggestion.meal_type


def _persist_bootstrap_suggestion(session: Session, suggestion: BootstrapSuggestion) -> Recipe:
    meal_type = _resolved_meal_type(suggestion)
    recipe = Recipe(
        title=suggestion.title,
        source_type="ai_bootstrap",
        servings=suggestion.servings,
        prep_minutes=suggestion.prep_minutes,
        cook_minutes=suggestion.cook_minutes,
        total_minutes=(suggestion.prep_minutes or 0) + (suggestion.cook_minutes or 0) or None,
        cuisine=suggestion.cuisine,
        meal_type=meal_type,
        calories_per_serving=suggestion.calories_per_serving,
        protein_grams=suggestion.protein_grams,
        carbs_grams=suggestion.carbs_grams,
        fat_grams=suggestion.fat_grams,
        fiber_grams=suggestion.fiber_grams,
        user_status="imported",
        imported_at=utc_now(),
        active=True,
    )
    session.add(recipe)
    session.flush()
    for ingredient in suggestion.ingredients:
        line = " ".join(str(part) for part in [ingredient.quantity, ingredient.unit, ingredient.name] if part not in {None, ""})
        parsed = parse_ingredient_line(line)
        session.add(
            RecipeIngredient(
                recipe_id=recipe.id,
                ingredient_name=ingredient.name,
                normalized_ingredient_name=parsed.normalized_name,
                quantity=ingredient.quantity,
                unit=parsed.unit or ingredient.unit,
                preparation_note=parsed.preparation_note,
                grocery_category=parsed.grocery_category,
            )
        )
    for index, instruction in enumerate(suggestion.instructions, start=1):
        session.add(RecipeInstruction(recipe_id=recipe.id, step_number=index, instruction_text=instruction.strip()))
    for tag_name, tag_type in _bootstrap_tags_for_suggestion(suggestion):
        _add_recipe_tag(session, recipe.id or 0, tag_name, tag_type)
    return recipe


def _require_bootstrap_enabled(session: Session) -> None:
    if not is_feature_enabled(session, "ai_assistant_enabled", default=True):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="AI assistant features are disabled.")


@router.post("/bootstrap-suggest", response_model=list[BootstrapSuggestion])
def suggest_recipe_library_bootstrap(request: BootstrapSuggestRequest, session: Session = Depends(get_session)) -> list[BootstrapSuggestion]:
    global _LAST_BOOTSTRAP_SUGGEST_AT
    _require_bootstrap_enabled(session)
    now = _now()
    if _LAST_BOOTSTRAP_SUGGEST_AT and now - _LAST_BOOTSTRAP_SUGGEST_AT < BOOTSTRAP_RATE_LIMIT:
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail="Recipe bootstrap suggestions can run once per minute.")
    try:
        raw, usage = _call_openai_recipe_bootstrap(request)
        payload = BootstrapSuggestionPayload.model_validate(raw)
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"Recipe bootstrap response was not usable: {exc}") from exc
    _LAST_BOOTSTRAP_SUGGEST_AT = now
    record_system_log(
        session,
        level="info",
        module="meals",
        message="Recipe library bootstrap suggestions generated",
        details={**usage, "suggestions": len(payload.suggestions)},
    )
    return payload.suggestions


@router.post("/bootstrap-accept", response_model=BootstrapAcceptResponse)
def accept_recipe_library_bootstrap(request: BootstrapAcceptRequest, session: Session = Depends(get_session)) -> BootstrapAcceptResponse:
    _require_bootstrap_enabled(session)
    created: list[Recipe] = []
    for suggestion in request.suggestions:
        created.append(_persist_bootstrap_suggestion(session, suggestion))
    session.commit()
    for recipe in created:
        session.refresh(recipe)
    recipe_ids = [recipe.id for recipe in created if recipe.id is not None]
    record_audit_log(
        session,
        actor="user",
        module="meals",
        action="bootstrap_recipe_library",
        object_type="recipe",
        object_id=None,
        after={"recipe_ids": recipe_ids, "count": len(recipe_ids)},
    )
    return BootstrapAcceptResponse(recipe_ids=recipe_ids, imported_count=len(recipe_ids))
