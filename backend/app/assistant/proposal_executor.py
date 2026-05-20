from __future__ import annotations

import json
from datetime import date, datetime, timezone
from typing import Any

from sqlmodel import Session, select

from ..core.action_items import create_action_item
from ..core.audit_log import record_audit_log
from ..core.backups import create_full_backup
from ..core.feature_flags import is_feature_enabled
from ..core.review_queue import create_review_item, dismiss_review_item, resolve_review_item
from ..core.system_log import record_system_log
from ..fitness.garmin.sync import sync_category
from ..finance_imports.import_service import scan_inbox
from ..insights.engine import run_insights
from ..meals.grocery import generate_grocery_list_from_meal_plan
from ..meals.meal_planning import generate_simple_meal_plan
from ..meals.scheduling_hooks import create_grocery_shopping_request, create_meal_prep_request
from ..models import (
    ActionItemCreate,
    AssistantActionLog,
    AssistantProposal,
    BackupRunRequest,
    CleaningJob,
    CleaningJobChunk,
    MealPlanGenerateRequest,
    MealPrepSession,
    ReminderCreate,
    ReviewItem,
    ScheduleRequest,
    ScheduleRequestCreate,
    ScheduleRequestUpdate,
    ShoppingTrip,
    utc_now,
)
from ..reminders.service import create_reminder
from ..scheduling.schedule_requests import create_schedule_request, update_schedule_request
from .planner_actions import reschedule_blocks_to_window
from .proposal_schema import parse_actions
from .proposal_validator import validate_proposal
from .safety import safe_json


def _input(action: dict[str, Any]) -> dict[str, Any]:
    payload = action.get("input") or action.get("input_json") or {}
    return payload if isinstance(payload, dict) else {}


def _date_value(value: Any) -> date | None:
    if value in {None, ""}:
        return None
    if isinstance(value, date) and not isinstance(value, datetime):
        return value
    return date.fromisoformat(str(value))


def _datetime_value(value: Any) -> datetime | None:
    if value in {None, ""}:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def _action_log(session: Session, proposal: AssistantProposal, action: dict[str, Any]) -> AssistantActionLog:
    log = AssistantActionLog(
        proposal_id=proposal.id,
        action_type=str(action.get("action_type")),
        target_module=action.get("target_module"),
        target_object_type=action.get("target_object_type"),
        target_object_id=action.get("target_object_id"),
        status="pending",
        input_json=safe_json(_input(action)),
    )
    session.add(log)
    session.commit()
    session.refresh(log)
    return log


def _finish_log(session: Session, log: AssistantActionLog, *, status: str, result: Any = None, error: str | None = None) -> None:
    log.status = status
    log.result_json = safe_json(result) if result is not None else None
    log.error_message = error[:4000] if error else None
    log.updated_at = utc_now()
    session.add(log)
    session.commit()


def execute_action(session: Session, action: dict[str, Any]) -> Any:
    action_type = str(action.get("action_type"))
    payload = _input(action)

    if action_type == "create_action_item":
        item = create_action_item(session, ActionItemCreate(**payload), actor="assistant")
        return {"action_item_id": item.id, "title": item.title}

    if action_type == "create_schedule_request":
        request = create_schedule_request(session, ScheduleRequestCreate(**payload), actor="assistant")
        return {"schedule_request_id": request.id, "title": request.title}

    if action_type == "update_schedule_request":
        request_id = payload.get("id") or payload.get("schedule_request_id")
        request = session.get(ScheduleRequest, request_id)
        if request is None:
            raise ValueError("ScheduleRequest not found.")
        update_payload = {key: value for key, value in payload.items() if key not in {"id", "schedule_request_id"}}
        updated = update_schedule_request(session, request, ScheduleRequestUpdate(**update_payload))
        return {"schedule_request_id": updated.id, "status": updated.status}

    if action_type == "create_reminder":
        reminder_payload = {
            **payload,
            "trigger_at": _datetime_value(payload.get("trigger_at")),
            "due_at": _datetime_value(payload.get("due_at")),
        }
        reminder = create_reminder(session, ReminderCreate(**reminder_payload), actor="assistant")
        return {"reminder_id": reminder.id, "title": reminder.title}

    if action_type in {"dismiss_review_item", "resolve_review_item"}:
        review_id = payload.get("review_item_id") or payload.get("id")
        item = session.get(ReviewItem, review_id)
        if item is None:
            raise ValueError("ReviewItem not found.")
        updated = dismiss_review_item(session, item) if action_type == "dismiss_review_item" else resolve_review_item(session, item)
        return {"review_item_id": updated.id, "status": updated.status}

    if action_type == "create_meal_plan":
        request_payload = {
            **payload,
            "week_start_date": _date_value(payload.get("week_start_date") or date.today().isoformat()),
        }
        plan = generate_simple_meal_plan(session, MealPlanGenerateRequest(**request_payload))
        return {"meal_plan_id": plan.id, "name": plan.name}

    if action_type == "generate_grocery_list":
        grocery = generate_grocery_list_from_meal_plan(
            session,
            int(payload["meal_plan_id"]),
            remove_pantry_items=bool(payload.get("remove_pantry_items", False)),
        )
        return {"grocery_list_id": grocery.id, "name": grocery.name}

    if action_type == "create_shopping_trip_request":
        trip = session.get(ShoppingTrip, payload.get("shopping_trip_id") or payload.get("id"))
        if trip is None:
            raise ValueError("ShoppingTrip not found.")
        request = create_grocery_shopping_request(session, trip)
        return {"schedule_request_id": request.id, "shopping_trip_id": trip.id}

    if action_type == "create_meal_prep_request":
        meal_prep = session.get(MealPrepSession, payload.get("meal_prep_session_id") or payload.get("id"))
        if meal_prep is None:
            raise ValueError("MealPrepSession not found.")
        request = create_meal_prep_request(session, meal_prep)
        return {"schedule_request_id": request.id, "meal_prep_session_id": meal_prep.id}

    if action_type == "create_housework_job":
        job = CleaningJob(**payload)
        session.add(job)
        session.commit()
        session.refresh(job)
        record_audit_log(session, actor="assistant", module="housework", action="create_housework_job", object_type="cleaning_job", object_id=job.id, after=job.model_dump())
        return {"cleaning_job_id": job.id, "title": job.title}

    if action_type == "create_housework_schedule_request":
        from ..housework.scheduling_hooks import create_housework_chunk_schedule_request

        chunk = session.get(CleaningJobChunk, payload.get("chunk_id") or payload.get("cleaning_job_chunk_id"))
        if chunk is None:
            raise ValueError("CleaningJobChunk not found.")
        job = session.get(CleaningJob, chunk.cleaning_job_id)
        if job is None:
            raise ValueError("CleaningJob not found.")
        request = create_housework_chunk_schedule_request(session, chunk, job, target_date=_date_value(payload.get("target_date")))
        return {"schedule_request_id": request.id, "cleaning_job_chunk_id": chunk.id}

    if action_type == "create_fitness_schedule_request":
        source_type = payload.get("source_object_type")
        object_id = payload.get("source_object_id") or payload.get("id")
        if source_type == "RunningWorkout":
            from ..fitness.scheduling_hooks import create_running_schedule_request
            from ..models import RunningWorkout

            workout = session.get(RunningWorkout, object_id)
            if workout is None:
                raise ValueError("RunningWorkout not found.")
            request = create_running_schedule_request(session, workout)
            return {"schedule_request_id": request.id, "running_workout_id": workout.id}
        if source_type == "LiftingWorkout":
            from ..fitness.scheduling_hooks import create_lifting_schedule_request
            from ..models import LiftingWorkout

            workout = session.get(LiftingWorkout, object_id)
            if workout is None:
                raise ValueError("LiftingWorkout not found.")
            request = create_lifting_schedule_request(session, workout)
            return {"schedule_request_id": request.id, "lifting_workout_id": workout.id}
        raise ValueError("source_object_type must be RunningWorkout or LiftingWorkout.")

    if action_type == "run_garmin_sync":
        run = sync_category(session, "all")
        return {"garmin_sync_run_id": run.id, "status": run.status, "records_imported": run.records_imported}

    if action_type == "run_finance_scan":
        runs, ignored = scan_inbox(session, stable_seconds=0)
        return {"runs": len(runs), "ignored": ignored}

    if action_type == "run_google_calendar_sync":
        from ..calendar_integrations.google_sync import sync_selected_time_blocks

        result = sync_selected_time_blocks(session)
        return result.model_dump() if hasattr(result, "model_dump") else result

    if action_type == "run_insights":
        run = run_insights(session, run_type=str(payload.get("run_type") or "full"))
        return {"insight_run_id": run.id, "status": run.status, "insights_created": run.insights_created}

    if action_type == "run_backup":
        backup = create_full_backup(session, BackupRunRequest(backup_type="full", backup_folder=payload.get("backup_folder")))
        return {"backup_run_id": backup.id, "status": backup.status, "file_path": backup.file_path}

    if action_type == "open_route":
        return {"navigate": payload.get("route"), "label": payload.get("label")}

    if action_type == "reschedule_blocks_to_window":
        return reschedule_blocks_to_window(
            session,
            time_block_ids=[int(value) for value in payload.get("time_block_ids") or []],
            target_window=str(payload.get("target_window") or ""),
        )

    raise ValueError(f"Unsupported assistant action: {action_type}")


def approve_and_apply_proposal(session: Session, proposal: AssistantProposal) -> AssistantProposal:
    if not is_feature_enabled(session, "assistant_write_actions_enabled", default=False):
        proposal.status = "failed"
        proposal.validation_errors_json = json.dumps(["Assistant write actions are disabled. Enable assistant_write_actions_enabled before applying proposals."])
        proposal.updated_at = utc_now()
        session.add(proposal)
        session.commit()
        record_system_log(session, level="warning", module="assistant", message="Assistant proposal blocked because write actions are disabled", details={"proposal_id": proposal.id})
        return proposal

    errors = validate_proposal(session, proposal)
    if errors:
        proposal.status = "failed"
        proposal.updated_at = utc_now()
        session.add(proposal)
        session.commit()
        record_system_log(session, level="warning", module="assistant", message="Assistant proposal validation failed", details={"proposal_id": proposal.id, "errors": errors})
        create_review_item(
            session,
            source_module="assistant",
            source_object_type="assistant_proposal",
            source_object_id=proposal.id,
            title="Assistant proposal could not be applied",
            description="Validation blocked the proposal before any changes were made: " + "; ".join(errors),
            severity="warning",
            action_url="/assistant",
        )
        return proposal

    proposal.status = "approved"
    proposal.approved_at = utc_now()
    proposal.updated_at = utc_now()
    session.add(proposal)
    session.commit()
    record_audit_log(session, actor="user", module="assistant", action="approve_assistant_proposal", object_type="assistant_proposal", object_id=proposal.id, after=proposal.model_dump())

    failures: list[str] = []
    for action in parse_actions(proposal.proposed_actions_json):
        log = _action_log(session, proposal, action)
        try:
            result = execute_action(session, action)
        except Exception as exc:  # noqa: BLE001 - proposal execution should isolate action failures.
            failures.append(f"{action.get('action_type')}: {exc}")
            _finish_log(session, log, status="failed", error=str(exc))
            record_system_log(session, level="error", module="assistant", message="Assistant action failed", details={"proposal_id": proposal.id, "action_type": action.get("action_type"), "error": str(exc)})
        else:
            _finish_log(session, log, status="applied", result=result)
            record_audit_log(session, actor="assistant", module="assistant", action="apply_assistant_action", object_type="assistant_action", object_id=log.id, after={"proposal_id": proposal.id, "action": action.get("action_type"), "result": result})

    if failures:
        proposal.status = "failed"
        proposal.validation_errors_json = json.dumps(failures)
        create_review_item(
            session,
            source_module="assistant",
            source_object_type="assistant_proposal",
            source_object_id=proposal.id,
            title="Assistant proposal partially failed",
            description="One or more approved assistant actions failed: " + "; ".join(failures),
            severity="important",
            action_url="/assistant",
        )
    else:
        proposal.status = "applied"
        proposal.applied_at = utc_now()
    proposal.updated_at = utc_now()
    session.add(proposal)
    session.commit()
    session.refresh(proposal)
    return proposal
