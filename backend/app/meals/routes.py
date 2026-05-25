from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import date, datetime, time, timedelta, timezone
from typing import Literal
from urllib.parse import urlparse

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from ..core.audit_log import record_audit_log
from ..core.feature_flags import is_feature_enabled
from ..core.review_queue import create_review_item
from ..database import get_session
from ..models import (
    CopyTextResult,
    GroceryList,
    GroceryListCreate,
    GroceryListDetail,
    GroceryListGenerateRequest,
    GroceryListItem,
    GroceryListItemCreate,
    GroceryListItemRead,
    GroceryListItemUpdate,
    GroceryListRead,
    GroceryListUpdate,
    GroceryStore,
    GroceryStoreCreate,
    GroceryStoreRead,
    MealPlan,
    MealPlanCreate,
    MealPlanDetail,
    MealPlanEntry,
    MealPlanEntryCreate,
    MealPlanEntryFeedbackRequest,
    MealPlanEntryRead,
    MealPlanEntryUpdate,
    MealPlanGenerateRequest,
    MealPlanRead,
    MealPlanUpdate,
    MealPrepSession,
    MealPrepSessionCreate,
    MealPrepSessionRead,
    MealPrepSessionUpdate,
    MealsDashboardSummary,
    PantryItem,
    PantryItemCreate,
    PantryItemRead,
    PantryItemUpdate,
    PantryStaplesToGroceryListRequest,
    Recipe,
    RecipeBulkImportItem,
    RecipeBulkImportItemRead,
    RecipeCreate,
    RecipeDetail,
    RecipeFeedback,
    RecipeFeedbackCreate,
    RecipeFeedbackRead,
    RecipeFeedbackUpdate,
    RecipeImportRaw,
    RecipeImportRun,
    RecipeImportRunRead,
    RecipeImportUrlRequest,
    RecipeIngredient,
    RecipeIngredientCreate,
    RecipeIngredientRead,
    RecipeIngredientUpdate,
    RecipeInstruction,
    RecipeInstructionCreate,
    RecipeInstructionRead,
    RecipeInstructionUpdate,
    RecipePossibleDuplicate,
    RecipePossibleDuplicateRead,
    RecipeRead,
    RecipeRecommendation,
    RecipeRecommendationGenerateRequest,
    RecipeRecommendationRead,
    RecipeRecommendationRun,
    RecipeRecommendationRunRead,
    RecipeSiteCandidateUrl,
    RecipeSiteCandidateUrlRead,
    RecipeSiteImportCreateRequest,
    RecipeSiteImportRun,
    RecipeSiteImportRunRead,
    RecipeSiteImportSelectedRequest,
    RecipeTag,
    RecipeTagCreate,
    RecipeTagRead,
    RecipeTagLink,
    RecipeUpdate,
    ReviewItem,
    ScheduleRequest,
    ScheduleRequestRead,
    ShoppingTrip,
    ShoppingTripCreate,
    ShoppingTripRead,
    ShoppingTripUpdate,
    TimeBlock,
    TimeBlockRead,
    utc_now,
)
from ..assistant.openai_client import ai_assistant_available, generate_ai_response
from .bulk_import_service import import_selected_recipes, parse_site_import_previews
from .grocery import generate_grocery_list_from_meal_plan, grocery_list_as_text
from .grocery_list import PlanGroceryList, build_grocery_list, grocery_list_as_checklist
from .importer import RecipeListicleImportResult, approve_recipe_import, import_recipe_url, import_recipe_url_or_listicle, reject_recipe_import
from .meal_planning import duplicate_meal_plan, filter_recipes, generate_simple_meal_plan, meal_entry_swap_options, meal_plan_macro_rollup, pick_recipe, recently_planned_recipe_ids, recipe_tag_lookup
from .nutrition_review import generate_weekly_review
from .normalization import GROCERY_CATEGORIES, normalize_ingredient_name, parse_ingredient_line
from .pantry import (
    add_low_stock_items_to_grocery_list,
    apply_meal_to_pantry,
    apply_purchase_to_pantry,
    clear_pantry_items,
    run_pantry_expiry_review,
    list_low_stock_items,
    reverse_purchase_from_pantry,
    sync_pantry_expiry_fields,
    sync_pantry_expiry_review_item,
)
from .planner import complete_meal_entry_block, create_meal_entry_blocks_for_plan
from .recipe_dedupe import find_recipe_duplicate_or_likely, record_possible_duplicate_recipe
from .recipe_discovery import create_site_import_run, discover_recipe_candidates
from .recipe_feedback import create_recipe_feedback, mark_meal_entry_made, mark_meal_entry_skipped, rate_meal_entry, update_recipe_feedback, update_recipe_rating_aggregates
from .recipe_images import generate_recipe_image
from .recipe_recommendations import generate_recipe_recommendations
from .recommended_sources import RECIPE_DOMAINS_TO_AVOID, RECIPE_IMPORT_SUGGESTION_ALLOWED_DOMAINS, RECIPE_SITE_KNOWN_WORKING
from .reclassification import MealTypeReclassificationResult, reclassify_existing_recipes
from .robots_checker import normalized_url
from .scheduling_hooks import create_grocery_shopping_request, create_meal_prep_request
from ..scheduling.planner_engine import schedule_request_if_possible


router = APIRouter(prefix="/meals", tags=["meals"])
_LAST_RECIPE_IMPORT_SUGGESTION_AT: datetime | None = None
RECIPE_IMPORT_SUGGESTION_THROTTLE = timedelta(hours=1)


class BulkRecipeUrlImportRequest(BaseModel):
    urls: list[str] = Field(min_length=1, max_length=100)


class RecipeListicleOptionResponse(BaseModel):
    title: str
    url: str
    image: str | None = None


class RecipeListicleImportResponse(BaseModel):
    listicle: Literal[True] = True
    options: list[RecipeListicleOptionResponse] = Field(default_factory=list)


class MealPlanEntryRatingRequest(BaseModel):
    rating: Literal[-1, 0, 1]


class MealPlanEntrySwapOption(BaseModel):
    recipe: RecipeRead
    score: float


class BulkRecipeImportSuccess(BaseModel):
    url: str
    recipe_id: int
    title: str


class BulkRecipeImportNeedsReview(BaseModel):
    url: str
    run_id: int
    reason: str


class BulkRecipeImportFailure(BaseModel):
    url: str
    error: str


class BulkRecipeUrlImportResponse(BaseModel):
    imported: list[BulkRecipeImportSuccess] = Field(default_factory=list)
    needs_review: list[BulkRecipeImportNeedsReview] = Field(default_factory=list)
    failed: list[BulkRecipeImportFailure] = Field(default_factory=list)


class AIRecipeImportSuggestion(BaseModel):
    title: str = Field(min_length=1, max_length=220)
    source_url: str = Field(min_length=1, max_length=1000)
    rationale: str = Field(default="", max_length=500)
    tags: list[str] = Field(default_factory=list, max_length=12)


class AIRecipeImportSuggestionPayload(BaseModel):
    suggestions: list[AIRecipeImportSuggestion] = Field(default_factory=list, max_length=25)


class AIRecipeImportSuggestionResponse(BaseModel):
    suggestions: list[AIRecipeImportSuggestion] = Field(default_factory=list)
    filtered_count: int = 0
    generated_at: datetime = Field(default_factory=utc_now)


class TodayMealSlotSummary(BaseModel):
    recipe_id: int
    recipe_title: str
    total_minutes: int | None = None
    image_url: str | None = None


class TodayMealsDaySummary(BaseModel):
    breakfast: TodayMealSlotSummary | None = None
    lunch: TodayMealSlotSummary | None = None
    dinner: TodayMealSlotSummary | None = None
    snack: TodayMealSlotSummary | None = None


class TodayMealsSummary(BaseModel):
    today: TodayMealsDaySummary = Field(default_factory=TodayMealsDaySummary)
    tomorrow: TodayMealsDaySummary = Field(default_factory=TodayMealsDaySummary)


class RecipeReclassificationRequest(BaseModel):
    dry_run: bool = False


class RecipeImageBatchResult(BaseModel):
    generated: int = 0
    failed: int = 0
    skipped_existing: int = 0
    capped_at: int = 25
    recipe_ids: list[int] = Field(default_factory=list)
    errors: list[str] = Field(default_factory=list)


class NutritionWeeklyAutopilotRequest(BaseModel):
    week_start_date: date
    dinners_only: bool = False
    include_breakfasts: bool = True
    include_lunches: bool = True
    breakfasts_count: int = Field(default=7, ge=0, le=14)
    lunches_count: int = Field(default=7, ge=0, le=14)
    dietary_focus: str = Field(default="general", pattern="^(high_protein|balanced|low_carb|general)$")
    shopping_day_of_week: int = Field(default=6, ge=0, le=6)
    prep_day_of_week: int = Field(default=6, ge=0, le=6)
    mode: str = Field(default="append", pattern="^(append|overwrite|cancel)$")


class NutritionWeeklyAutopilotSummary(BaseModel):
    meal_plan: MealPlanRead
    grocery_list: GroceryListRead
    shopping_trip: ShoppingTripRead
    meal_prep_session: MealPrepSessionRead
    scheduled_blocks: list[TimeBlockRead] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    setup_status: str = "created"


class PantryResetResult(BaseModel):
    cleared: int


def week_start_for(value: date) -> date:
    return value - timedelta(days=value.weekday())


def get_recipe_or_404(session: Session, recipe_id: int) -> Recipe:
    recipe = session.get(Recipe, recipe_id)
    if recipe is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recipe not found")
    return recipe


def _domain_matches(host: str, domains: list[str]) -> bool:
    normalized_host = host.lower().removeprefix("www.")
    return any(normalized_host == domain or normalized_host.endswith(f".{domain}") for domain in domains)


def _dedupe_urls(urls: list[str]) -> list[str]:
    seen: set[str] = set()
    deduped: list[str] = []
    for url in urls:
        cleaned = url.strip()
        if not cleaned:
            continue
        try:
            key = normalized_url(cleaned)
        except ValueError:
            key = cleaned
        if key in seen:
            continue
        seen.add(key)
        deduped.append(cleaned)
    return deduped


def _bulk_result_for_run(run: RecipeImportRun) -> BulkRecipeUrlImportResponse:
    response = BulkRecipeUrlImportResponse()
    if run.status == "imported" and run.recipe_id is not None:
        response.imported.append(BulkRecipeImportSuccess(url=run.source_url, recipe_id=run.recipe_id, title=run.extracted_title or "Imported recipe"))
    elif run.status == "needs_review":
        response.needs_review.append(
            BulkRecipeImportNeedsReview(
                url=run.source_url,
                run_id=run.id or 0,
                reason=run.error_message or f"{run.extracted_title or 'Recipe'} needs a quick review before saving.",
            )
        )
    else:
        response.failed.append(BulkRecipeImportFailure(url=run.source_url, error=run.error_message or "Recipe import failed."))
    return response


def _merge_bulk_results(left: BulkRecipeUrlImportResponse, right: BulkRecipeUrlImportResponse) -> None:
    left.imported.extend(right.imported)
    left.needs_review.extend(right.needs_review)
    left.failed.extend(right.failed)


def _recipe_titles(session: Session, *, favorite: bool | None = None, limit: int = 80) -> list[str]:
    statement = select(Recipe).where(Recipe.active == True).order_by(Recipe.title)  # noqa: E712
    if favorite is not None:
        statement = statement.where(Recipe.favorite == favorite)
    statement = statement.limit(limit)
    return [recipe.title for recipe in session.exec(statement).all()]


def _recipe_suggestion_context(session: Session) -> dict:
    favorites = list(session.exec(select(Recipe).where(Recipe.active == True, Recipe.favorite == True).order_by(Recipe.title).limit(20)).all())  # noqa: E712
    feedback_items = list(session.exec(select(RecipeFeedback).order_by(RecipeFeedback.created_at.desc()).limit(50)).all())
    feedback_recipe_ids = {item.recipe_id for item in feedback_items}
    feedback_recipes = {recipe.id: recipe for recipe in session.exec(select(Recipe).where(Recipe.id.in_(feedback_recipe_ids))).all()} if feedback_recipe_ids else {}
    diet_tags = list(session.exec(select(RecipeTag).where(RecipeTag.tag_type == "diet").order_by(RecipeTag.name).limit(20)).all())
    liked: list[str] = []
    avoided: list[str] = []
    for feedback in feedback_items:
        recipe = feedback_recipes.get(feedback.recipe_id)
        if recipe is None:
            continue
        if (feedback.overall_rating or 0) >= 4 or feedback.would_make_again == "yes":
            liked.append(recipe.title)
        if feedback.too_much_effort or feedback.would_make_again == "no" or recipe.do_not_suggest:
            avoided.append(recipe.title)
    return {
        "existing_recipe_titles": _recipe_titles(session, limit=120),
        "favorite_recipe_titles": [recipe.title for recipe in favorites],
        "well_rated_recipe_titles": liked[:20],
        "do_not_suggest_or_avoid": sorted(set(avoided))[:20],
        "dietary_tags": [tag.name for tag in diet_tags],
        "allowed_domains": RECIPE_IMPORT_SUGGESTION_ALLOWED_DOMAINS,
        "domains_to_avoid": RECIPE_DOMAINS_TO_AVOID,
    }


def _filter_ai_recipe_suggestions(session: Session, raw_suggestions: list[AIRecipeImportSuggestion]) -> tuple[list[AIRecipeImportSuggestion], int]:
    filtered: list[AIRecipeImportSuggestion] = []
    seen_urls: set[str] = set()
    dropped = 0
    for suggestion in raw_suggestions:
        try:
            canonical = normalized_url(suggestion.source_url)
        except ValueError:
            dropped += 1
            continue
        parsed = urlparse(canonical)
        host = parsed.netloc.lower()
        if not _domain_matches(host, RECIPE_IMPORT_SUGGESTION_ALLOWED_DOMAINS) or _domain_matches(host, RECIPE_DOMAINS_TO_AVOID):
            dropped += 1
            continue
        if canonical in seen_urls:
            dropped += 1
            continue
        source_domain = host.removeprefix("www.")
        duplicate = find_recipe_duplicate_or_likely(session, source_url=canonical, canonical_url=canonical, title=suggestion.title, source_domain=source_domain)
        if duplicate is not None:
            dropped += 1
            continue
        seen_urls.add(canonical)
        filtered.append(
            AIRecipeImportSuggestion(
                title=suggestion.title.strip(),
                source_url=canonical,
                rationale=suggestion.rationale.strip(),
                tags=[tag.strip().lower() for tag in suggestion.tags if tag.strip()][:8],
            )
        )
    return filtered, dropped


def _date_for_weekday(week_start: date, day_of_week: int) -> date:
    return week_start + timedelta(days=day_of_week)


def _time_plus(start: time, minutes: int) -> time:
    total = start.hour * 60 + start.minute + minutes
    return time((total // 60) % 24, total % 60)


def _existing_meal_plan_for_week(session: Session, week_start: date) -> MealPlan | None:
    return session.exec(
        select(MealPlan)
        .where(MealPlan.week_start_date == week_start, MealPlan.status != "archived")
        .order_by(MealPlan.created_at)
    ).first()


def _recipe_sort_key_for_focus(recipe: Recipe, dietary_focus: str, tags: set[str]) -> tuple[float, str]:
    title = recipe.title.lower()
    score = recipe.recommendation_score
    if recipe.favorite:
        score += 20
    if dietary_focus == "high_protein":
        score += float(recipe.protein_grams or 0)
        if "high protein" in tags or "protein" in title:
            score += 30
    elif dietary_focus == "low_carb":
        score -= float(recipe.carbs_grams or 0)
        if "low carb" in tags or "keto" in tags or "low carb" in title:
            score += 30
    elif dietary_focus == "balanced":
        if (recipe.protein_grams or 0) >= 20:
            score += 10
        if (recipe.fiber_grams or 0) >= 6:
            score += 10
        if (recipe.total_minutes or 999) <= 45:
            score += 5
    return (-score, title)


def _candidate_recipes_for_autopilot(session: Session, dietary_focus: str) -> list[Recipe]:
    request = MealPlanGenerateRequest(
        week_start_date=date.today(),
        breakfasts=0,
        lunches=0,
        dinners=1,
        snacks=0,
        high_protein=dietary_focus == "high_protein",
        avoid_repeated_recipes=True,
    )
    recipes = filter_recipes(session, request)
    tag_lookup = recipe_tag_lookup(session)
    return sorted(recipes, key=lambda recipe: _recipe_sort_key_for_focus(recipe, dietary_focus, tag_lookup.get(recipe.id, set())))


def _autopilot_counts(request: NutritionWeeklyAutopilotRequest) -> dict[str, int]:
    return {
        "breakfast": request.breakfasts_count if request.include_breakfasts else 0,
        "lunch": request.lunches_count if request.include_lunches else 0,
        "dinner": 7 if request.dinners_only else 5,
    }


def _fill_missing_meals(session: Session, plan: MealPlan, *, counts: dict[str, int], dietary_focus: str) -> tuple[int, list[str]]:
    warnings: list[str] = []
    existing_entries = list(session.exec(select(MealPlanEntry).where(MealPlanEntry.meal_plan_id == plan.id)).all())
    target_slots: list[tuple[str, date]] = []
    for slot, count in counts.items():
        existing_dates = {entry.date for entry in existing_entries if entry.meal_slot == slot}
        target_dates = [plan.week_start_date + timedelta(days=offset) for offset in range(count)]
        target_slots.extend((slot, target_date) for target_date in target_dates if target_date not in existing_dates)
    if not target_slots:
        return 0, warnings

    existing_recipe_ids = {entry.recipe_id for entry in existing_entries if entry.recipe_id is not None}
    recipes = _candidate_recipes_for_autopilot(session, dietary_focus)
    created = 0
    used_ids = set(existing_recipe_ids)
    recent_ids = recently_planned_recipe_ids(session, plan.week_start_date)
    for index, (slot, target_date) in enumerate(target_slots):
        slot_recipes = [recipe for recipe in recipes if recipe.meal_type == slot]
        if not slot_recipes:
            warning = f"Need more {slot} recipes — only 0 available."
            warnings.append(warning)
            existing_review = session.exec(
                select(ReviewItem).where(
                    ReviewItem.source_module == "meals",
                    ReviewItem.source_object_type == "meal_plan_gap",
                    ReviewItem.source_object_id == plan.id,
                    ReviewItem.title == warning,
                    ReviewItem.status == "open",
                )
            ).first()
            if existing_review is None:
                create_review_item(
                    session,
                    source_module="meals",
                    source_object_type="meal_plan_gap",
                    source_object_id=plan.id,
                    title=warning,
                    description=f"Import more {slot} recipes so weekly nutrition autopilot can fill this slot.",
                    severity="warning",
                    action_url="/meals/recipes",
                )
            session.add(
                MealPlanEntry(
                    meal_plan_id=plan.id,
                    recipe_id=None,
                    date=target_date,
                    meal_slot=slot,
                    servings_planned=1,
                    status="needs_recipe",
                    notes=f"No matching recipes for this slot — import more {slot} recipes.",
                )
            )
            continue
        recipe = pick_recipe(recipes, slot, used_ids, index, recent_recipe_ids=recent_ids)
        if recipe is not None and recipe.id in used_ids:
            warnings.append(f"Repeated '{recipe.title}' because only {len(slot_recipes)} {slot} recipes are available.")
        if recipe is None or recipe.id is None:
            continue
        used_ids.add(recipe.id)
        recipe.times_planned += 1
        recipe.last_planned_at = utc_now()
        recipe.user_status = "planned" if recipe.user_status in {"candidate", "imported"} else recipe.user_status
        recipe.updated_at = utc_now()
        session.add(recipe)
        session.add(
            MealPlanEntry(
                meal_plan_id=plan.id,
                recipe_id=recipe.id,
                date=target_date,
                meal_slot=slot,
                servings_planned=max(float(recipe.servings or 1), 1.0),
                leftovers_expected=slot in {"lunch", "dinner"} and not counts.get(slot) == 7,
                notes="Added by weekly nutrition autopilot.",
            )
        )
        created += 1
    if warnings:
        existing_notes = plan.notes or ""
        for warning in warnings:
            if warning not in existing_notes:
                existing_notes = f"{existing_notes}\n{warning}".strip()
        plan.notes = existing_notes
    plan.status = "active"
    plan.updated_at = utc_now()
    session.add(plan)
    session.commit()
    session.refresh(plan)
    return created, warnings


def _get_or_create_autopilot_plan(session: Session, request: NutritionWeeklyAutopilotRequest, warnings: list[str]) -> tuple[MealPlan, str]:
    counts = _autopilot_counts(request)
    existing = _existing_meal_plan_for_week(session, request.week_start_date)
    if existing is not None:
        if request.mode == "cancel":
            warnings.append("This week is already set up. Autopilot left it unchanged.")
            return existing, "already_setup"
        created, fill_warnings = _fill_missing_meals(session, existing, counts=counts, dietary_focus=request.dietary_focus)
        warnings.extend(fill_warnings)
        warnings.append("This week already had a meal plan. Autopilot appended missing meals and reused the existing plan.")
        return existing, "already_setup" if created == 0 else "appended"

    recipes = _candidate_recipes_for_autopilot(session, request.dietary_focus)
    for slot, count in counts.items():
        if count <= 0:
            continue
        slot_count = len([recipe for recipe in recipes if recipe.meal_type == slot])
        if slot_count < count:
            warnings.append(f"Need more {slot} recipes — only {slot_count} available for {count} requested slots.")
    plan = generate_simple_meal_plan(
        session,
        MealPlanGenerateRequest(
            week_start_date=request.week_start_date,
            breakfasts=counts["breakfast"],
            lunches=counts["lunch"],
            dinners=counts["dinner"],
            snacks=0,
            high_protein=request.dietary_focus == "high_protein",
            avoid_repeated_recipes=True,
            exploration_ratio=0.15,
        ),
    )
    plan.status = "active"
    plan.notes = "Created by weekly nutrition autopilot."
    plan.updated_at = utc_now()
    session.add(plan)
    session.commit()
    session.refresh(plan)
    entry_count = session.exec(select(MealPlanEntry).where(MealPlanEntry.meal_plan_id == plan.id)).all()
    target_count = sum(counts.values())
    if len(entry_count) < target_count:
        warnings.append(f"Autopilot planned {len(entry_count)} of {target_count} requested meals. Import more recipes or loosen filters to fill the week.")
    return plan, "created"


def _get_or_create_shopping_trip(session: Session, grocery_list: GroceryList, planned_date: date) -> ShoppingTrip:
    existing = session.exec(select(ShoppingTrip).where(ShoppingTrip.grocery_list_id == grocery_list.id).order_by(ShoppingTrip.created_at)).first()
    if existing is not None:
        return existing
    trip = ShoppingTrip(
        grocery_list_id=grocery_list.id,
        planned_date=planned_date,
        planned_start_time=time(14, 0),
        planned_end_time=time(15, 0),
        status="planned",
        notes="Created by weekly nutrition autopilot.",
    )
    session.add(trip)
    session.commit()
    session.refresh(trip)
    return trip


def _get_or_create_meal_prep(session: Session, meal_plan: MealPlan, planned_date: date, *, same_day_as_shopping: bool) -> MealPrepSession:
    existing = session.exec(select(MealPrepSession).where(MealPrepSession.meal_plan_id == meal_plan.id).order_by(MealPrepSession.created_at)).first()
    if existing is not None:
        return existing
    start_time = time(16, 0) if same_day_as_shopping else time(14, 0)
    prep = MealPrepSession(
        meal_plan_id=meal_plan.id,
        planned_date=planned_date,
        planned_start_time=start_time,
        planned_end_time=_time_plus(start_time, 90),
        recipes_to_prep="[]",
        status="planned",
        notes="Created by weekly nutrition autopilot.",
    )
    session.add(prep)
    session.commit()
    session.refresh(prep)
    return prep


def _schedule_meals_request_with_warning(session: Session, request: ScheduleRequest, warnings: list[str]) -> TimeBlock | None:
    try:
        return schedule_meals_request_now(session, request)
    except HTTPException as exc:
        warnings.append(f"{request.title} could not be placed automatically: {exc.detail}")
        return None


def build_possible_duplicate_read(session: Session, possible: RecipePossibleDuplicate) -> RecipePossibleDuplicateRead:
    recipe = session.get(Recipe, possible.recipe_id)
    candidate = session.get(Recipe, possible.candidate_recipe_id)
    if recipe is None or candidate is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recipe duplicate pair not found")
    return RecipePossibleDuplicateRead(
        id=possible.id or 0,
        recipe=recipe,
        candidate_recipe=candidate,
        similarity_score=possible.similarity_score,
        status=possible.status,
        created_at=possible.created_at,
    )


def copy_missing_recipe_fields(kept: Recipe, candidate: Recipe) -> None:
    nullable_fields = [
        "description",
        "source_url",
        "canonical_url",
        "source_domain",
        "source_site_name",
        "source_import_run_id",
        "image_url",
        "image_generated_at",
        "servings",
        "prep_minutes",
        "cook_minutes",
        "total_minutes",
        "difficulty",
        "cuisine",
        "meal_type",
        "health_score",
        "calories_per_serving",
        "protein_grams",
        "carbs_grams",
        "fat_grams",
        "fiber_grams",
        "sugar_grams",
        "sodium_mg",
        "notes",
        "user_notes",
        "imported_at",
    ]
    for field in nullable_fields:
        current = getattr(kept, field)
        candidate_value = getattr(candidate, field)
        if (current is None or current in {"", "unknown"}) and candidate_value not in {None, "", "unknown"}:
            setattr(kept, field, candidate_value)
    kept.favorite = kept.favorite or candidate.favorite
    kept.do_not_suggest = kept.do_not_suggest or candidate.do_not_suggest
    kept.needs_modification = kept.needs_modification or candidate.needs_modification


def copy_recipe_children_if_missing(session: Session, kept: Recipe, candidate: Recipe) -> None:
    kept_ingredients = list(session.exec(select(RecipeIngredient).where(RecipeIngredient.recipe_id == kept.id)).all())
    candidate_ingredients = list(session.exec(select(RecipeIngredient).where(RecipeIngredient.recipe_id == candidate.id).order_by(RecipeIngredient.id)).all())
    if not kept_ingredients:
        for ingredient in candidate_ingredients:
            session.add(
                RecipeIngredient(
                    recipe_id=kept.id,
                    ingredient_name=ingredient.ingredient_name,
                    normalized_ingredient_name=ingredient.normalized_ingredient_name,
                    quantity=ingredient.quantity,
                    unit=ingredient.unit,
                    preparation_note=ingredient.preparation_note,
                    optional=ingredient.optional,
                    grocery_category=ingredient.grocery_category,
                    pantry_match_id=ingredient.pantry_match_id,
                )
            )
    kept_instructions = list(session.exec(select(RecipeInstruction).where(RecipeInstruction.recipe_id == kept.id)).all())
    candidate_instructions = list(session.exec(select(RecipeInstruction).where(RecipeInstruction.recipe_id == candidate.id).order_by(RecipeInstruction.step_number)).all())
    if not kept_instructions:
        for index, instruction in enumerate(candidate_instructions, start=1):
            session.add(RecipeInstruction(recipe_id=kept.id, step_number=index, instruction_text=instruction.instruction_text))


def get_or_create_recommendation_plan(session: Session, recommendation: RecipeRecommendation) -> MealPlan:
    run = session.get(RecipeRecommendationRun, recommendation.recommendation_run_id)
    start = week_start_for(run.week_start_date if run and run.week_start_date else date.today())
    plans = list(
        session.exec(
            select(MealPlan)
            .where(MealPlan.week_start_date == start, MealPlan.status.in_(["active", "draft"]))
            .order_by(MealPlan.status, MealPlan.created_at.desc())
        ).all()
    )
    active = next((plan for plan in plans if plan.status == "active"), None)
    if active is not None:
        return active
    if plans:
        return plans[0]
    plan = MealPlan(week_start_date=start, name=f"Meal Plan {start.isoformat()}", status="active", notes="Created from recipe suggestions.")
    session.add(plan)
    session.commit()
    session.refresh(plan)
    return plan


def recommendation_meal_slot(recommendation: RecipeRecommendation, recipe: Recipe | None) -> str:
    candidate = recommendation.meal_type or (recipe.meal_type if recipe else None) or "dinner"
    return candidate if candidate in {"breakfast", "lunch", "dinner", "snack"} else "dinner"


def choose_recommendation_date(session: Session, plan: MealPlan, meal_slot: str) -> date:
    entries = list(session.exec(select(MealPlanEntry).where(MealPlanEntry.meal_plan_id == plan.id)).all())
    counts: dict[date, int] = {plan.week_start_date + timedelta(days=offset): 0 for offset in range(7)}
    for entry in entries:
        if entry.meal_slot == meal_slot and entry.date in counts:
            counts[entry.date] += 1
    return min(counts, key=lambda value: (counts[value], value))


def add_recommendation_to_plan(session: Session, recommendation: RecipeRecommendation) -> MealPlanEntry | None:
    recipe = session.get(Recipe, recommendation.recipe_id)
    if recipe is None:
        return None
    plan = get_or_create_recommendation_plan(session, recommendation)
    existing = session.exec(
        select(MealPlanEntry).where(
            MealPlanEntry.meal_plan_id == plan.id,
            MealPlanEntry.recipe_id == recipe.id,
            MealPlanEntry.notes == f"Added from recipe recommendation {recommendation.id}.",
        )
    ).first()
    if existing is not None:
        return existing
    meal_slot = recommendation_meal_slot(recommendation, recipe)
    entry = MealPlanEntry(
        meal_plan_id=plan.id,
        recipe_id=recipe.id,
        date=choose_recommendation_date(session, plan, meal_slot),
        meal_slot=meal_slot,
        servings_planned=max(float(recipe.servings or 1), 1.0),
        notes=f"Added from recipe recommendation {recommendation.id}.",
    )
    session.add(entry)
    session.commit()
    session.refresh(entry)
    return entry


def schedule_meals_request_now(session: Session, request: ScheduleRequest) -> TimeBlock:
    if request.generated_time_block_id is not None:
        block = session.get(TimeBlock, request.generated_time_block_id)
        if block is not None:
            return block
    start = request.earliest_date or date.today()
    end = request.latest_date or start
    try:
        block = schedule_request_if_possible(session, request, start_date=start, end_date=end)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    if block is None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Planner could not find an open slot for this meals request.")
    return block


def build_recipe_detail(session: Session, recipe: Recipe) -> RecipeDetail:
    ingredients = list(session.exec(select(RecipeIngredient).where(RecipeIngredient.recipe_id == recipe.id).order_by(RecipeIngredient.id)).all())
    instructions = list(session.exec(select(RecipeInstruction).where(RecipeInstruction.recipe_id == recipe.id).order_by(RecipeInstruction.step_number)).all())
    links = list(session.exec(select(RecipeTagLink).where(RecipeTagLink.recipe_id == recipe.id)).all())
    tag_ids = [link.tag_id for link in links]
    tags = list(session.exec(select(RecipeTag).where(RecipeTag.id.in_(tag_ids))).all()) if tag_ids else []
    return RecipeDetail(recipe=recipe, ingredients=ingredients, instructions=instructions, tags=tags)


def build_meal_plan_detail(session: Session, meal_plan: MealPlan) -> MealPlanDetail:
    entries = list(
        session.exec(
            select(MealPlanEntry)
            .where(MealPlanEntry.meal_plan_id == meal_plan.id)
            .order_by(MealPlanEntry.date, MealPlanEntry.meal_slot, MealPlanEntry.created_at)
        ).all()
    )
    daily_macros, weekly_macro_totals = meal_plan_macro_rollup(session, meal_plan, entries)
    return MealPlanDetail(meal_plan=meal_plan, entries=entries, daily_macros=daily_macros, weekly_macro_totals=weekly_macro_totals)


def build_grocery_list_detail(session: Session, grocery_list: GroceryList) -> GroceryListDetail:
    items = list(
        session.exec(
            select(GroceryListItem)
            .where(GroceryListItem.grocery_list_id == grocery_list.id)
            .order_by(GroceryListItem.grocery_category, GroceryListItem.ingredient_name)
        ).all()
    )
    return GroceryListDetail(grocery_list=grocery_list, items=items)


@router.get("/dashboard", response_model=MealsDashboardSummary)
def get_meals_dashboard(week_start: date | None = None, session: Session = Depends(get_session)) -> MealsDashboardSummary:
    start = week_start_for(week_start or date.today())
    end = start + timedelta(days=6)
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
            end = start + timedelta(days=6)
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
    low_stock_count = len(list_low_stock_items(session))
    favorites = list(session.exec(select(Recipe).where(Recipe.active == True, Recipe.favorite == True).order_by(Recipe.title).limit(6)).all())  # noqa: E712
    imports = list(session.exec(select(RecipeImportRun).order_by(RecipeImportRun.created_at.desc()).limit(6)).all())
    needing_review = list(session.exec(select(RecipeImportRun).where(RecipeImportRun.status == "needs_review").order_by(RecipeImportRun.created_at.desc())).all())
    review_items = list(
        session.exec(
            select(ReviewItem)
            .where(ReviewItem.source_module == "meals", ReviewItem.status == "open")
            .order_by(ReviewItem.created_at.desc())
            .limit(8)
        ).all()
    )
    schedule_requests = list(
        session.exec(
            select(ScheduleRequest)
            .where(ScheduleRequest.source_module == "meals", ScheduleRequest.status.in_(["pending", "scheduled"]))
            .order_by(ScheduleRequest.created_at.desc())
            .limit(8)
        ).all()
    )
    shopping_trip_today = session.exec(
        select(ShoppingTrip).where(ShoppingTrip.planned_date == today).order_by(ShoppingTrip.planned_start_time, ShoppingTrip.created_at.desc())
    ).first()
    meal_prep_today = session.exec(
        select(MealPrepSession).where(MealPrepSession.planned_date == today).order_by(MealPrepSession.planned_start_time, MealPrepSession.created_at.desc())
    ).first()
    return MealsDashboardSummary(
        week_start=start,
        active_meal_plan=active_plan,
        upcoming_planned_meals=upcoming_meals[:10],
        todays_meals=todays_meals,
        grocery_list_status=grocery_list.status if grocery_list else None,
        grocery_list_id=grocery_list.id if grocery_list else None,
        pantry_low_stock_count=low_stock_count,
        shopping_trip_status=shopping_trip.status if shopping_trip else None,
        meal_prep_status=meal_prep.status if meal_prep else None,
        favorite_recipes=favorites,
        recent_recipe_imports=imports,
        recipes_needing_review=needing_review,
        review_items=review_items,
        schedule_requests=schedule_requests,
        shopping_trip_today=shopping_trip_today,
        meal_prep_today=meal_prep_today,
    )


MEAL_OVERVIEW_SLOTS = ("breakfast", "lunch", "dinner", "snack")


def _active_meal_plan_covering(session: Session, target_date: date) -> MealPlan | None:
    candidates = list(
        session.exec(
            select(MealPlan)
            .where(MealPlan.week_start_date <= target_date, MealPlan.status.in_(["active", "draft"]))
            .order_by(MealPlan.status, MealPlan.created_at.desc())
        ).all()
    )
    active_candidates = [plan for plan in candidates if plan.status == "active"]
    for plan in [*active_candidates, *[candidate for candidate in candidates if candidate.status != "active"]]:
        if plan.week_start_date <= target_date <= plan.week_start_date + timedelta(days=6):
            return plan
    return None


def _blank_today_meals_day() -> dict[str, TodayMealSlotSummary | None]:
    return {slot: None for slot in MEAL_OVERVIEW_SLOTS}


@router.get("/today", response_model=TodayMealsSummary)
def get_today_meals(session: Session = Depends(get_session)) -> TodayMealsSummary:
    today = date.today()
    tomorrow = today + timedelta(days=1)
    plan = _active_meal_plan_covering(session, today)
    if plan is None or plan.id is None:
        return TodayMealsSummary()

    entries = list(
        session.exec(
            select(MealPlanEntry)
            .where(MealPlanEntry.meal_plan_id == plan.id, MealPlanEntry.date.in_([today, tomorrow]))
            .order_by(MealPlanEntry.date, MealPlanEntry.meal_slot, MealPlanEntry.created_at)
        ).all()
    )
    recipe_ids = [entry.recipe_id for entry in entries if entry.recipe_id is not None]
    recipes = {
        recipe.id: recipe
        for recipe in session.exec(select(Recipe).where(Recipe.id.in_(recipe_ids))).all()
        if recipe.id is not None
    } if recipe_ids else {}

    days: dict[date, dict[str, TodayMealSlotSummary | None]] = {
        today: _blank_today_meals_day(),
        tomorrow: _blank_today_meals_day(),
    }
    for entry in entries:
        slot = entry.meal_slot.lower().strip()
        if slot not in MEAL_OVERVIEW_SLOTS or days[entry.date].get(slot) is not None:
            continue
        recipe = recipes.get(entry.recipe_id)
        if recipe is None or recipe.id is None:
            continue
        days[entry.date][slot] = TodayMealSlotSummary(
            recipe_id=recipe.id,
            recipe_title=recipe.title,
            total_minutes=recipe.total_minutes,
            image_url=recipe.image_url,
        )

    return TodayMealsSummary(
        today=TodayMealsDaySummary(**days[today]),
        tomorrow=TodayMealsDaySummary(**days[tomorrow]),
    )


@router.post("/weekly_review", response_model=ReviewItem)
def create_weekly_nutrition_review(
    week_start: date | None = Query(default=None),
    session: Session = Depends(get_session),
) -> ReviewItem:
    target_week_start = week_start_for(week_start or (date.today() - timedelta(days=7)))
    review = generate_weekly_review(session, target_week_start)
    if review is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="No meal plan found for that week.")
    return review


@router.get("/grocery-categories", response_model=list[str])
def get_grocery_categories() -> list[str]:
    return GROCERY_CATEGORIES


@router.get("/tags", response_model=list[RecipeTagRead])
def list_recipe_tags(session: Session = Depends(get_session)) -> list[RecipeTag]:
    return list(session.exec(select(RecipeTag).order_by(RecipeTag.tag_type, RecipeTag.name)).all())


@router.post("/tags", response_model=RecipeTagRead, status_code=status.HTTP_201_CREATED)
def create_recipe_tag(tag: RecipeTagCreate, session: Session = Depends(get_session)) -> RecipeTag:
    existing = session.exec(select(RecipeTag).where(RecipeTag.name == tag.name, RecipeTag.tag_type == tag.tag_type)).first()
    if existing:
        return existing
    db_tag = RecipeTag.model_validate(tag)
    session.add(db_tag)
    session.commit()
    session.refresh(db_tag)
    return db_tag


@router.get("/possible-duplicates", response_model=list[RecipePossibleDuplicateRead])
def list_recipe_possible_duplicates(session: Session = Depends(get_session)) -> list[RecipePossibleDuplicateRead]:
    pairs = list(
        session.exec(
            select(RecipePossibleDuplicate)
            .where(RecipePossibleDuplicate.status == "pending")
            .order_by(RecipePossibleDuplicate.similarity_score.desc(), RecipePossibleDuplicate.created_at.desc())
        ).all()
    )
    return [build_possible_duplicate_read(session, pair) for pair in pairs]


@router.post("/possible-duplicates/{duplicate_id}/confirm-duplicate", response_model=RecipePossibleDuplicateRead)
def confirm_recipe_possible_duplicate(duplicate_id: int, session: Session = Depends(get_session)) -> RecipePossibleDuplicateRead:
    pair = session.get(RecipePossibleDuplicate, duplicate_id)
    if pair is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Possible duplicate not found")
    kept = session.get(Recipe, pair.recipe_id)
    candidate = session.get(Recipe, pair.candidate_recipe_id)
    if kept is None or candidate is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recipe duplicate pair not found")

    before = {"kept": kept.model_dump(), "candidate": candidate.model_dump()}
    copy_missing_recipe_fields(kept, candidate)
    copy_recipe_children_if_missing(session, kept, candidate)
    candidate.active = False
    candidate.user_status = "archived"
    candidate.updated_at = utc_now()
    kept.updated_at = utc_now()
    pair.status = "confirmed_duplicate"
    session.add(kept)
    session.add(candidate)
    session.add(pair)
    session.commit()
    session.refresh(pair)
    record_audit_log(
        session,
        actor="user",
        module="meals",
        action="confirm_recipe_duplicate",
        object_type="recipe_possible_duplicate",
        object_id=pair.id,
        before=before,
        after={"kept_recipe_id": kept.id, "archived_recipe_id": candidate.id, "similarity_score": pair.similarity_score},
    )
    return build_possible_duplicate_read(session, pair)


@router.post("/possible-duplicates/{duplicate_id}/confirm-distinct", response_model=RecipePossibleDuplicateRead)
def confirm_recipe_possible_duplicate_distinct(duplicate_id: int, session: Session = Depends(get_session)) -> RecipePossibleDuplicateRead:
    pair = session.get(RecipePossibleDuplicate, duplicate_id)
    if pair is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Possible duplicate not found")
    before = pair.model_dump()
    pair.status = "confirmed_distinct"
    session.add(pair)
    session.commit()
    session.refresh(pair)
    record_audit_log(
        session,
        actor="user",
        module="meals",
        action="confirm_recipe_distinct",
        object_type="recipe_possible_duplicate",
        object_id=pair.id,
        before=before,
        after=pair.model_dump(),
    )
    return build_possible_duplicate_read(session, pair)


@router.get("/recipes", response_model=list[RecipeRead])
def list_recipes(
    search: str | None = None,
    meal_type: str | None = None,
    favorite: bool | None = None,
    high_protein: bool = False,
    high_fiber: bool = False,
    quick: bool = False,
    max_time: int | None = None,
    session: Session = Depends(get_session),
) -> list[Recipe]:
    recipes = list(session.exec(select(Recipe).where(Recipe.active == True).order_by(Recipe.title)).all())  # noqa: E712
    if search:
        recipes = [recipe for recipe in recipes if search.lower() in recipe.title.lower()]
    if meal_type:
        recipes = [recipe for recipe in recipes if recipe.meal_type == meal_type]
    if favorite is not None:
        recipes = [recipe for recipe in recipes if recipe.favorite == favorite]
    if high_protein:
        recipes = [recipe for recipe in recipes if (recipe.protein_grams or 0) >= 25]
    if high_fiber:
        recipes = [recipe for recipe in recipes if (recipe.fiber_grams or 0) >= 8]
    if quick:
        recipes = [recipe for recipe in recipes if (recipe.total_minutes or 999) <= 30]
    if max_time is not None:
        recipes = [recipe for recipe in recipes if (recipe.total_minutes or 999) <= max_time]
    return recipes


def _apply_generated_recipe_image(recipe: Recipe, image_url: str) -> None:
    recipe.image_url = image_url
    recipe.image_generated_at = utc_now()
    recipe.updated_at = utc_now()


@router.post("/recipes/generate_missing_images", response_model=RecipeImageBatchResult)
def generate_missing_recipe_images(session: Session = Depends(get_session)) -> RecipeImageBatchResult:
    skipped_existing = len(
        list(
            session.exec(
                select(Recipe.id).where(Recipe.active == True, Recipe.image_url != None)  # noqa: E712
            ).all()
        )
    )
    recipes = list(
        session.exec(
            select(Recipe)
            .where(Recipe.active == True, Recipe.image_url == None)  # noqa: E712
            .order_by(Recipe.title)
            .limit(25)
        ).all()
    )
    result = RecipeImageBatchResult(capped_at=25, skipped_existing=skipped_existing)
    for recipe in recipes:
        try:
            generated_url = generate_recipe_image(session, recipe)
            if not generated_url:
                result.failed += 1
                result.errors.append(f"{recipe.title}: image generation is unavailable.")
                continue
            _apply_generated_recipe_image(recipe, generated_url)
            session.add(recipe)
            session.commit()
            session.refresh(recipe)
            result.generated += 1
            if recipe.id is not None:
                result.recipe_ids.append(recipe.id)
        except Exception as exc:  # pragma: no cover - exercised through API behavior.
            session.rollback()
            result.failed += 1
            result.errors.append(f"{recipe.title}: {exc}")
    record_audit_log(
        session,
        actor="user",
        module="meals",
        action="generate_missing_recipe_images",
        object_type="recipe",
        object_id=None,
        after=result.model_dump(),
    )
    return result


@router.post("/recipes/{recipe_id}/generate_image", response_model=RecipeRead)
def generate_recipe_image_for_recipe(recipe_id: int, session: Session = Depends(get_session)) -> Recipe:
    recipe = get_recipe_or_404(session, recipe_id)
    generated_url = generate_recipe_image(session, recipe)
    if not generated_url:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Recipe image generation requires ai_assistant_enabled and OPENAI_API_KEY.",
        )
    before = recipe.model_dump()
    _apply_generated_recipe_image(recipe, generated_url)
    session.add(recipe)
    session.commit()
    session.refresh(recipe)
    record_audit_log(
        session,
        actor="user",
        module="meals",
        action="generate_recipe_image",
        object_type="recipe",
        object_id=recipe.id,
        before=before,
        after={"image_url": recipe.image_url, "image_generated_at": recipe.image_generated_at},
    )
    return recipe


@router.post("/recipes", response_model=RecipeRead, status_code=status.HTTP_201_CREATED)
def create_recipe(recipe: RecipeCreate, session: Session = Depends(get_session)) -> Recipe:
    duplicate = find_recipe_duplicate_or_likely(
        session,
        source_url=recipe.source_url,
        canonical_url=recipe.canonical_url,
        title=recipe.title,
        source_domain=recipe.source_domain,
    )
    if duplicate is not None:
        return duplicate
    db_recipe = Recipe.model_validate(recipe)
    session.add(db_recipe)
    session.commit()
    session.refresh(db_recipe)
    record_possible_duplicate_recipe(session, db_recipe)
    session.commit()
    session.refresh(db_recipe)
    record_audit_log(session, actor="user", module="meals", action="create_recipe", object_type="recipe", object_id=db_recipe.id, after=db_recipe.model_dump())
    return db_recipe


@router.post("/recipes/suggest-imports", response_model=AIRecipeImportSuggestionResponse)
def suggest_recipe_imports(session: Session = Depends(get_session)) -> AIRecipeImportSuggestionResponse:
    global _LAST_RECIPE_IMPORT_SUGGESTION_AT
    if not ai_assistant_available():
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail="Recipe import suggestions require OPENAI_API_KEY.")
    now = utc_now()
    if _LAST_RECIPE_IMPORT_SUGGESTION_AT and now - _LAST_RECIPE_IMPORT_SUGGESTION_AT < RECIPE_IMPORT_SUGGESTION_THROTTLE:
        next_at = _LAST_RECIPE_IMPORT_SUGGESTION_AT + RECIPE_IMPORT_SUGGESTION_THROTTLE
        raise HTTPException(status_code=status.HTTP_429_TOO_MANY_REQUESTS, detail=f"Recipe import suggestions can run again at {next_at.isoformat()}.")

    system_prompt = """You are helping the user expand their recipe library.
Based on their favorites and feedback patterns, suggest 15 new recipe URLs from well-known recipe sites:
BBC Good Food, King Arthur Baking, Smitten Kitchen, Half Baked Harvest, Bon Appétit, NYT Cooking, and Serious Eats.
For each, return title, source_url, rationale, and tags.
Return only JSON shaped like {"suggestions":[{"title":"...","source_url":"https://...","rationale":"...","tags":["..."]}]}.
Use real public recipe URLs only. Do not include blocked domains, duplicate existing recipes, paywalled guesses, or made-up URLs."""
    try:
        raw = generate_ai_response(
            user_text="Suggest importable recipe URLs for my recipe library.",
            context=_recipe_suggestion_context(session),
            system_prompt=system_prompt,
        )
        parsed = AIRecipeImportSuggestionPayload.model_validate(raw)
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    except Exception as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=f"Recipe suggestion response was not usable: {exc}") from exc

    suggestions, filtered_count = _filter_ai_recipe_suggestions(session, parsed.suggestions)
    _LAST_RECIPE_IMPORT_SUGGESTION_AT = now
    record_audit_log(
        session,
        actor="system",
        module="meals",
        action="suggest_recipe_import_urls",
        object_type="recipe",
        object_id=None,
        after={"suggested": len(suggestions), "filtered": filtered_count},
    )
    return AIRecipeImportSuggestionResponse(suggestions=suggestions, filtered_count=filtered_count, generated_at=now)


@router.post("/recipes/reclassify", response_model=MealTypeReclassificationResult)
def reclassify_recipes(request: RecipeReclassificationRequest | None = None, session: Session = Depends(get_session)) -> MealTypeReclassificationResult:
    if not is_feature_enabled(session, "recipe_meal_type_reclassification_enabled", default=False):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Recipe meal-type reclassification is disabled.")
    payload = request or RecipeReclassificationRequest()
    return reclassify_existing_recipes(session, dry_run=payload.dry_run)


@router.patch("/recipes/feedback/{feedback_id}", response_model=RecipeFeedbackRead)
def patch_recipe_feedback(feedback_id: int, feedback_update: RecipeFeedbackUpdate, session: Session = Depends(get_session)) -> RecipeFeedback:
    try:
        return update_recipe_feedback(session, feedback_id, feedback_update)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/recipes/{recipe_id}", response_model=RecipeDetail)
def get_recipe(recipe_id: int, session: Session = Depends(get_session)) -> RecipeDetail:
    return build_recipe_detail(session, get_recipe_or_404(session, recipe_id))


@router.patch("/recipes/{recipe_id}", response_model=RecipeRead)
def update_recipe(recipe_id: int, recipe_update: RecipeUpdate, session: Session = Depends(get_session)) -> Recipe:
    recipe = get_recipe_or_404(session, recipe_id)
    before = recipe.model_dump()
    for field, value in recipe_update.model_dump(exclude_unset=True).items():
        setattr(recipe, field, value)
    recipe.updated_at = utc_now()
    session.add(recipe)
    session.commit()
    session.refresh(recipe)
    record_audit_log(session, actor="user", module="meals", action="update_recipe", object_type="recipe", object_id=recipe.id, before=before, after=recipe.model_dump())
    return recipe


@router.delete("/recipes/{recipe_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_recipe(recipe_id: int, session: Session = Depends(get_session)) -> Response:
    recipe = get_recipe_or_404(session, recipe_id)
    recipe.active = False
    recipe.updated_at = utc_now()
    session.add(recipe)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/recipes/{recipe_id}/ingredients", response_model=list[RecipeIngredientRead])
def list_recipe_ingredients(recipe_id: int, session: Session = Depends(get_session)) -> list[RecipeIngredient]:
    get_recipe_or_404(session, recipe_id)
    return list(session.exec(select(RecipeIngredient).where(RecipeIngredient.recipe_id == recipe_id).order_by(RecipeIngredient.id)).all())


@router.post("/recipes/{recipe_id}/ingredients", response_model=RecipeIngredientRead, status_code=status.HTTP_201_CREATED)
def create_recipe_ingredient(recipe_id: int, ingredient: RecipeIngredientCreate, session: Session = Depends(get_session)) -> RecipeIngredient:
    get_recipe_or_404(session, recipe_id)
    db_ingredient = RecipeIngredient.model_validate(ingredient)
    db_ingredient.recipe_id = recipe_id
    if not db_ingredient.normalized_ingredient_name:
        parsed = parse_ingredient_line(db_ingredient.ingredient_name)
        db_ingredient.normalized_ingredient_name = parsed.normalized_name
    session.add(db_ingredient)
    session.commit()
    session.refresh(db_ingredient)
    return db_ingredient


@router.patch("/recipes/ingredients/{ingredient_id}", response_model=RecipeIngredientRead)
def update_recipe_ingredient(ingredient_id: int, ingredient_update: RecipeIngredientUpdate, session: Session = Depends(get_session)) -> RecipeIngredient:
    ingredient = session.get(RecipeIngredient, ingredient_id)
    if ingredient is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recipe ingredient not found")
    update_data = ingredient_update.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(ingredient, field, value)
    if "ingredient_name" in update_data and "normalized_ingredient_name" not in update_data:
        ingredient.normalized_ingredient_name = parse_ingredient_line(ingredient.ingredient_name).normalized_name
    ingredient.updated_at = utc_now()
    session.add(ingredient)
    session.commit()
    session.refresh(ingredient)
    return ingredient


@router.delete("/recipes/ingredients/{ingredient_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_recipe_ingredient(ingredient_id: int, session: Session = Depends(get_session)) -> Response:
    ingredient = session.get(RecipeIngredient, ingredient_id)
    if ingredient is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recipe ingredient not found")
    session.delete(ingredient)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/recipes/{recipe_id}/instructions", response_model=RecipeInstructionRead, status_code=status.HTTP_201_CREATED)
def create_recipe_instruction(recipe_id: int, instruction: RecipeInstructionCreate, session: Session = Depends(get_session)) -> RecipeInstruction:
    get_recipe_or_404(session, recipe_id)
    db_instruction = RecipeInstruction.model_validate(instruction)
    db_instruction.recipe_id = recipe_id
    session.add(db_instruction)
    session.commit()
    session.refresh(db_instruction)
    return db_instruction


@router.patch("/recipes/instructions/{instruction_id}", response_model=RecipeInstructionRead)
def update_recipe_instruction(instruction_id: int, instruction_update: RecipeInstructionUpdate, session: Session = Depends(get_session)) -> RecipeInstruction:
    instruction = session.get(RecipeInstruction, instruction_id)
    if instruction is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recipe instruction not found")
    for field, value in instruction_update.model_dump(exclude_unset=True).items():
        setattr(instruction, field, value)
    instruction.updated_at = utc_now()
    session.add(instruction)
    session.commit()
    session.refresh(instruction)
    return instruction


@router.delete("/recipes/instructions/{instruction_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_recipe_instruction(instruction_id: int, session: Session = Depends(get_session)) -> Response:
    instruction = session.get(RecipeInstruction, instruction_id)
    if instruction is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recipe instruction not found")
    session.delete(instruction)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/recipes/{recipe_id}/favorite", response_model=RecipeRead)
def toggle_recipe_favorite(recipe_id: int, session: Session = Depends(get_session)) -> Recipe:
    recipe = get_recipe_or_404(session, recipe_id)
    before = recipe.model_dump()
    recipe.favorite = not recipe.favorite
    recipe.updated_at = utc_now()
    session.add(recipe)
    session.commit()
    session.refresh(recipe)
    record_audit_log(session, actor="user", module="meals", action="toggle_recipe_favorite", object_type="recipe", object_id=recipe.id, before=before, after=recipe.model_dump())
    return recipe


@router.post("/recipes/{recipe_id}/mark-favorite", response_model=RecipeRead)
def mark_recipe_favorite(recipe_id: int, session: Session = Depends(get_session)) -> Recipe:
    recipe = get_recipe_or_404(session, recipe_id)
    recipe.favorite = True
    recipe.user_status = "favorite"
    recipe.updated_at = utc_now()
    session.add(recipe)
    session.commit()
    session.refresh(recipe)
    record_audit_log(session, actor="user", module="meals", action="mark_recipe_favorite", object_type="recipe", object_id=recipe.id, after=recipe.model_dump())
    return recipe


@router.post("/recipes/{recipe_id}/do-not-suggest", response_model=RecipeRead)
def mark_recipe_do_not_suggest(recipe_id: int, session: Session = Depends(get_session)) -> Recipe:
    recipe = get_recipe_or_404(session, recipe_id)
    recipe.do_not_suggest = True
    recipe.user_status = "do_not_suggest"
    recipe.updated_at = utc_now()
    session.add(recipe)
    session.commit()
    session.refresh(recipe)
    record_audit_log(session, actor="user", module="meals", action="mark_recipe_do_not_suggest", object_type="recipe", object_id=recipe.id, after=recipe.model_dump())
    return recipe


@router.post("/recipes/{recipe_id}/needs-modification", response_model=RecipeRead)
def mark_recipe_needs_modification(recipe_id: int, session: Session = Depends(get_session)) -> Recipe:
    recipe = get_recipe_or_404(session, recipe_id)
    recipe.needs_modification = True
    recipe.updated_at = utc_now()
    session.add(recipe)
    session.commit()
    session.refresh(recipe)
    record_audit_log(session, actor="user", module="meals", action="mark_recipe_needs_modification", object_type="recipe", object_id=recipe.id, after=recipe.model_dump())
    return recipe


@router.post("/recipes/{recipe_id}/feedback", response_model=RecipeFeedbackRead, status_code=status.HTTP_201_CREATED)
def add_recipe_feedback(recipe_id: int, feedback: RecipeFeedbackCreate, session: Session = Depends(get_session)) -> RecipeFeedback:
    try:
        feedback.recipe_id = recipe_id
        return create_recipe_feedback(session, feedback)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/recipes/{recipe_id}/feedback", response_model=list[RecipeFeedbackRead])
def list_recipe_feedback(recipe_id: int, session: Session = Depends(get_session)) -> list[RecipeFeedback]:
    get_recipe_or_404(session, recipe_id)
    return list(session.exec(select(RecipeFeedback).where(RecipeFeedback.recipe_id == recipe_id).order_by(RecipeFeedback.created_at.desc())).all())


@router.post("/recipes/{recipe_id}/tags/{tag_id}", response_model=RecipeDetail)
def add_recipe_tag(recipe_id: int, tag_id: int, session: Session = Depends(get_session)) -> RecipeDetail:
    recipe = get_recipe_or_404(session, recipe_id)
    if session.get(RecipeTag, tag_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recipe tag not found")
    existing = session.exec(select(RecipeTagLink).where(RecipeTagLink.recipe_id == recipe_id, RecipeTagLink.tag_id == tag_id)).first()
    if existing is None:
        session.add(RecipeTagLink(recipe_id=recipe_id, tag_id=tag_id))
        session.commit()
    return build_recipe_detail(session, recipe)


@router.delete("/recipes/{recipe_id}/tags/{tag_id}", status_code=status.HTTP_204_NO_CONTENT)
def remove_recipe_tag(recipe_id: int, tag_id: int, session: Session = Depends(get_session)) -> Response:
    get_recipe_or_404(session, recipe_id)
    link = session.exec(select(RecipeTagLink).where(RecipeTagLink.recipe_id == recipe_id, RecipeTagLink.tag_id == tag_id)).first()
    if link is not None:
        session.delete(link)
        session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/imports/url", response_model=RecipeImportRunRead | RecipeListicleImportResponse)
def import_recipe_from_url(request: RecipeImportUrlRequest, response: Response, session: Session = Depends(get_session)) -> RecipeImportRun | RecipeListicleImportResponse:
    result = import_recipe_url_or_listicle(session, request.source_url)
    if isinstance(result, RecipeListicleImportResult):
        response.status_code = status.HTTP_200_OK
        return RecipeListicleImportResponse(
            options=[
                RecipeListicleOptionResponse(title=option.title, url=option.url, image=option.image)
                for option in result.options
            ]
        )
    response.status_code = status.HTTP_201_CREATED
    return result


@router.post("/imports/bulk-urls", response_model=BulkRecipeUrlImportResponse)
def import_recipe_bulk_urls(request: BulkRecipeUrlImportRequest, session: Session = Depends(get_session)) -> BulkRecipeUrlImportResponse:
    urls = _dedupe_urls(request.urls)
    if not urls:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Paste at least one recipe URL.")

    bind = session.get_bind()
    response = BulkRecipeUrlImportResponse()

    def import_one(url: str) -> BulkRecipeUrlImportResponse:
        try:
            with Session(bind) as worker_session:
                run = import_recipe_url(worker_session, url)
                return _bulk_result_for_run(run)
        except Exception as exc:
            failed = BulkRecipeUrlImportResponse()
            failed.failed.append(BulkRecipeImportFailure(url=url, error=str(exc)))
            return failed

    if getattr(bind.dialect, "name", "") == "sqlite" or len(urls) == 1:
        for url in urls:
            run = import_recipe_url(session, url)
            _merge_bulk_results(response, _bulk_result_for_run(run))
    else:
        with ThreadPoolExecutor(max_workers=4) as executor:
            future_to_url = {executor.submit(import_one, url): url for url in urls}
            for future in as_completed(future_to_url):
                _merge_bulk_results(response, future.result())

    record_audit_log(
        session,
        actor="user",
        module="meals",
        action="bulk_import_recipe_urls",
        object_type="recipe_import_run",
        object_id=None,
        after={"urls": len(urls), "imported": len(response.imported), "needs_review": len(response.needs_review), "failed": len(response.failed)},
    )
    return response


@router.get("/imports", response_model=list[RecipeImportRunRead])
def list_recipe_imports(session: Session = Depends(get_session)) -> list[RecipeImportRun]:
    return list(session.exec(select(RecipeImportRun).order_by(RecipeImportRun.created_at.desc())).all())


@router.get("/imports/{import_run_id}")
def get_recipe_import(import_run_id: int, session: Session = Depends(get_session)) -> dict:
    run = session.get(RecipeImportRun, import_run_id)
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recipe import not found")
    raw = session.exec(select(RecipeImportRaw).where(RecipeImportRaw.import_run_id == import_run_id)).first()
    return {"run": run, "raw": raw}


@router.post("/imports/{import_run_id}/approve", response_model=RecipeRead)
def approve_import(import_run_id: int, session: Session = Depends(get_session)) -> Recipe:
    try:
        return approve_recipe_import(session, import_run_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/imports/{import_run_id}/reject", response_model=RecipeImportRunRead)
def reject_import(import_run_id: int, session: Session = Depends(get_session)) -> RecipeImportRun:
    try:
        return reject_recipe_import(session, import_run_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/site-imports", response_model=RecipeSiteImportRunRead, status_code=status.HTTP_201_CREATED)
def create_site_import(request: RecipeSiteImportCreateRequest, session: Session = Depends(get_session)) -> RecipeSiteImportRun:
    try:
        return create_site_import_run(
            session,
            request.source_url,
            max_pages=request.max_pages,
            auto_max_pages=request.auto_max_pages,
            crawl_delay_seconds=request.crawl_delay_seconds,
            discovery_method=request.discovery_method,
        )
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.get("/site-imports", response_model=list[RecipeSiteImportRunRead])
def list_site_imports(session: Session = Depends(get_session)) -> list[RecipeSiteImportRun]:
    return list(session.exec(select(RecipeSiteImportRun).order_by(RecipeSiteImportRun.created_at.desc())).all())


@router.get("/site-imports/recommended-sources")
def recommended_recipe_site_sources() -> list[dict[str, str]]:
    return RECIPE_SITE_KNOWN_WORKING


@router.get("/site-imports/{run_id}", response_model=RecipeSiteImportRunRead)
def get_site_import(run_id: int, session: Session = Depends(get_session)) -> RecipeSiteImportRun:
    run = session.get(RecipeSiteImportRun, run_id)
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recipe site import run not found")
    return run


@router.post("/site-imports/{run_id}/discover", response_model=RecipeSiteImportRunRead)
def discover_site_import(run_id: int, sitemap_only: bool = Query(default=False), session: Session = Depends(get_session)) -> RecipeSiteImportRun:
    try:
        return discover_recipe_candidates(session, run_id, sitemap_only=sitemap_only)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/site-imports/{run_id}/parse-previews", response_model=RecipeSiteImportRunRead)
def parse_site_import_previews_endpoint(run_id: int, limit: int | None = Query(default=None, ge=1, le=100), session: Session = Depends(get_session)) -> RecipeSiteImportRun:
    try:
        return parse_site_import_previews(session, run_id, limit=limit)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/site-imports/{run_id}/candidates", response_model=list[RecipeSiteCandidateUrlRead])
def list_site_import_candidates(run_id: int, session: Session = Depends(get_session)) -> list[RecipeSiteCandidateUrl]:
    if session.get(RecipeSiteImportRun, run_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recipe site import run not found")
    return list(session.exec(select(RecipeSiteCandidateUrl).where(RecipeSiteCandidateUrl.import_run_id == run_id).order_by(RecipeSiteCandidateUrl.id)).all())


@router.get("/site-imports/{run_id}/items", response_model=list[RecipeBulkImportItemRead])
def list_site_import_items(run_id: int, session: Session = Depends(get_session)) -> list[RecipeBulkImportItem]:
    if session.get(RecipeSiteImportRun, run_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recipe site import run not found")
    return list(session.exec(select(RecipeBulkImportItem).where(RecipeBulkImportItem.import_run_id == run_id).order_by(RecipeBulkImportItem.id)).all())


@router.post("/site-imports/{run_id}/import-selected", response_model=list[RecipeBulkImportItemRead])
def import_selected_site_recipes(run_id: int, request: RecipeSiteImportSelectedRequest, session: Session = Depends(get_session)) -> list[RecipeBulkImportItem]:
    try:
        return import_selected_recipes(session, run_id, candidate_ids=request.candidate_ids, item_ids=request.item_ids)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/site-imports/{run_id}/cancel", response_model=RecipeSiteImportRunRead)
def cancel_site_import(run_id: int, session: Session = Depends(get_session)) -> RecipeSiteImportRun:
    run = session.get(RecipeSiteImportRun, run_id)
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recipe site import run not found")
    run.status = "cancelled"
    run.finished_at = utc_now()
    run.updated_at = utc_now()
    session.add(run)
    session.commit()
    session.refresh(run)
    record_audit_log(session, actor="user", module="meals", action="cancel_recipe_site_import", object_type="recipe_site_import_run", object_id=run.id, after=run.model_dump())
    return run


@router.post("/site-imports/{run_id}/retry-failed", response_model=RecipeSiteImportRunRead)
def retry_failed_site_import_items(run_id: int, session: Session = Depends(get_session)) -> RecipeSiteImportRun:
    candidates = session.exec(select(RecipeSiteCandidateUrl).where(RecipeSiteCandidateUrl.import_run_id == run_id, RecipeSiteCandidateUrl.status == "failed")).all()
    for candidate in candidates:
        candidate.status = "discovered"
        candidate.error_message = None
        candidate.updated_at = utc_now()
        session.add(candidate)
    session.commit()
    try:
        return parse_site_import_previews(session, run_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/plans", response_model=list[MealPlanRead])
def list_meal_plans(session: Session = Depends(get_session)) -> list[MealPlan]:
    return list(session.exec(select(MealPlan).order_by(MealPlan.week_start_date.desc(), MealPlan.created_at.desc())).all())


@router.post("/plans", response_model=MealPlanRead, status_code=status.HTTP_201_CREATED)
def create_meal_plan(meal_plan: MealPlanCreate, session: Session = Depends(get_session)) -> MealPlan:
    db_plan = MealPlan.model_validate(meal_plan)
    session.add(db_plan)
    session.commit()
    session.refresh(db_plan)
    return db_plan


@router.get("/plans/{meal_plan_id}/grocery_list", response_model=PlanGroceryList)
def get_plan_grocery_list(meal_plan_id: int, session: Session = Depends(get_session)) -> PlanGroceryList:
    try:
        return build_grocery_list(session, meal_plan_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/plans/{meal_plan_id}/grocery_list/export", response_model=CopyTextResult)
def export_plan_grocery_list(meal_plan_id: int, session: Session = Depends(get_session)) -> CopyTextResult:
    try:
        return CopyTextResult(text=grocery_list_as_checklist(build_grocery_list(session, meal_plan_id)))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/plans/{meal_plan_id}", response_model=MealPlanDetail)
def get_meal_plan(meal_plan_id: int, session: Session = Depends(get_session)) -> MealPlanDetail:
    meal_plan = session.get(MealPlan, meal_plan_id)
    if meal_plan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Meal plan not found")
    return build_meal_plan_detail(session, meal_plan)


@router.patch("/plans/{meal_plan_id}", response_model=MealPlanRead)
def update_meal_plan(meal_plan_id: int, meal_plan_update: MealPlanUpdate, session: Session = Depends(get_session)) -> MealPlan:
    meal_plan = session.get(MealPlan, meal_plan_id)
    if meal_plan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Meal plan not found")
    for field, value in meal_plan_update.model_dump(exclude_unset=True).items():
        setattr(meal_plan, field, value)
    meal_plan.updated_at = utc_now()
    session.add(meal_plan)
    session.commit()
    session.refresh(meal_plan)
    return meal_plan


@router.delete("/plans/{meal_plan_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_meal_plan(meal_plan_id: int, session: Session = Depends(get_session)) -> Response:
    meal_plan = session.get(MealPlan, meal_plan_id)
    if meal_plan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Meal plan not found")
    meal_plan.status = "archived"
    meal_plan.updated_at = utc_now()
    session.add(meal_plan)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/plans/{meal_plan_id}/entries", response_model=MealPlanEntryRead, status_code=status.HTTP_201_CREATED)
def create_meal_plan_entry(meal_plan_id: int, entry: MealPlanEntryCreate, session: Session = Depends(get_session)) -> MealPlanEntry:
    if session.get(MealPlan, meal_plan_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Meal plan not found")
    db_entry = MealPlanEntry.model_validate(entry)
    db_entry.meal_plan_id = meal_plan_id
    session.add(db_entry)
    session.commit()
    session.refresh(db_entry)
    return db_entry


@router.patch("/plans/entries/{entry_id}", response_model=MealPlanEntryRead)
def update_meal_plan_entry(entry_id: int, entry_update: MealPlanEntryUpdate, session: Session = Depends(get_session)) -> MealPlanEntry:
    entry = session.get(MealPlanEntry, entry_id)
    if entry is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Meal plan entry not found")
    old_recipe_id = entry.recipe_id
    old_rating = entry.rating
    for field, value in entry_update.model_dump(exclude_unset=True).items():
        setattr(entry, field, value)
    entry.updated_at = utc_now()
    session.add(entry)
    session.flush()
    changed_fields = entry_update.model_fields_set
    if "recipe_id" in changed_fields or "rating" in changed_fields:
        recipe_ids_to_refresh = {recipe_id for recipe_id in (old_recipe_id, entry.recipe_id) if recipe_id is not None}
        for recipe_id in recipe_ids_to_refresh:
            update_recipe_rating_aggregates(session, recipe_id)
    elif old_rating != entry.rating and entry.recipe_id is not None:
        update_recipe_rating_aggregates(session, entry.recipe_id)
    session.commit()
    session.refresh(entry)
    return entry


@router.patch("/plans/{meal_plan_id}/entries/{entry_id}/rating", response_model=MealPlanEntryRead)
def rate_plan_entry(meal_plan_id: int, entry_id: int, request: MealPlanEntryRatingRequest, session: Session = Depends(get_session)) -> MealPlanEntry:
    try:
        return rate_meal_entry(session, meal_plan_id, entry_id, request.rating)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/plans/{meal_plan_id}/entries/{entry_id}/swap-options", response_model=list[MealPlanEntrySwapOption])
def get_meal_entry_swap_options(
    meal_plan_id: int,
    entry_id: int,
    limit: int = Query(default=3, ge=1, le=6),
    session: Session = Depends(get_session),
) -> list[MealPlanEntrySwapOption]:
    meal_plan = session.get(MealPlan, meal_plan_id)
    if meal_plan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Meal plan not found")
    entry = session.get(MealPlanEntry, entry_id)
    if entry is None or entry.meal_plan_id != meal_plan_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Meal plan entry not found")
    options = meal_entry_swap_options(session, meal_plan, entry, limit=limit)
    return [MealPlanEntrySwapOption(recipe=recipe, score=score) for recipe, score in options]


@router.delete("/plans/entries/{entry_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_meal_plan_entry(entry_id: int, session: Session = Depends(get_session)) -> Response:
    entry = session.get(MealPlanEntry, entry_id)
    if entry is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Meal plan entry not found")
    recipe_id = entry.recipe_id
    session.delete(entry)
    session.flush()
    if recipe_id is not None:
        update_recipe_rating_aggregates(session, recipe_id)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/plans/entries/{entry_id}/mark-made", response_model=MealPlanEntryRead)
def mark_plan_entry_made(entry_id: int, request: MealPlanEntryFeedbackRequest | None = None, session: Session = Depends(get_session)) -> MealPlanEntry:
    try:
        entry = mark_meal_entry_made(session, entry_id, feedback_payload=request.feedback if request else None)
        apply_meal_to_pantry(session, entry)
        complete_meal_entry_block(session, entry)
        session.refresh(entry)
        return entry
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/plans/entries/{entry_id}/mark-skipped", response_model=MealPlanEntryRead)
def mark_plan_entry_skipped(entry_id: int, session: Session = Depends(get_session)) -> MealPlanEntry:
    try:
        return mark_meal_entry_skipped(session, entry_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/plans/generate", response_model=MealPlanRead, status_code=status.HTTP_201_CREATED)
def generate_meal_plan(request: MealPlanGenerateRequest, session: Session = Depends(get_session)) -> MealPlan:
    return generate_simple_meal_plan(session, request)


@router.post("/autopilot/setup-week", response_model=NutritionWeeklyAutopilotSummary)
def setup_weekly_nutrition_autopilot(request: NutritionWeeklyAutopilotRequest, session: Session = Depends(get_session)) -> NutritionWeeklyAutopilotSummary:
    warnings: list[str] = []
    meal_plan, setup_status = _get_or_create_autopilot_plan(session, request, warnings)

    grocery_list = generate_grocery_list_from_meal_plan(session, meal_plan.id or 0, remove_pantry_items=True)
    add_low_stock_items_to_grocery_list(session, grocery_list.id)
    session.refresh(grocery_list)
    shopping_date = _date_for_weekday(meal_plan.week_start_date, request.shopping_day_of_week)
    prep_date = _date_for_weekday(meal_plan.week_start_date, request.prep_day_of_week)

    shopping_trip = _get_or_create_shopping_trip(session, grocery_list, shopping_date)
    meal_prep = _get_or_create_meal_prep(session, meal_plan, prep_date, same_day_as_shopping=prep_date == shopping_date)

    scheduled_blocks: list[TimeBlock] = []
    scheduled_blocks.extend(create_meal_entry_blocks_for_plan(session, meal_plan.id or 0))
    shopping_request = create_grocery_shopping_request(session, shopping_trip)
    shopping_block = _schedule_meals_request_with_warning(session, shopping_request, warnings)
    if shopping_block is not None:
        scheduled_blocks.append(shopping_block)

    prep_request = create_meal_prep_request(session, meal_prep)
    prep_block = _schedule_meals_request_with_warning(session, prep_request, warnings)
    if prep_block is not None:
        scheduled_blocks.append(prep_block)

    session.refresh(grocery_list)
    session.refresh(shopping_trip)
    session.refresh(meal_prep)
    session.refresh(meal_plan)
    record_audit_log(
        session,
        actor="user",
        module="meals",
        action="setup_weekly_nutrition_autopilot",
        object_type="meal_plan",
        object_id=meal_plan.id,
        after={
            "meal_plan_id": meal_plan.id,
            "grocery_list_id": grocery_list.id,
            "shopping_trip_id": shopping_trip.id,
            "meal_prep_session_id": meal_prep.id,
            "scheduled_blocks": [block.id for block in scheduled_blocks],
            "warnings": warnings,
            "setup_status": setup_status,
        },
    )
    return NutritionWeeklyAutopilotSummary(
        meal_plan=meal_plan,
        grocery_list=grocery_list,
        shopping_trip=shopping_trip,
        meal_prep_session=meal_prep,
        scheduled_blocks=scheduled_blocks,
        warnings=warnings,
        setup_status=setup_status,
    )


@router.post("/plans/{meal_plan_id}/duplicate", response_model=MealPlanRead, status_code=status.HTTP_201_CREATED)
def duplicate_plan(meal_plan_id: int, session: Session = Depends(get_session)) -> MealPlan:
    try:
        return duplicate_meal_plan(session, meal_plan_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/recommendations/generate", response_model=RecipeRecommendationRunRead, status_code=status.HTTP_201_CREATED)
def generate_recommendations(request: RecipeRecommendationGenerateRequest, session: Session = Depends(get_session)) -> RecipeRecommendationRun:
    return generate_recipe_recommendations(session, request)


@router.get("/recommendations", response_model=list[RecipeRecommendationRead])
def list_recommendations(session: Session = Depends(get_session)) -> list[RecipeRecommendation]:
    return list(session.exec(select(RecipeRecommendation).order_by(RecipeRecommendation.created_at.desc(), RecipeRecommendation.recommendation_score.desc()).limit(100)).all())


@router.post("/recommendations/{recommendation_id}/plan", response_model=RecipeRecommendationRead)
def mark_recommendation_planned(recommendation_id: int, session: Session = Depends(get_session)) -> RecipeRecommendation:
    recommendation = session.get(RecipeRecommendation, recommendation_id)
    if recommendation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recipe recommendation not found")
    add_recommendation_to_plan(session, recommendation)
    recommendation.status = "planned"
    recommendation.updated_at = utc_now()
    session.add(recommendation)
    recipe = session.get(Recipe, recommendation.recipe_id)
    if recipe is not None:
        recipe.times_planned += 1
        recipe.last_planned_at = utc_now()
        recipe.updated_at = utc_now()
        session.add(recipe)
    session.commit()
    session.refresh(recommendation)
    return recommendation


@router.post("/recommendations/{recommendation_id}/dismiss", response_model=RecipeRecommendationRead)
def dismiss_recommendation(recommendation_id: int, session: Session = Depends(get_session)) -> RecipeRecommendation:
    recommendation = session.get(RecipeRecommendation, recommendation_id)
    if recommendation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recipe recommendation not found")
    recommendation.status = "dismissed"
    recommendation.updated_at = utc_now()
    session.add(recommendation)
    session.commit()
    session.refresh(recommendation)
    return recommendation


@router.get("/grocery-lists", response_model=list[GroceryListRead])
def list_grocery_lists(session: Session = Depends(get_session)) -> list[GroceryList]:
    return list(session.exec(select(GroceryList).order_by(GroceryList.week_start_date.desc(), GroceryList.created_at.desc())).all())


@router.post("/grocery-lists/generate", response_model=GroceryListRead, status_code=status.HTTP_201_CREATED)
def generate_grocery_list(request: GroceryListGenerateRequest, session: Session = Depends(get_session)) -> GroceryList:
    try:
        return generate_grocery_list_from_meal_plan(session, request.meal_plan_id, remove_pantry_items=request.remove_pantry_items)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/grocery-lists/{grocery_list_id}", response_model=GroceryListDetail)
def get_grocery_list(grocery_list_id: int, session: Session = Depends(get_session)) -> GroceryListDetail:
    grocery_list = session.get(GroceryList, grocery_list_id)
    if grocery_list is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Grocery list not found")
    return build_grocery_list_detail(session, grocery_list)


@router.patch("/grocery-lists/{grocery_list_id}", response_model=GroceryListRead)
def update_grocery_list(grocery_list_id: int, grocery_list_update: GroceryListUpdate, session: Session = Depends(get_session)) -> GroceryList:
    grocery_list = session.get(GroceryList, grocery_list_id)
    if grocery_list is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Grocery list not found")
    for field, value in grocery_list_update.model_dump(exclude_unset=True).items():
        setattr(grocery_list, field, value)
    grocery_list.updated_at = utc_now()
    session.add(grocery_list)
    session.commit()
    session.refresh(grocery_list)
    return grocery_list


@router.post("/grocery-lists/{grocery_list_id}/items", response_model=GroceryListItemRead, status_code=status.HTTP_201_CREATED)
def create_grocery_list_item(grocery_list_id: int, item: GroceryListItemCreate, session: Session = Depends(get_session)) -> GroceryListItem:
    if session.get(GroceryList, grocery_list_id) is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Grocery list not found")
    db_item = GroceryListItem.model_validate(item)
    db_item.grocery_list_id = grocery_list_id
    if not db_item.normalized_ingredient_name:
        db_item.normalized_ingredient_name = normalize_ingredient_name(db_item.ingredient_name)
    session.add(db_item)
    session.commit()
    session.refresh(db_item)
    return db_item


@router.patch("/grocery-lists/items/{item_id}", response_model=GroceryListItemRead)
def update_grocery_list_item(item_id: int, item_update: GroceryListItemUpdate, session: Session = Depends(get_session)) -> GroceryListItem:
    item = session.get(GroceryListItem, item_id)
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Grocery list item not found")
    update_data = item_update.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(item, field, value)
    if "ingredient_name" in update_data and "normalized_ingredient_name" not in update_data:
        item.normalized_ingredient_name = normalize_ingredient_name(item.ingredient_name)
    item.updated_at = utc_now()
    session.add(item)
    if update_data.get("checked") is True:
        apply_purchase_to_pantry(session, item)
    elif update_data.get("checked") is False:
        reverse_purchase_from_pantry(session, item)
    else:
        session.commit()
    session.refresh(item)
    return item


@router.delete("/grocery-lists/items/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_grocery_list_item(item_id: int, session: Session = Depends(get_session)) -> Response:
    item = session.get(GroceryListItem, item_id)
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Grocery list item not found")
    session.delete(item)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/grocery-lists/{grocery_list_id}/copy-text", response_model=CopyTextResult)
def copy_grocery_list_text(grocery_list_id: int, session: Session = Depends(get_session)) -> CopyTextResult:
    try:
        return CopyTextResult(text=grocery_list_as_text(session, grocery_list_id))
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/grocery-lists/{grocery_list_id}/mark-completed", response_model=GroceryListRead)
def mark_grocery_list_completed(grocery_list_id: int, session: Session = Depends(get_session)) -> GroceryList:
    grocery_list = session.get(GroceryList, grocery_list_id)
    if grocery_list is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Grocery list not found")
    completed_at = utc_now()
    grocery_list.status = "completed"
    grocery_list.updated_at = completed_at
    for item in session.exec(select(GroceryListItem).where(GroceryListItem.grocery_list_id == grocery_list_id)).all():
        item.checked = True
        item.updated_at = completed_at
        session.add(item)
        apply_purchase_to_pantry(session, item)
    cascaded_trips: list[tuple[ShoppingTrip, dict]] = []
    for trip in session.exec(select(ShoppingTrip).where(ShoppingTrip.grocery_list_id == grocery_list_id)).all():
        if trip.status == "completed":
            continue
        before = trip.model_dump()
        trip.status = "completed"
        trip.completed_at = completed_at
        trip.updated_at = completed_at
        session.add(trip)
        cascaded_trips.append((trip, before))
    session.add(grocery_list)
    session.commit()
    session.refresh(grocery_list)
    for trip, before in cascaded_trips:
        session.refresh(trip)
        record_audit_log(
            session,
            actor="user",
            module="meals",
            action="complete_shopping_trip_from_grocery_list",
            object_type="shopping_trip",
            object_id=trip.id,
            before=before,
            after=trip.model_dump(),
        )
    return grocery_list

@router.get("/pantry/low-stock", response_model=list[PantryItemRead])
def get_low_stock_pantry(session: Session = Depends(get_session)) -> list[PantryItem]:
    return list_low_stock_items(session)


@router.get("/pantry", response_model=list[PantryItemRead])
def list_pantry_items(session: Session = Depends(get_session)) -> list[PantryItem]:
    return list(session.exec(select(PantryItem).where(PantryItem.active == True).order_by(PantryItem.grocery_category, PantryItem.name)).all())  # noqa: E712


@router.post("/pantry", response_model=PantryItemRead, status_code=status.HTTP_201_CREATED)
def create_pantry_item(item: PantryItemCreate, session: Session = Depends(get_session)) -> PantryItem:
    db_item = PantryItem.model_validate(item)
    if not db_item.normalized_name:
        db_item.normalized_name = normalize_ingredient_name(db_item.name)
    sync_pantry_expiry_fields(db_item)
    session.add(db_item)
    session.commit()
    session.refresh(db_item)
    sync_pantry_expiry_review_item(session, db_item)
    session.refresh(db_item)
    return db_item


@router.patch("/pantry/{pantry_item_id}", response_model=PantryItemRead)
def update_pantry_item(pantry_item_id: int, item_update: PantryItemUpdate, session: Session = Depends(get_session)) -> PantryItem:
    item = session.get(PantryItem, pantry_item_id)
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pantry item not found")
    update_data = item_update.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(item, field, value)
    if "name" in update_data and "normalized_name" not in update_data:
        item.normalized_name = normalize_ingredient_name(item.name)
    if "expiration_date" in update_data and "expires_on" not in update_data:
        item.expires_on = item.expiration_date
    elif "expires_on" in update_data and "expiration_date" not in update_data:
        item.expiration_date = item.expires_on
    sync_pantry_expiry_fields(item)
    item.updated_at = utc_now()
    session.add(item)
    session.commit()
    session.refresh(item)
    sync_pantry_expiry_review_item(session, item)
    session.refresh(item)
    return item


@router.delete("/pantry/{pantry_item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_pantry_item(pantry_item_id: int, session: Session = Depends(get_session)) -> Response:
    item = session.get(PantryItem, pantry_item_id)
    if item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Pantry item not found")
    item.active = False
    item.updated_at = utc_now()
    session.add(item)
    session.commit()
    sync_pantry_expiry_review_item(session, item)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/pantry/add-staples-to-grocery-list", response_model=list[GroceryListItemRead])
def add_pantry_staples_to_list(request: PantryStaplesToGroceryListRequest, session: Session = Depends(get_session)) -> list[GroceryListItem]:
    try:
        return add_low_stock_items_to_grocery_list(session, request.grocery_list_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/pantry/low-stock/add-to-grocery-list", response_model=list[GroceryListItemRead])
def add_low_stock_pantry_to_next_list(session: Session = Depends(get_session)) -> list[GroceryListItem]:
    return add_low_stock_items_to_grocery_list(session)


@router.post("/pantry/reset", response_model=PantryResetResult)
def reset_pantry(session: Session = Depends(get_session)) -> PantryResetResult:
    cleared = clear_pantry_items(session)
    run_pantry_expiry_review(session)
    return PantryResetResult(cleared=cleared)


@router.get("/stores", response_model=list[GroceryStoreRead])
def list_grocery_stores(session: Session = Depends(get_session)) -> list[GroceryStore]:
    return list(session.exec(select(GroceryStore).order_by(GroceryStore.preferred.desc(), GroceryStore.name)).all())


@router.post("/stores", response_model=GroceryStoreRead, status_code=status.HTTP_201_CREATED)
def create_grocery_store(store: GroceryStoreCreate, session: Session = Depends(get_session)) -> GroceryStore:
    db_store = GroceryStore.model_validate(store)
    session.add(db_store)
    session.commit()
    session.refresh(db_store)
    return db_store


@router.get("/shopping-trips", response_model=list[ShoppingTripRead])
def list_shopping_trips(session: Session = Depends(get_session)) -> list[ShoppingTrip]:
    return list(session.exec(select(ShoppingTrip).order_by(ShoppingTrip.planned_date.desc(), ShoppingTrip.created_at.desc())).all())


@router.post("/shopping-trips", response_model=ShoppingTripRead, status_code=status.HTTP_201_CREATED)
def create_shopping_trip(trip: ShoppingTripCreate, session: Session = Depends(get_session)) -> ShoppingTrip:
    db_trip = ShoppingTrip.model_validate(trip)
    session.add(db_trip)
    session.flush()
    session.commit()
    session.refresh(db_trip)
    if db_trip.id is not None:
        create_grocery_shopping_request(session, db_trip)
    session.refresh(db_trip)
    return db_trip


@router.patch("/shopping-trips/{trip_id}", response_model=ShoppingTripRead)
def update_shopping_trip(trip_id: int, trip_update: ShoppingTripUpdate, session: Session = Depends(get_session)) -> ShoppingTrip:
    trip = session.get(ShoppingTrip, trip_id)
    if trip is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shopping trip not found")
    for field, value in trip_update.model_dump(exclude_unset=True).items():
        setattr(trip, field, value)
    trip.updated_at = utc_now()
    session.add(trip)
    session.commit()
    session.refresh(trip)
    return trip


@router.delete("/shopping-trips/{trip_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_shopping_trip(trip_id: int, session: Session = Depends(get_session)) -> Response:
    trip = session.get(ShoppingTrip, trip_id)
    if trip is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shopping trip not found")
    session.delete(trip)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/shopping-trips/{trip_id}/request-schedule", response_model=ScheduleRequestRead)
def request_trip_schedule(trip_id: int, session: Session = Depends(get_session)) -> ScheduleRequest:
    trip = session.get(ShoppingTrip, trip_id)
    if trip is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shopping trip not found")
    return create_grocery_shopping_request(session, trip)


@router.post("/shopping-trips/{trip_id}/create-planner-block", response_model=TimeBlockRead)
def create_trip_planner_block(trip_id: int, session: Session = Depends(get_session)) -> TimeBlock:
    request = request_trip_schedule(trip_id, session)
    return schedule_meals_request_now(session, request)


@router.post("/shopping-trips/{trip_id}/complete", response_model=ShoppingTripRead)
def complete_shopping_trip(trip_id: int, session: Session = Depends(get_session)) -> ShoppingTrip:
    trip = session.get(ShoppingTrip, trip_id)
    if trip is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Shopping trip not found")
    completed_at = utc_now()
    trip.status = "completed"
    trip.completed_at = completed_at
    trip.updated_at = completed_at
    session.add(trip)
    session.commit()
    session.refresh(trip)
    return trip


@router.get("/meal-prep", response_model=list[MealPrepSessionRead])
def list_meal_prep_sessions(session: Session = Depends(get_session)) -> list[MealPrepSession]:
    return list(session.exec(select(MealPrepSession).order_by(MealPrepSession.planned_date.desc(), MealPrepSession.created_at.desc())).all())


@router.post("/meal-prep", response_model=MealPrepSessionRead, status_code=status.HTTP_201_CREATED)
def create_meal_prep_session(meal_prep: MealPrepSessionCreate, session: Session = Depends(get_session)) -> MealPrepSession:
    db_session = MealPrepSession.model_validate(meal_prep)
    session.add(db_session)
    session.flush()
    session.commit()
    session.refresh(db_session)
    if db_session.id is not None:
        create_meal_prep_request(session, db_session)
    session.refresh(db_session)
    return db_session


@router.patch("/meal-prep/{session_id}", response_model=MealPrepSessionRead)
def update_meal_prep_session(session_id: int, session_update: MealPrepSessionUpdate, session: Session = Depends(get_session)) -> MealPrepSession:
    meal_prep = session.get(MealPrepSession, session_id)
    if meal_prep is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Meal prep session not found")
    for field, value in session_update.model_dump(exclude_unset=True).items():
        setattr(meal_prep, field, value)
    meal_prep.updated_at = utc_now()
    session.add(meal_prep)
    session.commit()
    session.refresh(meal_prep)
    return meal_prep


@router.delete("/meal-prep/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_meal_prep_session(session_id: int, session: Session = Depends(get_session)) -> Response:
    meal_prep = session.get(MealPrepSession, session_id)
    if meal_prep is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Meal prep session not found")
    session.delete(meal_prep)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/meal-prep/{session_id}/request-schedule", response_model=ScheduleRequestRead)
def request_meal_prep_schedule(session_id: int, session: Session = Depends(get_session)) -> ScheduleRequest:
    meal_prep = session.get(MealPrepSession, session_id)
    if meal_prep is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Meal prep session not found")
    return create_meal_prep_request(session, meal_prep)


@router.post("/meal-prep/{session_id}/create-planner-block", response_model=TimeBlockRead)
def create_meal_prep_planner_block(session_id: int, session: Session = Depends(get_session)) -> TimeBlock:
    request = request_meal_prep_schedule(session_id, session)
    return schedule_meals_request_now(session, request)


@router.post("/meal-prep/{session_id}/complete", response_model=MealPrepSessionRead)
def complete_meal_prep_session(session_id: int, session: Session = Depends(get_session)) -> MealPrepSession:
    meal_prep = session.get(MealPrepSession, session_id)
    if meal_prep is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Meal prep session not found")
    meal_prep.status = "completed"
    meal_prep.updated_at = utc_now()
    session.add(meal_prep)
    session.commit()
    session.refresh(meal_prep)
    return meal_prep
