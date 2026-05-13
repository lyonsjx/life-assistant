from __future__ import annotations

from datetime import date, timedelta
from typing import Any

from sqlmodel import Session, select

from ..calendar_integrations.google_sync import get_google_integration
from ..core.health_checks import get_core_health
from ..dashboard.today_service import get_today_dashboard
from ..dashboard.weekly_review_service import get_weekly_review_dashboard
from ..insights.engine import active_insights
from ..models import (
    ActionItem,
    AssistantContextPreview,
    FinanceImportRun,
    GarminDailyStepMetric,
    GarminIntegration,
    GarminVO2MaxMetric,
    Reminder,
    ReviewItem,
    ScheduleConflict,
    ScheduleRequest,
    utc_now,
)
from ..scheduling.time_utils import week_start_for
from .safety import scrub_secrets


def build_context(session: Session, *, target_date: date | None = None, mode: str = "standard") -> dict[str, Any]:
    target = target_date or date.today()
    week_start = week_start_for(target)
    today = get_today_dashboard(session, target)
    weekly = get_weekly_review_dashboard(session, week_start)
    google = get_google_integration(session)
    garmin = session.exec(select(GarminIntegration).order_by(GarminIntegration.id)).first()
    latest_steps = session.exec(select(GarminDailyStepMetric).order_by(GarminDailyStepMetric.date.desc())).first()
    latest_vo2 = session.exec(select(GarminVO2MaxMetric).order_by(GarminVO2MaxMetric.date.desc(), GarminVO2MaxMetric.created_at.desc())).first()
    failed_imports = list(session.exec(select(FinanceImportRun).where(FinanceImportRun.status == "failed").limit(10)).all())
    context = {
        "date": target.isoformat(),
        "week_start": week_start.isoformat(),
        "today": {
            "time_blocks": [{"id": item.id, "title": item.title, "category": item.category, "status": item.status, "start_time": str(item.start_time), "end_time": str(item.end_time)} for item in today.today_time_blocks[:12]],
            "top_actions": [{"id": item.id, "title": item.title, "priority": item.priority, "status": item.status} for item in today.top_priority_action_items[:8]],
            "review_items": [{"id": item.id, "title": item.title, "severity": item.severity, "source_module": item.source_module} for item in today.open_review_items[:8]],
            "reminders": [{"id": item.id, "title": item.title, "priority": item.priority, "status": item.status, "trigger_at": item.trigger_at} for item in today.reminders_today[:8]],
            "conflicts": [{"id": item.id, "title": item.title, "severity": item.severity, "type": item.conflict_type} for item in today.conflicts_for_today[:8]],
            "insights": [{"id": item.id, "title": item.title, "severity": item.severity, "source_module": item.source_module} for item in today.top_insights[:8]],
            "setup_warnings": today.setup_warnings[:8],
        },
        "weekly": {
            "completed_blocks": len(weekly.completed_blocks),
            "skipped_blocks": len(weekly.skipped_blocks),
            "open_review_items": len(weekly.open_review_items),
            "schedule_conflicts": len(weekly.schedule_conflicts),
            "weekly_insights": [{"id": item.id, "title": item.title, "severity": item.severity, "source_module": item.source_module} for item in weekly.weekly_insights[:8]],
            "category_load": [item.model_dump() for item in weekly.scheduled_blocks_summary[:10]],
            "finance_summary": weekly.finance_summary,
            "meals_summary": weekly.meals_summary,
            "housework_summary": weekly.housework_summary,
            "fitness_summary": weekly.fitness_summary,
            "calendar_sync_summary": weekly.calendar_sync_summary,
        },
        "queues": {
            "open_review_items": len(list(session.exec(select(ReviewItem).where(ReviewItem.status == "open")).all())),
            "overdue_action_items": len(today.overdue_action_items),
            "pending_schedule_requests": len(list(session.exec(select(ScheduleRequest).where(ScheduleRequest.status == "pending")).all())),
            "open_conflicts": len(list(session.exec(select(ScheduleConflict).where(ScheduleConflict.status == "open")).all())),
            "overdue_reminders": len(today.overdue_reminders),
            "active_insights": len(active_insights(session)),
        },
        "garmin": {
            "status": garmin.status if garmin else "disconnected",
            "last_successful_sync_at": garmin.last_successful_sync_at if garmin else None,
            "latest_steps": latest_steps.steps if latest_steps else None,
            "latest_steps_date": latest_steps.date if latest_steps else None,
            "latest_vo2_max": latest_vo2.vo2_max if latest_vo2 else None,
            "latest_vo2_max_date": latest_vo2.date if latest_vo2 else None,
        },
        "finance": {
            "failed_imports": [{"id": item.id, "filename": item.original_filename, "status": item.status, "error": item.error_message} for item in failed_imports],
        },
        "calendar": {
            "status": google.status if google else "disconnected",
            "last_sync_at": google.last_sync_at if google else None,
            "last_sync_status": google.last_sync_status if google else None,
        },
        "system": get_core_health(session).model_dump(),
    }
    if mode == "minimal":
        context.pop("weekly", None)
        context["today"].pop("time_blocks", None)
    return scrub_secrets(context)


def deterministic_summary(context: dict[str, Any]) -> str:
    today = context.get("today", {})
    queues = context.get("queues", {})
    garmin = context.get("garmin", {})
    parts = [
        f"Today has {len(today.get('time_blocks', []))} visible scheduled block(s), {queues.get('pending_schedule_requests', 0)} pending schedule request(s), and {queues.get('open_conflicts', 0)} open schedule conflict(s).",
        f"There are {queues.get('open_review_items', 0)} open review item(s), {queues.get('overdue_action_items', 0)} overdue action item(s), and {queues.get('active_insights', 0)} active insight(s).",
    ]
    if garmin.get("latest_steps") is not None or garmin.get("latest_vo2_max") is not None:
        parts.append(f"Latest Garmin snapshot: {garmin.get('latest_steps', 'no')} steps and VO2 max {garmin.get('latest_vo2_max', 'no data')}.")
    insights = today.get("insights") or []
    if insights:
        parts.append("Top insight: " + str(insights[0].get("title")) + ".")
    return " ".join(parts)


def context_preview(session: Session, *, target_date: date | None = None, mode: str = "standard") -> AssistantContextPreview:
    context = build_context(session, target_date=target_date, mode=mode)
    return AssistantContextPreview(summary=deterministic_summary(context), context_json=context)


def suggested_prompt_response(session: Session, text: str, *, target_date: date | None = None) -> tuple[str, dict[str, Any]]:
    context = build_context(session, target_date=target_date)
    lower = text.lower()
    if "review" in lower:
        review_count = context["queues"]["open_review_items"]
        summary = f"You have {review_count} open review item(s). The highest-signal place to start is the Review Queue and any critical scheduling conflicts."
    elif "garmin" in lower or "fitness" in lower or "vo2" in lower or "steps" in lower:
        garmin = context["garmin"]
        summary = f"Garmin status is {garmin['status']}. Latest steps: {garmin['latest_steps'] or 'no data'}. Latest VO2 max: {garmin['latest_vo2_max'] or 'no data'}."
    elif "schedule" in lower or "overload" in lower:
        summary = f"There are {context['queues']['open_conflicts']} open conflict(s) and {context['queues']['pending_schedule_requests']} pending schedule request(s). Processing requests and detecting conflicts are the safest next checks."
    elif "meal" in lower or "grocery" in lower:
        meals = context.get("weekly", {}).get("meals_summary") or {}
        summary = f"Meals summary: next week meal plan ready={meals.get('next_week_has_meal_plan')}, grocery list ready={meals.get('next_week_has_grocery_list')}, low-stock staples={meals.get('low_stock_pantry_staples')}."
    elif "finance" in lower:
        finance = context.get("weekly", {}).get("finance_summary") or {}
        summary = f"Finance summary: failed imports={finance.get('failed_imports')}, rows needing review={finance.get('transactions_needing_review')}, uncategorized transactions={finance.get('uncategorized_transactions')}."
    else:
        summary = deterministic_summary(context)
    return summary, context
