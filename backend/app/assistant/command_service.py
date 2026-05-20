from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from typing import Any

from sqlmodel import Session, select

from ..calendar_integrations.google_busy_import import import_google_busy_events
from ..calendar_integrations.google_sync import sync_selected_time_blocks
from ..core.action_items import create_action_item
from ..core.audit_log import record_audit_log
from ..core.backups import create_full_backup
from ..core.review_queue import create_review_item
from ..core.review_queue import get_review_summary
from ..core.system_log import record_system_log
from ..core.health_checks import get_core_health
from ..finance_imports.import_service import get_import_settings, scan_inbox
from ..fitness.garmin.sync import sync_category
from ..housework.scheduling import schedule_chunks
from ..insights.engine import run_insights
from ..meals.grocery import generate_grocery_list_from_meal_plan
from ..meals.meal_planning import generate_simple_meal_plan
from ..meals.scheduling_hooks import create_grocery_shopping_request, create_meal_prep_request
from ..models import (
    ActionItemCreate,
    BackupRunRequest,
    CleaningJob,
    CommandRegistryItem,
    CommandRunRequest,
    CommandRunResult,
    FinancialAccount,
    MealPlan,
    MealPlanGenerateRequest,
    MealPrepSession,
    ReminderCreate,
    ScheduleRequestCreate,
    ScheduleRequest,
    ShoppingTrip,
)
from ..reminders.service import create_reminder
from ..scheduling.conflict_detection import detect_schedule_conflicts
from ..scheduling.planner_engine import find_slot_for_request, process_pending_requests
from ..scheduling.schedule_requests import create_schedule_request
from .name_resolver import resolve_named_reference
from .planner_actions import find_matching_time_blocks, reschedule_blocks_to_window
from .command_registry import command_available, seed_command_registry


NAVIGATION_TARGETS = {
    "open.today": "today",
    "open.weekly_review": "review",
    "open.planner": "planner",
    "open.insights": "insights",
    "open.review_queue": "review",
    "open.system": "system",
    "fitness.log_run": "fitness",
    "fitness.log_lift": "fitness",
    "system.health": "system",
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
        if command_key == "system.health":
            health = get_core_health(session)
            return {"navigate": NAVIGATION_TARGETS[command_key], "health": health.model_dump() if hasattr(health, "model_dump") else health}
        return {"navigate": NAVIGATION_TARGETS[command_key]}

    if command_key == "review.show_critical":
        return {"navigate": "review", "route": "/review?severity=critical"}

    if command_key == "review.summary":
        summary = get_review_summary(session)
        return {"navigate": "review", "summary": summary.model_dump()}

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

    if command_key == "reminder.add":
        if not params.get("title"):
            raise ValueError("title is required.")
        reminder_payload = {"source_module": "assistant", "source_object_type": "Command", "reminder_type": "time_based", **params}
        reminder_payload["trigger_at"] = _datetime_value(reminder_payload.get("trigger_at"))
        if reminder_payload.get("due_at"):
            reminder_payload["due_at"] = _datetime_value(reminder_payload.get("due_at"))
        reminder = create_reminder(session, ReminderCreate(**reminder_payload), actor="assistant")
        return {"reminder_id": reminder.id, "title": reminder.title}

    if command_key == "insights.run":
        run = run_insights(session, run_type="full")
        return {"insight_run_id": run.id, "status": run.status, "insights_created": run.insights_created}

    if command_key == "insights.run_weekly":
        today = _date_value(params.get("date"))
        week_start = today - timedelta(days=today.weekday())
        run = run_insights(session, run_type="weekly", start_date=week_start, end_date=week_start + timedelta(days=6))
        return {"insight_run_id": run.id, "status": run.status, "week_start": week_start.isoformat()}

    if command_key == "scheduling.process_pending":
        start = _date_value(params.get("start_date"))
        end = _date_value(params.get("end_date"), fallback=start)
        result = process_pending_requests(session, start_date=start, end_date=end)
        return result.model_dump()

    if command_key == "scheduling.detect_conflicts":
        conflicts = detect_schedule_conflicts(session, start_date=_date_value(params.get("start_date")), end_date=_date_value(params.get("end_date"), fallback=date.today()))
        return {"conflicts": len(conflicts), "conflict_ids": [conflict.id for conflict in conflicts]}

    if command_key == "calendar.sync":
        result = sync_selected_time_blocks(session)
        return result.model_dump() if hasattr(result, "model_dump") else result

    if command_key == "calendar.import_busy":
        result = import_google_busy_events(session)
        return result.model_dump() if hasattr(result, "model_dump") else result

    if command_key == "garmin.sync":
        run = sync_category(session, "all")
        return {"garmin_sync_run_id": run.id, "status": run.status, "records_imported": run.records_imported, "error_message": run.error_message}

    if command_key == "finance.open_inbox":
        settings = get_import_settings(session)
        return {"open_path": settings.default_watch_folder, "message": "Open this folder in Finder to add downloaded finance files."}

    if command_key == "finance.scan":
        runs, ignored = scan_inbox(session, stable_seconds=0)
        return {"runs": len(runs), "ignored": ignored}

    if command_key == "finance.review_summary_for_account":
        query = str(params.get("account") or params.get("account_name") or "").strip()
        resolved = resolve_named_reference(session, "financial_account", query) if query else None
        account = session.get(FinancialAccount, resolved.id) if resolved else None
        return {
            "navigate": "finance",
            "route": f"/finance?account_id={account.id}&view=transactions" if account and account.id else "/finance",
            "account_id": account.id if account else None,
            "account_name": account.name if account else None,
        }

    if command_key == "meals.generate_grocery_list":
        if not params.get("meal_plan_id"):
            raise ValueError("meal_plan_id is required.")
        grocery = generate_grocery_list_from_meal_plan(session, int(params["meal_plan_id"]), remove_pantry_items=bool(params.get("remove_pantry_items", False)))
        return {"grocery_list_id": grocery.id, "name": grocery.name}

    if command_key == "meals.generate_plan":
        request_payload = {"week_start_date": _date_value(params.get("week_start_date")).isoformat(), **params}
        plan = generate_simple_meal_plan(session, MealPlanGenerateRequest(**request_payload))
        return {"meal_plan_id": plan.id, "name": plan.name}

    if command_key == "meals.plan_by_name":
        query = str(params.get("meal_plan") or params.get("meal_plan_name") or params.get("name") or "").strip()
        resolved = resolve_named_reference(session, "meal_plan", query) if query else None
        if resolved:
            plan = session.get(MealPlan, resolved.id)
            return {"meal_plan_id": resolved.id, "name": resolved.label, "week_start_date": plan.week_start_date.isoformat() if plan else None, "navigate": "meals"}
        request_payload = {"week_start_date": _date_value(params.get("week_start_date")).isoformat(), **params}
        plan = generate_simple_meal_plan(session, MealPlanGenerateRequest(**request_payload))
        return {"meal_plan_id": plan.id, "name": plan.name, "created": True}

    if command_key == "meals.schedule_shopping":
        trip = session.get(ShoppingTrip, params.get("shopping_trip_id") or params.get("id"))
        if trip is None:
            raise ValueError("shopping_trip_id is required.")
        request = create_grocery_shopping_request(session, trip)
        return {"schedule_request_id": request.id, "shopping_trip_id": trip.id}

    if command_key == "meals.schedule_prep":
        meal_prep = session.get(MealPrepSession, params.get("meal_prep_session_id") or params.get("id"))
        if meal_prep is None:
            raise ValueError("meal_prep_session_id is required.")
        request = create_meal_prep_request(session, meal_prep)
        return {"schedule_request_id": request.id, "meal_prep_session_id": meal_prep.id}

    if command_key == "housework.generate_week":
        result = schedule_chunks(session, week_start=_date_value(params.get("week_start")))
        return result.model_dump()

    if command_key == "housework.add_job":
        if not params.get("title"):
            raise ValueError("title is required.")
        job = CleaningJob(**params)
        session.add(job)
        session.commit()
        session.refresh(job)
        return {"cleaning_job_id": job.id, "title": job.title}

    if command_key == "backup.run_full":
        backup = create_full_backup(session, BackupRunRequest(backup_type="full", backup_folder=params.get("backup_folder")))
        return {"backup_run_id": backup.id, "status": backup.status, "file_path": backup.file_path}

    raise ValueError(f"Command is not implemented: {command_key}")
