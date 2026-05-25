from __future__ import annotations

from datetime import date

from sqlmodel import Session, select

from ..core.audit_log import record_audit_log
from ..core.review_queue import create_review_item
from ..models import MealPlanEntry, Recipe, RecipeFeedback, RecipeFeedbackCreate, RecipeFeedbackUpdate, utc_now


RATING_FIELDS = [
    "overall_rating",
    "taste_rating",
    "ease_rating",
    "satiety_rating",
    "meal_prep_rating",
    "cost_rating",
]


def _entry_rating_timestamp(entry: MealPlanEntry):
    value = entry.updated_at or entry.created_at
    return value.replace(tzinfo=None) if value is not None else utc_now().replace(tzinfo=None)


def create_recipe_feedback(session: Session, payload: RecipeFeedbackCreate) -> RecipeFeedback:
    recipe = session.get(Recipe, payload.recipe_id)
    if recipe is None:
        raise ValueError("Recipe not found.")
    feedback = RecipeFeedback.model_validate(payload)
    if feedback.date_made is None:
        feedback.date_made = date.today()
    session.add(feedback)
    session.commit()
    session.refresh(feedback)
    if feedback.meal_plan_entry_id is not None:
        entry = session.get(MealPlanEntry, feedback.meal_plan_entry_id)
        if entry is not None:
            entry.feedback_id = feedback.id
            entry.was_made = True
            entry.was_skipped = False
            entry.status = "made"
            entry.made_at = utc_now()
            entry.updated_at = utc_now()
            session.add(entry)
    update_recipe_feedback_aggregates(session, recipe.id)
    record_audit_log(session, actor="user", module="meals", action="create_recipe_feedback", object_type="recipe_feedback", object_id=feedback.id, after=feedback.model_dump())
    return feedback


def update_recipe_feedback(session: Session, feedback_id: int, update: RecipeFeedbackUpdate) -> RecipeFeedback:
    feedback = session.get(RecipeFeedback, feedback_id)
    if feedback is None:
        raise ValueError("Recipe feedback not found.")
    before = feedback.model_dump()
    for field, value in update.model_dump(exclude_unset=True).items():
        setattr(feedback, field, value)
    feedback.updated_at = utc_now()
    session.add(feedback)
    session.commit()
    session.refresh(feedback)
    update_recipe_feedback_aggregates(session, feedback.recipe_id)
    record_audit_log(session, actor="user", module="meals", action="update_recipe_feedback", object_type="recipe_feedback", object_id=feedback.id, before=before, after=feedback.model_dump())
    return feedback


def update_recipe_feedback_aggregates(session: Session, recipe_id: int) -> Recipe:
    recipe = session.get(Recipe, recipe_id)
    if recipe is None:
        raise ValueError("Recipe not found.")
    feedback_items = list(session.exec(select(RecipeFeedback).where(RecipeFeedback.recipe_id == recipe_id)).all())
    for rating_field in RATING_FIELDS:
        values = [getattr(item, rating_field) for item in feedback_items if getattr(item, rating_field) is not None]
        setattr(recipe, f"average_{rating_field.removesuffix('_rating')}_rating", round(sum(values) / len(values), 2) if values else None)
    make_again_values = [item.would_make_again for item in feedback_items if item.would_make_again]
    if make_again_values:
        score = sum({"yes": 1.0, "maybe": 0.5, "no": 0.0}.get(str(value).lower(), 0.5) for value in make_again_values) / len(make_again_values)
        recipe.would_make_again_score = round(score, 2)
    recipe.times_made = len(feedback_items)
    if feedback_items:
        recipe.user_status = "rated"
        recipe.last_made_at = max(item.created_at for item in feedback_items)
    recipe.needs_modification = any(item.would_modify for item in feedback_items)
    recipe.updated_at = utc_now()
    session.add(recipe)
    session.commit()
    session.refresh(recipe)
    return recipe


def update_recipe_rating_aggregates(session: Session, recipe_id: int) -> Recipe:
    recipe = session.get(Recipe, recipe_id)
    if recipe is None:
        raise ValueError("Recipe not found.")
    entries = list(session.exec(select(MealPlanEntry).where(MealPlanEntry.recipe_id == recipe_id, MealPlanEntry.rating != None)).all())  # noqa: E711
    recipe.thumbs_up_count = len([entry for entry in entries if entry.rating == 1])
    recipe.thumbs_down_count = len([entry for entry in entries if entry.rating == -1])
    last_entry = max(entries, key=_entry_rating_timestamp, default=None)
    recipe.last_rated_at = (last_entry.updated_at or last_entry.created_at) if last_entry is not None else None
    recipe.updated_at = utc_now()
    session.add(recipe)
    session.flush()
    if recipe.thumbs_down_count >= 3:
        create_review_item(
            session,
            source_module="meals",
            source_object_type="recipe_rating",
            source_object_id=recipe.id,
            title=f"Consider deactivating: {recipe.title} — rated down {recipe.thumbs_down_count} times",
            description="This recipe keeps getting thumbs-down feedback. Archive it or edit the notes so meal autopilot stops leaning on it.",
            severity="warning",
            action_url="/meals/recipes",
        )
    return recipe


def rate_meal_entry(session: Session, meal_plan_id: int, entry_id: int, rating: int) -> MealPlanEntry:
    entry = session.get(MealPlanEntry, entry_id)
    if entry is None or entry.meal_plan_id != meal_plan_id:
        raise ValueError("Meal plan entry not found.")
    if entry.recipe_id is None:
        raise ValueError("Meal plan entry has no recipe.")
    if rating not in {-1, 0, 1}:
        raise ValueError("Rating must be -1, 0, or 1.")
    before = entry.model_dump()
    entry.rating = rating
    entry.updated_at = utc_now()
    session.add(entry)
    update_recipe_rating_aggregates(session, entry.recipe_id)
    session.commit()
    session.refresh(entry)
    record_audit_log(
        session,
        actor="user",
        module="meals",
        action="rate_meal_entry",
        object_type="meal_plan_entry",
        object_id=entry.id,
        before=before,
        after=entry.model_dump(),
    )
    return entry


def mark_meal_entry_made(session: Session, entry_id: int, feedback_payload: RecipeFeedbackCreate | None = None) -> MealPlanEntry:
    entry = session.get(MealPlanEntry, entry_id)
    if entry is None:
        raise ValueError("Meal plan entry not found.")
    if entry.recipe_id is None:
        raise ValueError("Meal plan entry has no recipe.")
    recipe = session.get(Recipe, entry.recipe_id)
    if recipe is None:
        raise ValueError("Recipe not found.")
    entry.status = "made"
    entry.was_made = True
    entry.was_skipped = False
    entry.made_at = utc_now()
    entry.updated_at = utc_now()
    recipe.times_made += 1
    recipe.user_status = "made" if recipe.average_overall_rating is None else recipe.user_status
    recipe.last_made_at = entry.made_at
    recipe.updated_at = utc_now()
    session.add(entry)
    session.add(recipe)
    session.commit()
    session.refresh(entry)
    if feedback_payload is not None:
        feedback_payload.recipe_id = entry.recipe_id
        feedback_payload.meal_plan_entry_id = entry.id
        feedback = create_recipe_feedback(session, feedback_payload)
        entry.feedback_id = feedback.id
        session.add(entry)
        session.commit()
        session.refresh(entry)
    record_audit_log(session, actor="user", module="meals", action="mark_meal_made", object_type="meal_plan_entry", object_id=entry.id, after=entry.model_dump())
    return entry


def mark_meal_entry_skipped(session: Session, entry_id: int) -> MealPlanEntry:
    entry = session.get(MealPlanEntry, entry_id)
    if entry is None:
        raise ValueError("Meal plan entry not found.")
    recipe = session.get(Recipe, entry.recipe_id)
    entry.status = "skipped"
    entry.was_skipped = True
    entry.was_made = False
    entry.skipped_at = utc_now()
    entry.updated_at = utc_now()
    if recipe is not None:
        recipe.times_skipped += 1
        recipe.last_skipped_at = entry.skipped_at
        recipe.updated_at = utc_now()
        session.add(recipe)
    session.add(entry)
    session.commit()
    session.refresh(entry)
    record_audit_log(session, actor="user", module="meals", action="mark_meal_skipped", object_type="meal_plan_entry", object_id=entry.id, after=entry.model_dump())
    return entry
