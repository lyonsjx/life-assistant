from __future__ import annotations

from datetime import date, datetime
from typing import Any

from sqlmodel import Session

from ..core.feature_flags import is_feature_enabled
from ..models import AssistantProposal, Reminder, ReviewItem, ScheduleRequest, utc_now
from .proposal_schema import parse_actions
from .safety import ALLOWED_ACTION_TYPES, DISALLOWED_ACTION_TYPES, has_secret_key, safe_json


REQUIRED_FIELDS: dict[str, set[str]] = {
    "create_action_item": {"title"},
    "create_schedule_request": {"title", "estimated_minutes", "requested_category"},
    "update_schedule_request": {"schedule_request_id"},
    "create_reminder": {"title", "trigger_at"},
    "dismiss_review_item": {"review_item_id"},
    "resolve_review_item": {"review_item_id"},
    "create_meal_plan": {"week_start_date"},
    "generate_grocery_list": {"meal_plan_id"},
    "create_shopping_trip_request": {"grocery_list_id"},
    "create_meal_prep_request": {"meal_plan_id"},
    "create_housework_job": {"title", "estimated_minutes"},
    "create_housework_schedule_request": {"cleaning_job_chunk_id"},
    "create_fitness_schedule_request": {"workout_type", "workout_id"},
    "run_garmin_sync": set(),
    "run_finance_scan": set(),
    "run_google_calendar_sync": set(),
    "run_insights": set(),
    "run_backup": set(),
    "open_route": {"route"},
    "reschedule_blocks_to_window": {"time_block_ids", "target_window"},
}

FEATURE_BY_ACTION = {
    "run_garmin_sync": "garmin_connect_import_enabled",
    "run_google_calendar_sync": "google_calendar_sync_enabled",
    "run_finance_scan": "finance_imports_enabled",
    "run_insights": "insights_enabled",
    "create_reminder": "reminders_enabled",
    "create_meal_plan": "meals_enabled",
    "generate_grocery_list": "meals_enabled",
    "create_housework_job": "housework_enabled",
}


def _input(action: dict[str, Any]) -> dict[str, Any]:
    value = action.get("input") or action.get("input_json") or {}
    return value if isinstance(value, dict) else {}


def _validate_date(value: Any, field: str, errors: list[str]) -> None:
    if value is None:
        return
    try:
        date.fromisoformat(str(value))
    except ValueError:
        errors.append(f"{field} must be YYYY-MM-DD")


def _validate_datetime(value: Any, field: str, errors: list[str]) -> None:
    if value is None:
        return
    try:
        datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        errors.append(f"{field} must be an ISO datetime")


def validate_proposal(session: Session, proposal: AssistantProposal) -> list[str]:
    errors: list[str] = []
    actions = parse_actions(proposal.proposed_actions_json)
    if not actions:
        errors.append("Proposal has no actions")
    if has_secret_key(actions):
        errors.append("Proposal includes fields that look like secrets")
    for index, action in enumerate(actions, start=1):
        action_type = str(action.get("action_type") or "")
        if not action_type:
            errors.append(f"Action {index} is missing action_type")
            continue
        if action_type in DISALLOWED_ACTION_TYPES:
            errors.append(f"Action {index} uses disallowed action_type {action_type}; this action is not allowed")
            continue
        if action_type not in ALLOWED_ACTION_TYPES:
            errors.append(f"Action {index} uses unknown action_type {action_type}")
            continue
        flag = FEATURE_BY_ACTION.get(action_type)
        if flag and not is_feature_enabled(session, flag, default=True):
            errors.append(f"Action {index} requires disabled feature flag {flag}")
        payload = _input(action)
        for field in REQUIRED_FIELDS.get(action_type, set()):
            if payload.get(field) in (None, ""):
                errors.append(f"Action {index} missing required field {field}")
        if "time_block" in action_type or payload.get("target_object_type") == "TimeBlock":
            errors.append(f"Action {index} may not directly create or mutate TimeBlocks")
        if action_type == "update_schedule_request":
            request = session.get(ScheduleRequest, payload.get("schedule_request_id"))
            if request is None:
                errors.append(f"Action {index} references a missing ScheduleRequest")
        if action_type in {"dismiss_review_item", "resolve_review_item"}:
            review = session.get(ReviewItem, payload.get("review_item_id"))
            if review is None:
                errors.append(f"Action {index} references a missing ReviewItem")
        if action_type == "create_reminder":
            _validate_datetime(payload.get("trigger_at"), "trigger_at", errors)
        if action_type == "reschedule_blocks_to_window":
            ids = payload.get("time_block_ids")
            if not isinstance(ids, list) or not ids:
                errors.append(f"Action {index} needs at least one time_block_id")
            if str(payload.get("target_window") or "").lower() not in {"morning", "afternoon", "evening", "night"}:
                errors.append(f"Action {index} target_window must be morning, afternoon, evening, or night")
        for field in ["earliest_date", "latest_date", "week_start_date", "planned_date"]:
            _validate_date(payload.get(field), field, errors)
        for field in ["start_date", "end_date"]:
            _validate_date(payload.get(field), field, errors)
    proposal.validation_errors_json = safe_json(errors) if errors else None
    proposal.updated_at = utc_now()
    session.add(proposal)
    session.commit()
    session.refresh(proposal)
    return errors
