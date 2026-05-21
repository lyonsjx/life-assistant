from __future__ import annotations

from pydantic import BaseModel, Field
from sqlmodel import Session, select

from ..core.audit_log import record_audit_log
from ..models import Recipe, RecipeIngredient, RecipeTag, RecipeTagLink, utc_now
from .meal_type_classifier import infer_meal_type


class MealTypeReclassificationChange(BaseModel):
    recipe_id: int
    title: str
    old_meal_type: str | None = None
    new_meal_type: str


class MealTypeReclassificationResult(BaseModel):
    dry_run: bool = False
    scanned: int = 0
    changed: int = 0
    changes: list[MealTypeReclassificationChange] = Field(default_factory=list)


def _recipe_tags(session: Session) -> dict[int | None, set[str]]:
    tags = {tag.id: tag.name for tag in session.exec(select(RecipeTag)).all()}
    lookup: dict[int | None, set[str]] = {}
    for link in session.exec(select(RecipeTagLink)).all():
        lookup.setdefault(link.recipe_id, set()).add(tags.get(link.tag_id, ""))
    return lookup


def infer_recipe_meal_type(session: Session, recipe: Recipe, *, tag_lookup: dict[int | None, set[str]] | None = None) -> str:
    ingredients = list(
        session.exec(
            select(RecipeIngredient)
            .where(RecipeIngredient.recipe_id == recipe.id)
            .order_by(RecipeIngredient.id)
        ).all()
    )
    tags = (tag_lookup or _recipe_tags(session)).get(recipe.id, set())
    ingredient_lines = [ingredient.ingredient_name for ingredient in ingredients]
    return infer_meal_type(recipe.title, ingredient_lines, tags)


def reclassify_existing_recipes(session: Session, *, dry_run: bool = False) -> MealTypeReclassificationResult:
    recipes = list(
        session.exec(
            select(Recipe)
            .where(Recipe.active == True)  # noqa: E712
            .order_by(Recipe.title)
        ).all()
    )
    tag_lookup = _recipe_tags(session)
    result = MealTypeReclassificationResult(dry_run=dry_run, scanned=len(recipes))
    for recipe in recipes:
        inferred = infer_recipe_meal_type(session, recipe, tag_lookup=tag_lookup)
        current = recipe.meal_type or "dinner"
        if current == inferred:
            continue
        change = MealTypeReclassificationChange(
            recipe_id=recipe.id or 0,
            title=recipe.title,
            old_meal_type=recipe.meal_type,
            new_meal_type=inferred,
        )
        result.changes.append(change)
        if dry_run:
            continue
        before = recipe.model_dump()
        recipe.meal_type = inferred
        recipe.updated_at = utc_now()
        session.add(recipe)
        record_audit_log(
            session,
            actor="system",
            module="meals",
            action="reclassify_recipe_meal_type",
            object_type="recipe",
            object_id=recipe.id,
            before=before,
            after={"meal_type": inferred, "title": recipe.title},
        )
    result.changed = len(result.changes)
    if not dry_run:
        session.commit()
    return result
