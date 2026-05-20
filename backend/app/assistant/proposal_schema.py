from __future__ import annotations

import json
from typing import Any

from ..models import AssistantProposal, AssistantProposalCreate
from .safety import safe_json


def parse_actions(value: str | None) -> list[dict[str, Any]]:
    if not value:
        return []
    try:
        loaded = json.loads(value)
    except json.JSONDecodeError:
        return []
    if isinstance(loaded, list):
        return [item for item in loaded if isinstance(item, dict)]
    return []


def _input(action: dict[str, Any]) -> dict[str, Any]:
    value = action.get("input") or action.get("input_json") or {}
    return value if isinstance(value, dict) else {}


def human_preview_for_actions(actions: list[dict[str, Any]], fallback: str | None = None) -> str:
    if not actions:
        return (fallback or "Review the assistant proposal before approving.").strip()[:400]
    action = actions[0]
    action_type = str(action.get("action_type") or "action")
    payload = _input(action)
    if action_type == "create_schedule_request":
        title = payload.get("title") or "this request"
        minutes = payload.get("estimated_minutes")
        category = payload.get("requested_category") or "planner"
        window = payload.get("preferred_time_of_day")
        dates = "the allowed date window"
        if payload.get("earliest_date") and payload.get("latest_date"):
            dates = f"{payload['earliest_date']} to {payload['latest_date']}"
        elif payload.get("latest_date"):
            dates = f"by {payload['latest_date']}"
        window_text = f" in the {window}" if window else ""
        minute_text = f" for {minutes} minutes" if minutes else ""
        return f"Ask Planner to place \"{title}\"{minute_text}{window_text} ({category}) between {dates}."[:400]
    if action_type == "reschedule_blocks_to_window":
        count = len(payload.get("time_block_ids") or [])
        window = payload.get("target_window") or "the requested window"
        label = "block" if count == 1 else "blocks"
        return f"Move {count} planner {label} to {window} where there is room."[:400]
    if action_type == "create_meal_plan":
        week = payload.get("week_start_date") or "the selected week"
        return f"Generate a meal plan for the week of {week} using the selected preferences."[:400]
    if action_type == "generate_grocery_list":
        return f"Generate a grocery list from meal plan {payload.get('meal_plan_id')}."[:400]
    if action_type == "open_route":
        label = payload.get("label") or payload.get("route") or "the requested page"
        return f"Open {label}."[:400]
    if action_type == "create_action_item":
        return f"Create an action item: {payload.get('title') or 'Review assistant suggestion'}."[:400]
    return (fallback or f"Apply assistant action: {action_type}.").strip()[:400]


def proposal_from_json(data: dict[str, Any], *, conversation_id: int | None = None, user_message_id: int | None = None, assistant_message_id: int | None = None) -> AssistantProposalCreate:
    actions = data.get("actions") or data.get("proposed_actions") or []
    action_list = actions if isinstance(actions, list) else []
    preview = str(data.get("human_preview") or "").strip()
    if not preview:
        preview = human_preview_for_actions(action_list, fallback=data.get("description") or data.get("title"))
    return AssistantProposalCreate(
        conversation_id=conversation_id,
        user_message_id=user_message_id,
        assistant_message_id=assistant_message_id,
        title=str(data.get("title") or "Assistant proposal")[:220],
        description=data.get("description"),
        human_preview=preview[:400],
        proposal_type=str(data.get("proposal_type") or "other"),
        status="proposed",
        proposed_actions_json=safe_json(action_list),
        validation_errors_json=None,
        risk_level=str(data.get("risk_level") or "low"),
        requires_approval=bool(data.get("requires_approval", True)),
    )


def action_summary(proposal: AssistantProposal) -> list[str]:
    rows: list[str] = []
    for action in parse_actions(proposal.proposed_actions_json):
        rows.append(str(action.get("action_type") or "unknown action"))
    return rows
