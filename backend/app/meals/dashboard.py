from __future__ import annotations

from datetime import date, timedelta

from sqlmodel import Session, select

from ..models import (
    GroceryList,
    MealPlan,
    MealPlanEntry,
    MealPrepSession,
    MealsDashboardSummary,
    PantryItem,
    Recipe,
    RecipeImportRun,
    ReviewItem,
    ScheduleRequest,
    ShoppingTrip,
)


def week_start_for(value: date) -> date:
    return value - timedelta(days=value.weekday())


def list_low_stock_items(session: Session) -> list[PantryItem]:
    items = session.exec(select(PantryItem).where(PantryItem.active == True, PantryItem.staple == True)).all()  # noqa: E712
    return [item for item in items if item.low_stock_threshold is not None and (item.quantity or 0) <= item.low_stock_threshold]


def get_meals_dashboard_summary(session: Session, week_start: date | None = None) -> MealsDashboardSummary:
    start = week_start_for(week_start or date.today())
    today = date.today()
    active_plan = session.exec(
        select(MealPlan).where(MealPlan.week_start_date == start, MealPlan.status.in_(["active", "draft"])).order_by(MealPlan.created_at.desc())
    ).first()
    if active_plan is None and week_start is not None:
        active_plan = session.exec(
            select(MealPlan).where(MealPlan.week_start_date == week_start, MealPlan.status.in_(["active", "draft"])).order_by(MealPlan.created_at.desc())
        ).first()
        if active_plan is not None:
            start = active_plan.week_start_date
    upcoming_meals = []
    todays_meals = []
    grocery_list = None
    shopping_trip = None
    meal_prep = None
    if active_plan and active_plan.id:
        upcoming_meals = list(
            session.exec(
                select(MealPlanEntry)
                .where(MealPlanEntry.meal_plan_id == active_plan.id, MealPlanEntry.date >= today)
                .order_by(MealPlanEntry.date, MealPlanEntry.meal_slot)
            ).all()
        )
        todays_meals = [entry for entry in upcoming_meals if entry.date == today]
        grocery_list = session.exec(select(GroceryList).where(GroceryList.meal_plan_id == active_plan.id).order_by(GroceryList.created_at.desc())).first()
        if grocery_list:
            shopping_trip = session.exec(select(ShoppingTrip).where(ShoppingTrip.grocery_list_id == grocery_list.id).order_by(ShoppingTrip.planned_date)).first()
        meal_prep = session.exec(select(MealPrepSession).where(MealPrepSession.meal_plan_id == active_plan.id).order_by(MealPrepSession.planned_date)).first()

    favorites = list(session.exec(select(Recipe).where(Recipe.active == True, Recipe.favorite == True).order_by(Recipe.title).limit(6)).all())  # noqa: E712
    imports = list(session.exec(select(RecipeImportRun).order_by(RecipeImportRun.created_at.desc()).limit(6)).all())
    needing_review = list(session.exec(select(RecipeImportRun).where(RecipeImportRun.status == "needs_review").order_by(RecipeImportRun.created_at.desc())).all())
    review_items = list(session.exec(select(ReviewItem).where(ReviewItem.source_module == "meals", ReviewItem.status == "open").order_by(ReviewItem.created_at.desc())).all())
    schedule_requests = list(session.exec(select(ScheduleRequest).where(ScheduleRequest.source_module == "meals").order_by(ScheduleRequest.created_at.desc()).limit(10)).all())
    shopping_today = session.exec(select(ShoppingTrip).where(ShoppingTrip.planned_date == today).order_by(ShoppingTrip.created_at.desc())).first()
    prep_today = session.exec(select(MealPrepSession).where(MealPrepSession.planned_date == today).order_by(MealPrepSession.created_at.desc())).first()
    return MealsDashboardSummary(
        week_start=start,
        active_meal_plan=active_plan,
        upcoming_planned_meals=upcoming_meals[:10],
        todays_meals=todays_meals,
        grocery_list_status=grocery_list.status if grocery_list else None,
        grocery_list_id=grocery_list.id if grocery_list else None,
        pantry_low_stock_count=len(list_low_stock_items(session)),
        shopping_trip_status=shopping_trip.status if shopping_trip else None,
        meal_prep_status=meal_prep.status if meal_prep else None,
        favorite_recipes=favorites,
        recent_recipe_imports=imports,
        recipes_needing_review=needing_review,
        review_items=review_items,
        schedule_requests=schedule_requests,
        shopping_trip_today=shopping_today,
        meal_prep_today=prep_today,
    )
