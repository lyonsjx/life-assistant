from __future__ import annotations

from datetime import date, timedelta

from sqlmodel import Session, select

from ..core.audit_log import record_audit_log
from ..core.system_log import record_system_log
from ..models import GroceryList, GroceryListItem, MealPlanEntry, PantryItem, Recipe, RecipeIngredient, utc_now
from .normalization import normalize_ingredient_name, normalize_unit


def _normalized_item_name(name: str, fallback: str = "") -> str:
    return normalize_ingredient_name(name or fallback)


def _find_pantry_item(session: Session, normalized_name: str, unit: str | None = None) -> PantryItem | None:
    unit = normalize_unit(unit)
    exact = session.exec(
        select(PantryItem).where(
            PantryItem.active == True,  # noqa: E712
            PantryItem.normalized_name == normalized_name,
            PantryItem.unit == unit,
        )
    ).first()
    if exact is not None:
        return exact
    same_name = session.exec(
        select(PantryItem).where(
            PantryItem.active == True,  # noqa: E712
            PantryItem.normalized_name == normalized_name,
        )
    ).first()
    if same_name is not None:
        return same_name
    for item in session.exec(select(PantryItem).where(PantryItem.active == True)).all():  # noqa: E712
        pantry_name = item.normalized_name or normalize_ingredient_name(item.name)
        if pantry_name and normalized_name and (pantry_name in normalized_name or normalized_name in pantry_name):
            return item
    return None


def apply_purchase_to_pantry(session: Session, grocery_item: GroceryListItem) -> PantryItem | None:
    if grocery_item.pantry_synced:
        grocery_item.updated_at = utc_now()
        session.add(grocery_item)
        session.commit()
        return _find_pantry_item(session, grocery_item.normalized_ingredient_name, grocery_item.unit)
    normalized_name = _normalized_item_name(grocery_item.normalized_ingredient_name, grocery_item.ingredient_name)
    unit = normalize_unit(grocery_item.unit)
    item = _find_pantry_item(session, normalized_name, unit)
    before = item.model_dump() if item is not None else None
    if item is None:
        item = PantryItem(
            name=grocery_item.ingredient_name,
            normalized_name=normalized_name,
            quantity=grocery_item.quantity,
            unit=unit,
            grocery_category=grocery_item.grocery_category or "Other",
            active=True,
        )
    elif grocery_item.quantity is not None:
        item.quantity = (item.quantity or 0) + grocery_item.quantity
        item.updated_at = utc_now()
    else:
        item.updated_at = utc_now()
    grocery_item.pantry_synced = True
    grocery_item.updated_at = utc_now()
    session.add(item)
    session.add(grocery_item)
    session.commit()
    session.refresh(item)
    session.refresh(grocery_item)
    record_audit_log(
        session,
        actor="user",
        module="meals",
        action="add_grocery_purchase_to_pantry",
        object_type="pantry_item",
        object_id=item.id,
        before=before,
        after={"pantry_item": item.model_dump(), "grocery_list_item_id": grocery_item.id},
    )
    return item


def reverse_purchase_from_pantry(session: Session, grocery_item: GroceryListItem) -> PantryItem | None:
    if not grocery_item.pantry_synced:
        grocery_item.updated_at = utc_now()
        session.add(grocery_item)
        session.commit()
        return None
    item = _find_pantry_item(session, grocery_item.normalized_ingredient_name, grocery_item.unit)
    if item is None:
        grocery_item.pantry_synced = False
        grocery_item.updated_at = utc_now()
        session.add(grocery_item)
        session.commit()
        return None
    before = item.model_dump()
    if grocery_item.quantity is not None:
        item.quantity = max(0, (item.quantity or 0) - grocery_item.quantity)
    item.updated_at = utc_now()
    grocery_item.pantry_synced = False
    grocery_item.updated_at = utc_now()
    session.add(item)
    session.add(grocery_item)
    session.commit()
    session.refresh(item)
    session.refresh(grocery_item)
    record_audit_log(
        session,
        actor="user",
        module="meals",
        action="reverse_grocery_purchase_from_pantry",
        object_type="pantry_item",
        object_id=item.id,
        before=before,
        after={"pantry_item": item.model_dump(), "grocery_list_item_id": grocery_item.id},
    )
    return item


def apply_meal_to_pantry(session: Session, entry: MealPlanEntry) -> None:
    if entry.pantry_synced:
        return
    if entry.recipe_id is None:
        raise ValueError("Meal plan entry has no recipe.")
    recipe = session.get(Recipe, entry.recipe_id)
    if recipe is None:
        raise ValueError("Recipe not found.")
    multiplier = entry.servings_planned / recipe.servings if recipe.servings else entry.servings_planned
    deductions: list[dict] = []
    under_deducted: list[dict] = []
    ingredients = session.exec(select(RecipeIngredient).where(RecipeIngredient.recipe_id == recipe.id)).all()
    for ingredient in ingredients:
        if ingredient.quantity is None:
            continue
        normalized_name = _normalized_item_name(ingredient.normalized_ingredient_name, ingredient.ingredient_name)
        item = _find_pantry_item(session, normalized_name, ingredient.unit)
        if item is None:
            under_deducted.append({"ingredient": ingredient.ingredient_name, "missing": True})
            record_system_log(
                session,
                level="warning",
                module="meals",
                message=f"Pantry under-deducted: ingredient {ingredient.ingredient_name} was missing when meal {recipe.title} was made.",
                details={"meal_plan_entry_id": entry.id, "recipe_id": recipe.id, "ingredient_id": ingredient.id},
            )
            continue
        before_quantity = item.quantity or 0
        amount = ingredient.quantity * multiplier
        item.quantity = max(0, before_quantity - amount)
        item.updated_at = utc_now()
        session.add(item)
        deductions.append({"pantry_item_id": item.id, "ingredient": ingredient.ingredient_name, "deducted": amount, "before": before_quantity, "after": item.quantity})
        if before_quantity - amount < 0:
            under_deducted.append({"ingredient": ingredient.ingredient_name, "before": before_quantity, "needed": amount})
            record_system_log(
                session,
                level="warning",
                module="meals",
                message=f"Pantry under-deducted: ingredient {ingredient.ingredient_name} was already at zero when meal {recipe.title} was made.",
                details={"meal_plan_entry_id": entry.id, "recipe_id": recipe.id, "pantry_item_id": item.id, "needed": amount, "available": before_quantity},
            )
    entry.pantry_synced = True
    entry.updated_at = utc_now()
    session.add(entry)
    session.commit()
    session.refresh(entry)
    record_audit_log(
        session,
        actor="user",
        module="meals",
        action="deduct_meal_from_pantry",
        object_type="meal_plan_entry",
        object_id=entry.id,
        after={"deductions": deductions, "under_deducted": under_deducted},
    )


def list_low_stock_items(session: Session) -> list[PantryItem]:
    items = session.exec(select(PantryItem).where(PantryItem.active == True)).all()  # noqa: E712
    return [item for item in items if item.low_stock_threshold is not None and (item.quantity or 0) <= item.low_stock_threshold]


def _next_draft_grocery_list(session: Session) -> GroceryList:
    grocery_list = session.exec(
        select(GroceryList)
        .where(GroceryList.status == "draft")
        .order_by(GroceryList.week_start_date.desc(), GroceryList.created_at.desc())
    ).first()
    if grocery_list is not None:
        return grocery_list
    today = date.today()
    grocery_list = GroceryList(name="Low-stock pantry list", week_start_date=today - timedelta(days=today.weekday()), status="draft")
    session.add(grocery_list)
    session.commit()
    session.refresh(grocery_list)
    return grocery_list


def add_low_stock_items_to_grocery_list(session: Session, grocery_list_id: int | None = None) -> list[GroceryListItem]:
    grocery_list = session.get(GroceryList, grocery_list_id) if grocery_list_id is not None else _next_draft_grocery_list(session)
    if grocery_list is None:
        raise ValueError("Grocery list not found.")
    added: list[GroceryListItem] = []
    for pantry_item in list_low_stock_items(session):
        existing = session.exec(
            select(GroceryListItem).where(
                GroceryListItem.grocery_list_id == grocery_list.id,
                GroceryListItem.normalized_ingredient_name == pantry_item.normalized_name,
                GroceryListItem.unit == pantry_item.unit,
            )
        ).first()
        if existing is not None:
            continue
        quantity = pantry_item.low_stock_threshold if pantry_item.low_stock_threshold and pantry_item.low_stock_threshold > 0 else 1
        item = GroceryListItem(
            grocery_list_id=grocery_list.id or 0,
            ingredient_name=pantry_item.name,
            normalized_ingredient_name=pantry_item.normalized_name or normalize_ingredient_name(pantry_item.name),
            quantity=quantity,
            unit=pantry_item.unit,
            grocery_category=pantry_item.grocery_category,
            notes="Low-stock pantry item",
        )
        session.add(item)
        session.flush()
        added.append(item)
    session.commit()
    for item in added:
        session.refresh(item)
    if added:
        record_audit_log(
            session,
            actor="system",
            module="meals",
            action="add_low_stock_pantry_to_grocery_list",
            object_type="grocery_list",
            object_id=grocery_list.id,
            after={"item_ids": [item.id for item in added], "grocery_list_id": grocery_list.id},
        )
    return added


def clear_pantry_items(session: Session) -> int:
    items = list(session.exec(select(PantryItem).where(PantryItem.active == True)).all())  # noqa: E712
    cleared = 0
    now = utc_now()
    for item in items:
        item.active = False
        item.updated_at = now
        session.add(item)
        cleared += 1
    session.commit()
    record_audit_log(
        session,
        actor="user",
        module="meals",
        action="reset_pantry",
        object_type="pantry",
        after={"cleared": cleared},
    )
    return cleared
