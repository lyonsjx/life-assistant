from __future__ import annotations

from sqlmodel import Field, Session, SQLModel, select

from ..models import MealPlan, MealPlanEntry, PantryItem, Recipe, RecipeIngredient
from .normalization import format_grocery_quantity, normalize_ingredient_name, normalize_unit


class PlanGroceryListItem(SQLModel):
    ingredient_name: str
    normalized_ingredient_name: str
    quantity: float | None = None
    unit: str | None = None
    grocery_category: str | None = None
    source_recipe_ids: list[int] = Field(default_factory=list)
    source_recipe_titles: list[str] = Field(default_factory=list)
    in_pantry: bool = False
    pantry_quantity: float | None = None
    pantry_unit: str | None = None
    pantry_item_id: int | None = None


class PlanGroceryList(SQLModel):
    meal_plan_id: int
    meal_plan_name: str
    items: list[PlanGroceryListItem] = Field(default_factory=list)


def grocery_key(value: str) -> str:
    normalized = normalize_ingredient_name(value).lower().strip()
    tokens = [token[:-1] if len(token) > 3 and token.endswith("s") else token for token in normalized.split()]
    return " ".join(tokens).strip()


def _pantry_key(item: PantryItem) -> str:
    return grocery_key(item.normalized_name or item.name)


def _pantry_matches(target_key: str, pantry_item: PantryItem) -> bool:
    pantry_key = _pantry_key(pantry_item)
    if not target_key or not pantry_key:
        return False
    if target_key == pantry_key:
        return True
    target_first = target_key.split()[0] if target_key.split() else ""
    pantry_first = pantry_key.split()[0] if pantry_key.split() else ""
    return bool(target_first and target_first == pantry_first and (target_key in pantry_key or pantry_key in target_key))


def find_pantry_match(pantry_items: list[PantryItem], normalized_name: str) -> PantryItem | None:
    target_key = grocery_key(normalized_name)
    for item in pantry_items:
        if _pantry_matches(target_key, item):
            return item
    return None


def build_grocery_list(session: Session, meal_plan_id: int) -> PlanGroceryList:
    meal_plan = session.get(MealPlan, meal_plan_id)
    if meal_plan is None:
        raise ValueError("Meal plan not found.")

    entries = list(session.exec(select(MealPlanEntry).where(MealPlanEntry.meal_plan_id == meal_plan_id)).all())
    recipe_ids = {entry.recipe_id for entry in entries if entry.recipe_id is not None}
    recipes = {recipe.id: recipe for recipe in session.exec(select(Recipe).where(Recipe.id.in_(recipe_ids))).all()} if recipe_ids else {}
    ingredients = (
        list(session.exec(select(RecipeIngredient).where(RecipeIngredient.recipe_id.in_(recipe_ids))).all())
        if recipe_ids
        else []
    )
    ingredients_by_recipe: dict[int, list[RecipeIngredient]] = {}
    for ingredient in ingredients:
        ingredients_by_recipe.setdefault(ingredient.recipe_id, []).append(ingredient)

    aggregates: dict[tuple[str, str | None], dict] = {}
    for entry in entries:
        if entry.recipe_id is None:
            continue
        recipe = recipes.get(entry.recipe_id)
        if recipe is None:
            continue
        multiplier = entry.servings_planned / recipe.servings if recipe.servings else entry.servings_planned
        for ingredient in ingredients_by_recipe.get(recipe.id or 0, []):
            normalized = grocery_key(ingredient.normalized_ingredient_name or ingredient.ingredient_name)
            unit = normalize_unit(ingredient.unit)
            key = (normalized, unit)
            quantity = ingredient.quantity * multiplier if ingredient.quantity is not None else None
            existing = aggregates.get(key)
            if existing is None:
                aggregates[key] = {
                    "ingredient_name": ingredient.ingredient_name,
                    "normalized_ingredient_name": normalized,
                    "quantity": quantity,
                    "unit": unit,
                    "grocery_category": ingredient.grocery_category,
                    "source_recipe_ids": {recipe.id},
                    "source_recipe_titles": {recipe.title},
                }
                continue
            existing["source_recipe_ids"].add(recipe.id)
            existing["source_recipe_titles"].add(recipe.title)
            if existing["quantity"] is not None and quantity is not None:
                existing["quantity"] += quantity
            else:
                existing["quantity"] = existing["quantity"] or quantity

    pantry_items = list(session.exec(select(PantryItem).where(PantryItem.active == True)).all())  # noqa: E712
    list_items: list[PlanGroceryListItem] = []
    for row in sorted(aggregates.values(), key=lambda item: ((item["grocery_category"] or ""), item["ingredient_name"].lower())):
        match = find_pantry_match(pantry_items, row["normalized_ingredient_name"])
        list_items.append(
            PlanGroceryListItem(
                ingredient_name=row["ingredient_name"],
                normalized_ingredient_name=row["normalized_ingredient_name"],
                quantity=row["quantity"],
                unit=row["unit"],
                grocery_category=row["grocery_category"],
                source_recipe_ids=sorted(recipe_id for recipe_id in row["source_recipe_ids"] if recipe_id is not None),
                source_recipe_titles=sorted(row["source_recipe_titles"]),
                in_pantry=match is not None,
                pantry_quantity=match.quantity if match is not None else None,
                pantry_unit=match.unit if match is not None else None,
                pantry_item_id=match.id if match is not None else None,
            )
        )

    return PlanGroceryList(
        meal_plan_id=meal_plan.id or meal_plan_id,
        meal_plan_name=meal_plan.name,
        items=list_items,
    )


def grocery_list_as_checklist(grocery_list: PlanGroceryList) -> str:
    lines = [f"{grocery_list.meal_plan_name} grocery list"]
    current_category: str | None = None
    for item in grocery_list.items:
        if item.grocery_category != current_category:
            current_category = item.grocery_category
            if current_category:
                lines.append("")
                lines.append(f"{current_category}:")
        quantity_text = format_grocery_quantity(item.quantity)
        quantity = f"{quantity_text} " if quantity_text else ""
        unit = f"{item.unit} " if item.unit else ""
        pantry_note = ""
        if item.in_pantry:
            pantry_qty = format_grocery_quantity(item.pantry_quantity)
            pantry_quantity = f"{pantry_qty} " if pantry_qty else ""
            pantry_unit = f"{item.pantry_unit} " if item.pantry_unit else ""
            pantry_note = f" (pantry: {pantry_quantity}{pantry_unit}".rstrip() + ")"
        lines.append(f"- [ ] {quantity}{unit}{item.ingredient_name}{pantry_note}")
    return "\n".join(lines).strip()
