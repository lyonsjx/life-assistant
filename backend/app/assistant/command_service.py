from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any

from sqlmodel import Session, select

from ..core.action_items import create_action_item
from ..core.audit_log import record_audit_log
from ..core.review_queue import create_review_item
from ..core.system_log import record_system_log
from ..models import (
    ActionItemCreate,
    CommandRegistryItem,
    CommandRunRequest,
    CommandRunResult,
    ScheduleRequestCreate,
    ScheduleRequest,
)
from ..scheduling.conflict_detection import detect_schedule_conflicts
from ..scheduling.planner_engine import find_slot_for_request, process_pending_requests
from ..scheduling.schedule_requests import create_schedule_request
from .planner_actions import find_matching_time_blocks, reschedule_blocks_to_window
from .command_registry import command_available, seed_command_registry


NAVIGATION_TARGETS = {
    "open.today": "today",
    "open.planner": "planner",
    "fitness.log_lift": "fitness",
}


def _date_value(value: Any, fallback: date | None = None) -> date:
    if value in {None, ""}:
        return fallback or date.today()
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    return date.fromisoformat(str(value))


def _datetime_value(value: Any) -> datetime:
    if value in {None, ""}:
        return datetime.now(timezone.utc)
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _result(command_key: str, status: str, message: str, result_json: dict | None = None) -> CommandRunResult:
    return CommandRunResult(command_key=command_key, status=status, message=message, result_json=result_json or {})


def _missing(command_key: str, *fields: str) -> CommandRunResult:
    return _result(command_key, "needs_parameters", "Missing required parameters: " + ", ".join(fields), {"required": list(fields)})


def run_command(session: Session, command_key: str, request: CommandRunRequest | None = None) -> CommandRunResult:
    seed_command_registry(session)
    command = session.exec(select(CommandRegistryItem).where(CommandRegistryItem.command_key == command_key)).first()
    if command is None:
        return _result(command_key, "not_found", "Command not found.")

    available, reason = command_available(session, command)
    if not available:
        return _result(command_key, "unavailable", reason or "Command unavailable.")
    if command.requires_confirmation and not (request and request.confirmed):
        return _result(command_key, "needs_confirmation", f"{command.title} requires confirmation.", {"requires_confirmation": True})

    params = request.parameters if request else {}
    try:
        result = _execute_command(session, command_key, params)
    except Exception as exc:  # noqa: BLE001 - command execution should return user-visible failure.
        record_system_log(session, level="error", module="assistant", message="Command failed", details={"command_key": command_key, "error": str(exc)})
        if command.requires_confirmation:
            create_review_item(
                session,
                source_module="assistant",
                source_object_type="command",
                source_object_id=command.id,
                title=f"Command failed: {command.title}",
                description=str(exc),
                severity="warning",
                action_url="/assistant",
            )
        return _result(command_key, "failed", str(exc))

    record_audit_log(
        session,
        actor="user",
        module="assistant",
        action="execute_command",
        object_type="command",
        object_id=command.id,
        after={"command_key": command_key, "parameters": params, "result": result},
    )
    return _result(command_key, "completed", f"{command.title} completed.", result)


def _execute_command(session: Session, command_key: str, params: dict[str, Any]) -> dict[str, Any]:
    if command_key in NAVIGATION_TARGETS:
        return {"navigate": NAVIGATION_TARGETS[command_key]}

    if command_key == "action.add":
        if not params.get("title"):
            raise ValueError("title is required.")
        item = create_action_item(session, ActionItemCreate(**{"source_module": "assistant", **params}), actor="assistant")
        return {"action_item_id": item.id, "title": item.title}

    if command_key == "schedule_request.add":
        if not params.get("title"):
            raise ValueError("title is required.")
        schedule_request = create_schedule_request(session, ScheduleRequestCreate(**params), actor="assistant")
        return {"schedule_request_id": schedule_request.id, "title": schedule_request.title}

    if command_key == "planner.find_slot_for":
        if not params.get("title"):
            raise ValueError("title is required.")
        start = _date_value(params.get("earliest_date") or params.get("start_date"))
        end = _date_value(params.get("latest_date") or params.get("end_date"), fallback=start + timedelta(days=14))
        request = ScheduleRequest(
            title=str(params["title"]),
            requested_category=str(params.get("requested_category") or params.get("category") or "general"),
            estimated_minutes=int(params.get("estimated_minutes") or params.get("minutes") or 30),
            priority=str(params.get("priority") or "medium"),
            rigidity=str(params.get("rigidity") or "flexible"),
            earliest_date=start,
            latest_date=end,
            preferred_time_of_day=params.get("preferred_window") or params.get("preferred_time_of_day"),
            status="pending",
        )
        slot = find_slot_for_request(session, request, start_date=start, end_date=end)
        if slot is None:
            return {"found": False, "reason": "No open slot fits inside that allowed date window."}
        target_date, start_time, end_time = slot
        return {"found": True, "target_date": target_date.isoformat(), "start_time": start_time.isoformat(timespec="minutes"), "end_time": end_time.isoformat(timespec="minutes")}

    if command_key == "planner.move_blocks_to_window":
        start = _date_value(params.get("start_date"), fallback=date.today())
        end = _date_value(params.get("end_date"), fallback=start + timedelta(days=6))
        block_ids = params.get("time_block_ids")
        if not block_ids:
            blocks = find_matching_time_blocks(
                session,
                start_date=start,
                end_date=end,
                category=params.get("category") or params.get("requested_category"),
                query=params.get("query") or params.get("block_query"),
            )
            block_ids = [block.id for block in blocks if block.id is not None]
        if not block_ids:
            raise ValueError("No matching planner blocks were found.")
        return reschedule_blocks_to_window(session, time_block_ids=[int(value) for value in block_ids], target_window=str(params.get("target_window") or params.get("preferred_window") or "morning"))

    if command_key == "scheduling.process_pending":
        start = _date_value(params.get("start_date"))
        end = _date_value(params.get("end_date"), fallback=start)
        result = process_pending_requests(session, start_date=start, end_date=end)
        return result.model_dump()

    if command_key == "scheduling.detect_conflicts":
        conflicts = detect_schedule_conflicts(session, start_date=_date_value(params.get("start_date")), end_date=_date_value(params.get("end_date"), fallback=date.today()))
        return {"conflicts": len(conflicts), "conflict_ids": [conflict.id for conflict in conflicts]}

    raise ValueError(f"Command is not implemented: {command_key}")
