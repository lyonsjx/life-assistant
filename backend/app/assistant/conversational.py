from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from sqlmodel import Session, select

from ..models import MealPlan, ScheduleRequest, TimeBlock
from ..scheduling.planner_engine import find_slot_for_request
from ..scheduling.time_utils import week_start_for
from .name_resolver import resolve_named_reference
from .planner_actions import find_matching_time_blocks


WEEKDAYS = {
    "monday": 0,
    "mon": 0,
    "tuesday": 1,
    "tue": 1,
    "wednesday": 2,
    "wed": 2,
    "thursday": 3,
    "thu": 3,
    "friday": 4,
    "fri": 4,
    "saturday": 5,
    "sat": 5,
    "sunday": 6,
    "sun": 6,
}


def _today() -> date:
    return date.today()


def _next_week_range() -> tuple[date, date]:
    start = week_start_for(_today()) + timedelta(days=7)
    return start, start + timedelta(days=6)


def _this_week_range() -> tuple[date, date]:
    start = week_start_for(_today())
    return _today(), start + timedelta(days=6)


def _date_from_weekday(value: str, *, next_week: bool = False) -> date | None:
    weekday = WEEKDAYS.get(value.strip().lower())
    if weekday is None:
        return None
    if next_week:
        start, _ = _next_week_range()
        return start + timedelta(days=weekday)
    today = _today()
    offset = (weekday - today.weekday()) % 7
    return today + timedelta(days=offset)


def _date_value(value: Any) -> date | None:
    if value in {None, ""}:
        return None
    if isinstance(value, date):
        return value
    text = str(value).strip().lower()
    if text == "today":
        return _today()
    if text == "tomorrow":
        return _today() + timedelta(days=1)
    if resolved := _date_from_weekday(text):
        return resolved
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        return None


def _date_range(params: dict[str, Any], user_text: str) -> tuple[date, date]:
    lower = user_text.lower()
    if "next week" in lower or str(params.get("date_range") or "").lower() == "next_week":
        return _next_week_range()
    if "this week" in lower or str(params.get("date_range") or "").lower() == "this_week":
        return _this_week_range()
    for key in ["weekday", "day"]:
        value = params.get(key)
        if value:
            target = _date_from_weekday(str(value), next_week="next" in lower)
            if target:
                return target, target
    for name, weekday in WEEKDAYS.items():
        if name in lower or (len(name) > 3 and name[:3] in lower):
            target = _date_from_weekday(name, next_week="next" in lower)
            if target:
                return target, target
    earliest = _date_value(params.get("earliest_date") or params.get("start_date"))
    latest = _date_value(params.get("latest_date") or params.get("end_date"))
    if earliest and latest:
        return earliest, latest
    if earliest:
        return earliest, earliest
    if latest:
        return _today(), latest
    return _today(), _today() + timedelta(days=14)


def _preferred_window(params: dict[str, Any], user_text: str) -> str | None:
    raw = str(params.get("preferred_window") or params.get("preferred_time_of_day") or "").strip().lower()
    if raw in {"morning", "afternoon", "evening", "night"}:
        return raw
    lower = user_text.lower()
    for window in ["morning", "afternoon", "evening", "night"]:
        if window in lower:
            return window
    return None


def _minutes(params: dict[str, Any], default: int = 45) -> int:
    for key in ["estimated_minutes", "duration_minutes", "minutes"]:
        try:
            value = int(params.get(key))
            if 1 <= value <= 1440:
                return value
        except (TypeError, ValueError):
            continue
    return default


def _title(params: dict[str, Any], user_text: str, fallback: str = "Assistant schedule request") -> str:
    value = str(params.get("title") or params.get("name") or "").strip()
    if value:
        return value[:200]
    lower = user_text.lower()
    if "call" in lower:
        return "Call"
    if "planner" in lower or "schedule" in lower:
        return "Scheduled item"
    return fallback


def _category(params: dict[str, Any], user_text: str) -> str:
    raw = str(params.get("requested_category") or params.get("category") or "").strip().lower()
    if raw in {"gym", "workout", "workouts", "training"}:
        return "fitness"
    if raw:
        return raw[:80]
    if any(word in user_text.lower() for word in ["gym", "workout", "run", "lift"]):
        return "fitness"
    if "meal" in user_text.lower():
        return "meals"
    if "finance" in user_text.lower():
        return "finance"
    return "general"


def _slot_preview(session: Session, payload: dict[str, Any]) -> str | None:
    request = ScheduleRequest(
        title=str(payload["title"]),
        requested_category=str(payload["requested_category"]),
        estimated_minutes=int(payload["estimated_minutes"]),
        priority=str(payload.get("priority") or "medium"),
        rigidity=str(payload.get("rigidity") or "flexible"),
        earliest_date=_date_value(payload.get("earliest_date")),
        latest_date=_date_value(payload.get("latest_date")),
        preferred_time_of_day=payload.get("preferred_time_of_day"),
        status="pending",
    )
    slot = find_slot_for_request(session, request, start_date=request.earliest_date or _today(), end_date=request.latest_date or (_today() + timedelta(days=14)))
    if slot is None:
        return None
    target_date, start, end = slot
    return f"Best fit right now: {target_date.isoformat()} {start.strftime('%H:%M')}-{end.strftime('%H:%M')}."


def _schedule_request_proposal(session: Session, *, params: dict[str, Any], user_text: str, find_slot: bool = False) -> dict[str, Any]:
    earliest, latest = _date_range(params, user_text)
    payload = {
        "title": _title(params, user_text),
        "description": params.get("description") or "Created from an Assistant Console proposal.",
        "source_module": "assistant",
        "source_object_type": "assistant_request",
        "requested_category": _category(params, user_text),
        "estimated_minutes": _minutes(params),
        "priority": str(params.get("priority") or "medium"),
        "rigidity": str(params.get("rigidity") or "flexible"),
        "earliest_date": earliest.isoformat(),
        "latest_date": latest.isoformat(),
        "preferred_time_of_day": _preferred_window(params, user_text),
    }
    preview = _slot_preview(session, payload) if find_slot else None
    description = "Create a ScheduleRequest that Planner can place safely."
    if preview:
        description += f" {preview}"
    return {
        "title": f"Add to Planner: {payload['title']}",
        "description": description,
        "human_preview": f"Place \"{payload['title']}\" if you like this slot. {preview}" if preview else f"Ask Planner to place \"{payload['title']}\" between {payload['earliest_date']} and {payload['latest_date']}.",
        "proposal_type": "create_schedule_request",
        "risk_level": "low",
        "requires_approval": True,
        "actions": [{"action_type": "create_schedule_request", "target_module": "planner", "input": payload}],
    }


def _move_blocks_proposal(session: Session, *, params: dict[str, Any], user_text: str) -> dict[str, Any]:
    start, end = _date_range(params, user_text)
    target_window = _preferred_window(params, user_text) or str(params.get("target_window") or "morning").lower()
    category = _category(params, user_text)
    query = str(params.get("query") or params.get("block_query") or "").strip() or ("workout" if "workout" in user_text.lower() or "gym" in user_text.lower() else "")
    blocks = find_matching_time_blocks(session, start_date=start, end_date=end, category=category, query=query)
    block_ids = [block.id for block in blocks if block.id is not None]
    titles = ", ".join(block.title for block in blocks[:4])
    if len(blocks) > 4:
        titles += f", and {len(blocks) - 4} more"
    return {
        "title": f"Move {category} blocks to {target_window}",
        "description": "Move matching Planner blocks only after approval. Existing overlap checks still run.",
        "human_preview": f"Move {len(block_ids)} {category} block{'s' if len(block_ids) != 1 else ''} ({titles or 'none found'}) to {target_window}.",
        "proposal_type": "reschedule_blocks",
        "risk_level": "medium",
        "requires_approval": True,
        "actions": [
            {
                "action_type": "reschedule_blocks_to_window",
                "target_module": "planner",
                "input": {
                    "time_block_ids": block_ids,
                    "target_window": target_window,
                    "start_date": start.isoformat(),
                    "end_date": end.isoformat(),
                    "category": category,
                },
            }
        ],
    }


def _meal_plan_proposal(session: Session, *, params: dict[str, Any], user_text: str) -> dict[str, Any]:
    named = params.get("meal_plan") or params.get("meal_plan_name")
    if named:
        resolved = resolve_named_reference(session, "meal_plan", str(named))
        if resolved:
            plan = session.get(MealPlan, resolved.id)
            return {
                "title": f"Generate grocery list for {resolved.label}",
                "description": "Use the existing named meal plan.",
                "human_preview": f"Generate a grocery list from {resolved.label}.",
                "proposal_type": "generate_grocery_list",
                "risk_level": "low",
                "requires_approval": True,
                "actions": [{"action_type": "generate_grocery_list", "target_module": "meals", "input": {"meal_plan_id": resolved.id, "remove_pantry_items": False}}],
                "resolved_references": {"meal_plan": {"id": resolved.id, "label": resolved.label, "alternatives": resolved.alternatives, "week_start_date": plan.week_start_date.isoformat() if plan else None}},
            }
    start, _ = _next_week_range() if "next week" in user_text.lower() else _this_week_range()
    return {
        "title": "Generate meal plan",
        "description": "Create a deterministic meal plan from the recipe library.",
        "human_preview": f"Generate a meal plan for the week of {start.isoformat()} using your recipe library.",
        "proposal_type": "create_meal_plan",
        "risk_level": "low",
        "requires_approval": True,
        "actions": [{"action_type": "create_meal_plan", "target_module": "meals", "input": {"week_start_date": start.isoformat(), "exploration_ratio": params.get("exploration_ratio", 0.25)}}],
    }


def _finance_review_proposal(session: Session, *, params: dict[str, Any], user_text: str) -> dict[str, Any]:
    query = str(params.get("account") or params.get("account_name") or user_text).strip()
    resolved = resolve_named_reference(session, "financial_account", query)
    route = "/finance"
    label = "Finance review"
    if resolved:
        route = f"/finance?account_id={resolved.id}&view=transactions"
        label = f"Finance review for {resolved.label}"
    return {
        "title": label,
        "description": "Open Finance filtered to the account if it could be resolved.",
        "human_preview": f"Open {label}.",
        "proposal_type": "open_finance_review",
        "risk_level": "low",
        "requires_approval": True,
        "actions": [{"action_type": "open_route", "target_module": "finance", "input": {"route": route, "label": label}}],
    }


def proposal_payload_from_intent(session: Session, *, command_key: str | None, parameters: dict[str, Any], user_text: str) -> dict[str, Any] | None:
    if command_key in {"schedule_request.add", "planner.find_slot_for"}:
        return _schedule_request_proposal(session, params=parameters, user_text=user_text, find_slot=command_key == "planner.find_slot_for")
    if command_key == "planner.move_blocks_to_window":
        return _move_blocks_proposal(session, params=parameters, user_text=user_text)
    if command_key == "meals.plan_by_name":
        return _meal_plan_proposal(session, params=parameters, user_text=user_text)
    if command_key == "finance.review_summary_for_account":
        return _finance_review_proposal(session, params=parameters, user_text=user_text)
    return None


def deterministic_conversational_proposal(session: Session, user_text: str) -> dict[str, Any] | None:
    lower = user_text.lower()
    if "move" in lower and any(word in lower for word in ["gym", "workout", "fitness"]) and any(word in lower for word in ["morning", "afternoon", "evening", "night"]):
        return _move_blocks_proposal(session, params={}, user_text=user_text)
    if "find" in lower and ("slot" in lower or "time" in lower or "minutes" in lower):
        return _schedule_request_proposal(session, params={}, user_text=user_text, find_slot=True)
    if "planner" in lower or "schedule" in lower or "wednesday night" in lower:
        return _schedule_request_proposal(session, params={}, user_text=user_text, find_slot=False)
    if "meal" in lower and ("plan" in lower or "favorite" in lower):
        return _meal_plan_proposal(session, params={}, user_text=user_text)
    if "finance" in lower and ("review" in lower or "account" in lower):
        return _finance_review_proposal(session, params={}, user_text=user_text)
    return None
