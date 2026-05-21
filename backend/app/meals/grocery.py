from __future__ import annotations

import json

from sqlmodel import Session, select

from ..core.audit_log import record_audit_log
from ..models import (
    GroceryList,
    GroceryListItem,
    MealPlan,
    MealPlanEntry,
    PantryItem,
    Recipe,
    RecipeIngredient,
    utc_now,
)
from .normalization import format_grocery_quantity, normalize_ingredient_name, normalize_unit, round_grocery_quantity


def pantry_matches(session: Session, normalized_name: str, unit: str | None = None) -> PantryItem | None:
    del unit
    target_name = normalize_ingredient_name(normalized_name)
    pantry_items = session.exec(select(PantryItem).where(PantryItem.active == True)).all()  # noqa: E712
    for item in pantry_items:
        pantry_name = item.normalized_name or normalize_ingredient_name(item.name)
        if pantry_name == target_name:
            return item
        if pantry_name and target_name and (pantry_name in target_name or target_name in pantry_name):
            return item
    return None


def generate_grocery_list_from_meal_plan(
    session: Session,
    meal_plan_id: int,
    *,
    remove_pantry_items: bool = False,
) -> GroceryList:
    meal_plan = session.get(MealPlan, meal_plan_id)
    if meal_plan is None:
        raise ValueError("Meal plan not found.")

    grocery_list = session.exec(select(GroceryList).where(GroceryList.meal_plan_id == meal_plan_id)).first()
    if grocery_list is None:
        grocery_list = GroceryList(
            meal_plan_id=meal_plan_id,
            name=f"{meal_plan.name} Grocery List",
            week_start_date=meal_plan.week_start_date,
            status="draft",
        )
        session.add(grocery_list)
        session.flush()
    else:
        for item in session.exec(select(GroceryListItem).where(GroceryListItem.grocery_list_id == grocery_list.id)).all():
            session.delete(item)
        grocery_list.updated_at = utc_now()
        session.flush()

    aggregates: dict[tuple[str, str | None], dict] = {}
    entries = session.exec(select(MealPlanEntry).where(MealPlanEntry.meal_plan_id == meal_plan_id)).all()
    for entry in entries:
        if entry.recipe_id is None:
            continue
        recipe = session.get(Recipe, entry.recipe_id)
        if recipe is None:
            continue
        multiplier = entry.servings_planned / recipe.servings if recipe.servings else entry.servings_planned
        ingredients = session.exec(select(RecipeIngredient).where(RecipeIngredient.recipe_id == recipe.id)).all()
        for ingredient in ingredients:
            normalized = ingredient.normalized_ingredient_name or normalize_ingredient_name(ingredient.ingredient_name)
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
                }
            else:
                existing["source_recipe_ids"].add(recipe.id)
                if existing["quantity"] is not None and quantity is not None:
                    existing["quantity"] += quantity
                else:
                    existing["quantity"] = existing["quantity"] or quantity

    for row in aggregates.values():
        match = pantry_matches(session, row["normalized_ingredient_name"], row["unit"])
        already_in_pantry = match is not None
        if remove_pantry_items and already_in_pantry:
            continue
        shopping_quantity = round_grocery_quantity(row["quantity"], row["unit"], row["normalized_ingredient_name"])
        session.add(
            GroceryListItem(
                grocery_list_id=grocery_list.id,
                ingredient_name=row["ingredient_name"],
                normalized_ingredient_name=row["normalized_ingredient_name"],
                quantity=shopping_quantity,
                unit=row["unit"],
                grocery_category=row["grocery_category"],
                source_recipe_ids=json.dumps(sorted(row["source_recipe_ids"])),
                already_in_pantry=already_in_pantry,
            )
        )

    session.commit()
    session.refresh(grocery_list)
    record_audit_log(
        session,
        actor="system",
        module="meals",
        action="generate_grocery_list",
        object_type="grocery_list",
        object_id=grocery_list.id,
        after={"meal_plan_id": meal_plan_id, "grocery_list_id": grocery_list.id, "remove_pantry_items": remove_pantry_items},
    )
    return grocery_list


def grocery_list_as_text(session: Session, grocery_list_id: int) -> str:
    grocery_list = session.get(GroceryList, grocery_list_id)
    if grocery_list is None:
        raise ValueError("Grocery list not found.")
    items = list(
        session.exec(
            select(GroceryListItem)
            .where(GroceryListItem.grocery_list_id == grocery_list_id)
            .order_by(GroceryListItem.grocery_category, GroceryListItem.ingredient_name)
        ).all()
    )
    recipe_ids: set[int] = set()
    item_recipe_ids: dict[int, list[int]] = {}
    for item in items:
        try:
            parsed_ids = [int(value) for value in json.loads(item.source_recipe_ids or "[]")]
        except (TypeError, ValueError, json.JSONDecodeError):
            parsed_ids = []
        if item.id is not None:
            item_recipe_ids[item.id] = parsed_ids
        recipe_ids.update(parsed_ids)
    recipe_titles = {
        recipe.id: recipe.title
        for recipe in session.exec(select(Recipe).where(Recipe.id.in_(recipe_ids))).all()
        if recipe.id is not None
    } if recipe_ids else {}
    lines = [grocery_list.name]
    current_category = None
    for item in items:
        if item.grocery_category != current_category:
            current_category = item.grocery_category
            lines.append("")
            lines.append(f"{current_category}:")
        quantity_text = format_grocery_quantity(item.quantity)
        quantity = f"{quantity_text} " if quantity_text else ""
        unit = "" if not item.unit else f"{item.unit} "
        checked = "x" if item.checked else " "
        pantry_note = " (pantry)" if item.already_in_pantry else ""
        source_titles = [recipe_titles[recipe_id] for recipe_id in item_recipe_ids.get(item.id or 0, []) if recipe_id in recipe_titles]
        if len(source_titles) > 3:
            source_note = f" (for {', '.join(source_titles[:3])}, +{len(source_titles) - 3} more)"
        elif source_titles:
            source_note = f" (for {', '.join(source_titles)})"
        else:
            source_note = ""
        lines.append(f"- [{checked}] {quantity}{unit}{item.ingredient_name}{pantry_note}{source_note}")
    return "\n".join(lines).strip()


def add_low_stock_staples_to_grocery_list(session: Session, grocery_list_id: int) -> list[GroceryListItem]:
    grocery_list = session.get(GroceryList, grocery_list_id)
    if grocery_list is None:
        raise ValueError("Grocery list not found.")
    staples = session.exec(
        select(PantryItem).where(
            PantryItem.active == True,  # noqa: E712
            PantryItem.staple == True,  # noqa: E712
        )
    ).all()
    added: list[GroceryListItem] = []
    for staple in staples:
        low_stock = staple.low_stock_threshold is not None and (staple.quantity or 0) <= staple.low_stock_threshold
        if not low_stock:
            continue
        existing = session.exec(
            select(GroceryListItem).where(
                GroceryListItem.grocery_list_id == grocery_list_id,
                GroceryListItem.normalized_ingredient_name == staple.normalized_name,
                GroceryListItem.unit == staple.unit,
            )
        ).first()
        if existing is not None:
            continue
        item = GroceryListItem(
            grocery_list_id=grocery_list_id,
            ingredient_name=staple.name,
            normalized_ingredient_name=staple.normalized_name,
            quantity=staple.low_stock_threshold,
            unit=staple.unit,
            grocery_category=staple.grocery_category,
            notes="Low-stock pantry staple",
        )
        session.add(item)
        session.flush()
        added.append(item)
    session.commit()
    return added
