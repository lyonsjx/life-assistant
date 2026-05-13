from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import date, datetime, timezone
import re
from typing import Any

from sqlmodel import Session, select

from ..core.feature_flags import is_feature_enabled
from ..models import (
    ActionItem,
    AssistantConversation,
    AuditLog,
    BackupRun,
    Bill,
    CleaningJob,
    CleaningJobChunk,
    Debt,
    FinanceImportRun,
    FinancialAccount,
    FitnessPlan,
    GarminActivityImport,
    GarminDailyStepMetric,
    GarminVO2MaxMetric,
    HomeRoom,
    HomeZone,
    HouseworkSupply,
    Insight,
    LiftingWorkout,
    LiftingWorkoutTemplate,
    ModuleSetting,
    Reminder,
    ReviewItem,
    RunLog,
    RunningWorkout,
    SavingsGoal,
    ScheduleConflict,
    ScheduleRequest,
    SystemLog,
    TimeBlock,
    Transaction,
    TransactionCategory,
)
from .schemas import GlobalSearchResponse, GlobalSearchResult


MAX_ROWS_PER_MODEL = 500
OPEN_STATUSES = {"active", "approved", "needs_review", "open", "pending", "planned", "scheduled", "suggested", "triggered"}
SEVERITY_WEIGHT = {"critical": 40, "high": 30, "error": 25, "warning": 20, "medium": 15, "low": 5, "info": 0}

MODULE_FLAGS = {
    "assistant": "assistant_console_enabled",
    "finance": "finance_enabled",
    "fitness": "fitness_enabled",
    "garmin": "fitness_enabled",
    "housework": "housework_enabled",
    "insights": "insights_enabled",
    "meals": "meals_enabled",
    "reminders": "reminders_enabled",
}


@dataclass
class Candidate:
    result: GlobalSearchResult
    search_fields: dict[str, str | None]
    updated_at: datetime | None = None
    severity: str | None = None


def search_all(session: Session, query: str, *, limit: int = 60) -> GlobalSearchResponse:
    normalized_query = normalize(query)
    if not normalized_query:
        return GlobalSearchResponse(query=query, results=[], grouped_counts={})

    terms = normalized_query.split()
    candidates = collect_candidates(session)
    matched: list[tuple[int, Candidate]] = []
    for candidate in candidates:
        matched_fields = matched_fields_for(candidate.search_fields, terms)
        if not matched_fields:
            continue
        candidate.result.matched_fields = matched_fields
        matched.append((rank_candidate(candidate, normalized_query, terms), candidate))

    matched.sort(key=lambda item: item[0], reverse=True)
    results = [candidate.result for _, candidate in matched[:limit]]
    counts = Counter(result.source_module for result in results)
    return GlobalSearchResponse(query=query, results=results, grouped_counts=dict(counts))


def collect_candidates(session: Session) -> list[Candidate]:
    candidates: list[Candidate] = []

    candidates.extend(core_candidates(session))
    candidates.extend(planner_candidates(session))
    if module_enabled(session, "reminders"):
        candidates.extend(reminder_candidates(session))
    if module_enabled(session, "insights"):
        candidates.extend(insight_candidates(session))
    if module_enabled(session, "housework"):
        candidates.extend(housework_candidates(session))
    if module_enabled(session, "finance"):
        candidates.extend(finance_candidates(session))
    if module_enabled(session, "fitness"):
        candidates.extend(fitness_candidates(session))
    if module_enabled(session, "garmin"):
        candidates.extend(garmin_candidates(session))
    if module_enabled(session, "assistant"):
        candidates.extend(assistant_candidates(session))
    candidates.extend(system_candidates(session))
    candidates.extend(settings_shortcuts())

    return candidates


def core_candidates(session: Session) -> list[Candidate]:
    candidates: list[Candidate] = []
    for item in recent(session, ActionItem):
        candidates.append(
            candidate(
                "core",
                "ActionItem",
                item.id,
                item.title,
                subtitle=join_parts(item.priority, format_date(item.due_date), item.source_module),
                status=item.status,
                date_value=item.due_date,
                route="/review",
                fields={"title": item.title, "description": item.description, "status": item.status, "source_module": item.source_module},
                updated_at=item.updated_at or item.created_at,
            )
        )
    for item in recent(session, ReviewItem):
        candidates.append(
            candidate(
                "review",
                "ReviewItem",
                item.id,
                item.title,
                subtitle=join_parts(item.severity, item.source_module),
                status=item.status,
                date_value=item.created_at,
                route=item.action_url or f"/review/items/{item.id}",
                fields={"title": item.title, "description": item.description, "severity": item.severity, "status": item.status, "source_module": item.source_module},
                updated_at=item.resolved_at or item.created_at,
                severity=item.severity,
            )
        )
    return candidates


def planner_candidates(session: Session) -> list[Candidate]:
    candidates: list[Candidate] = []
    for item in recent(session, TimeBlock):
        candidates.append(
            candidate(
                "planner",
                "TimeBlock",
                item.id,
                item.title,
                subtitle=join_parts(format_date(item.date), format_time(item.start_time), item.category),
                status=item.status,
                date_value=item.date,
                route="/planner",
                fields={"title": item.title, "category": item.category, "status": item.status, "priority": item.priority},
                updated_at=item.updated_at or item.created_at,
            )
        )
    for item in recent(session, ScheduleRequest):
        candidates.append(
            candidate(
                "planner",
                "ScheduleRequest",
                item.id,
                item.title,
                subtitle=join_parts(item.requested_category, item.priority, format_date(item.latest_date)),
                status=item.status,
                date_value=item.latest_date or item.created_at,
                route="/planner",
                fields={"title": item.title, "description": item.description, "category": item.requested_category, "status": item.status, "source_module": item.source_module},
                updated_at=item.updated_at or item.created_at,
            )
        )
    for item in recent(session, ScheduleConflict):
        candidates.append(
            candidate(
                "planner",
                "ScheduleConflict",
                item.id,
                item.title,
                subtitle=join_parts(item.severity, item.source_module, format_date(item.date)),
                status=item.status,
                date_value=item.date or item.created_at,
                route="/planner",
                fields={"title": item.title, "description": item.description, "severity": item.severity, "status": item.status, "source_module": item.source_module},
                updated_at=item.resolved_at or item.created_at,
                severity=item.severity,
            )
        )
    return candidates


def reminder_candidates(session: Session) -> list[Candidate]:
    candidates: list[Candidate] = []
    for item in recent(session, Reminder):
        candidates.append(
            candidate(
                "reminders",
                "Reminder",
                item.id,
                item.title,
                subtitle=join_parts(item.priority, format_datetime(item.trigger_at), item.source_module),
                status=item.status,
                date_value=item.due_at or item.trigger_at or item.created_at,
                route=item.action_url or "/reminders",
                fields={"title": item.title, "description": item.description, "status": item.status, "category": item.category, "source_module": item.source_module},
                updated_at=item.updated_at or item.completed_at or item.created_at,
            )
        )
    return candidates


def insight_candidates(session: Session) -> list[Candidate]:
    candidates: list[Candidate] = []
    for item in recent(session, Insight):
        candidates.append(
            candidate(
                "insights",
                "Insight",
                item.id,
                item.title,
                subtitle=join_parts(item.severity, item.source_module, item.insight_type),
                status=item.status,
                date_value=item.data_end_date or item.data_start_date or item.created_at,
                route=item.action_url or "/insights",
                fields={"title": item.title, "description": item.description, "source_module": item.source_module, "status": item.status, "severity": item.severity},
                updated_at=item.updated_at or item.resolved_at or item.dismissed_at or item.created_at,
                severity=item.severity,
            )
        )
    return candidates


def housework_candidates(session: Session) -> list[Candidate]:
    candidates: list[Candidate] = []
    for item in recent(session, HomeRoom):
        candidates.append(
            candidate("housework", "HomeRoom", item.id, item.name, subtitle=join_parts(item.room_type, item.priority), status="active" if item.active else "inactive", date_value=item.created_at, route="/housework", fields={"name": item.name, "description": item.description, "room_type": item.room_type}, updated_at=item.updated_at or item.created_at)
        )
    for item in recent(session, HomeZone):
        candidates.append(
            candidate("housework", "HomeZone", item.id, item.name, subtitle=join_parts("Zone", item.priority), status="active" if item.active else "inactive", date_value=item.created_at, route="/housework", fields={"name": item.name, "description": item.description, "priority": item.priority}, updated_at=item.updated_at or item.created_at)
        )
    for item in recent(session, CleaningJob):
        candidates.append(
            candidate("housework", "CleaningJob", item.id, item.title, subtitle=join_parts(item.priority, format_date(item.due_date), f"{item.estimated_minutes} min"), status=item.status, date_value=item.due_date or item.created_at, route="/housework", fields={"title": item.title, "description": item.description, "status": item.status, "job_type": item.job_type, "notes": item.notes}, updated_at=item.updated_at or item.created_at, severity=item.priority)
        )
    for item in recent(session, CleaningJobChunk):
        candidates.append(
            candidate("housework", "CleaningJobChunk", item.id, item.title, subtitle=join_parts(format_date(item.scheduled_date), f"{item.estimated_minutes} min"), status=item.status, date_value=item.scheduled_date or item.created_at, route="/housework", fields={"title": item.title, "description": item.description, "status": item.status}, updated_at=item.updated_at or item.created_at)
        )
    for item in recent(session, HouseworkSupply):
        candidates.append(
            candidate("housework", "HouseworkSupply", item.id, item.name, subtitle=join_parts(item.category, quantity_label(item.quantity, item.unit)), status="active" if item.active else "inactive", date_value=item.created_at, route="/housework", fields={"name": item.name, "category": item.category, "unit": item.unit}, updated_at=item.updated_at or item.created_at)
        )
    return candidates


def finance_candidates(session: Session) -> list[Candidate]:
    candidates: list[Candidate] = []
    categories = {category.id: category.name for category in session.exec(select(TransactionCategory)).all() if category.id is not None}
    accounts = {account.id: account.name for account in session.exec(select(FinancialAccount)).all() if account.id is not None}

    for item in recent(session, FinancialAccount):
        candidates.append(
            candidate("finance", "FinancialAccount", item.id, item.name, subtitle=join_parts(item.institution, item.account_type, item.currency), status="active" if item.active else "inactive", date_value=item.created_at, route=f"/finance/accounts/{item.id}", fields={"name": item.name, "institution": item.institution, "account_type": item.account_type, "currency": item.currency}, updated_at=item.updated_at or item.created_at)
        )
    for item in recent(session, Transaction, order_field="date"):
        category_name = categories.get(item.category_id)
        status = "needs_review" if not item.reviewed else "pending" if item.pending else "reviewed"
        title = item.merchant or item.description
        candidates.append(
            candidate("finance", "Transaction", item.id, title, subtitle=join_parts(money_label(item.amount, item.currency), format_date(item.date), category_name or "Uncategorized"), status=status, date_value=item.date, route=f"/finance/transactions/{item.id}", fields={"description": item.description, "merchant": item.merchant, "category": category_name, "status": status, "account": accounts.get(item.account_id), "transaction_type": item.transaction_type}, updated_at=item.updated_at or item.created_at)
        )
    for item in recent(session, FinanceImportRun, order_field="started_at"):
        account = (
            accounts.get(item.final_account_id)
            or item.selected_account_name
            or item.detected_account_name
            or accounts.get(item.selected_account_id)
            or accounts.get(item.detected_account_id)
        )
        candidates.append(
            candidate("finance", "FinanceImportRun", item.id, item.original_filename, subtitle=join_parts(account, item.detected_format, format_datetime(item.started_at)), status=item.status, date_value=item.started_at, route=f"/finance/imports/{item.id}", fields={"filename": item.original_filename, "status": item.status, "detected_account": account, "institution": item.detected_institution}, updated_at=item.finished_at or item.started_at)
        )
    for item in recent(session, Bill, order_field="due_date"):
        candidates.append(
            candidate("finance", "Bill", item.id, item.name, subtitle=join_parts(money_label(item.amount), format_date(item.due_date), item.frequency), status="active" if item.active else "inactive", date_value=item.due_date, route=f"/finance/bills/{item.id}", fields={"name": item.name, "status": "active" if item.active else "inactive", "frequency": item.frequency}, updated_at=None)
        )
    for item in recent(session, SavingsGoal, order_field="target_date"):
        candidates.append(
            candidate("finance", "SavingsGoal", item.id, item.name, subtitle=join_parts(money_label(item.current_amount), "of", money_label(item.target_amount), format_date(item.target_date)), status="active" if item.active else "inactive", date_value=item.target_date, route=f"/finance/goals/{item.id}", fields={"name": item.name, "priority": item.priority, "status": "active" if item.active else "inactive"}, updated_at=None)
        )
    for item in recent(session, Debt):
        candidates.append(
            candidate("finance", "Debt", item.id, item.name, subtitle=join_parts(item.debt_type, money_label(item.current_balance), item.priority), status="active" if item.active else "inactive", date_value=None, route=f"/finance/debts/{item.id}", fields={"name": item.name, "debt_type": item.debt_type, "priority": item.priority, "status": "active" if item.active else "inactive"}, updated_at=None)
        )
    return candidates


def fitness_candidates(session: Session) -> list[Candidate]:
    candidates: list[Candidate] = []
    for item in recent(session, FitnessPlan):
        candidates.append(
            candidate("fitness", "FitnessPlan", item.id, item.name, subtitle=join_parts(item.plan_type, format_date(item.start_date)), status=item.status, date_value=item.start_date, route=f"/fitness/plans/{item.id}", fields={"name": item.name, "plan_type": item.plan_type, "status": item.status, "notes": item.notes}, updated_at=item.updated_at or item.created_at)
        )
    for item in recent(session, RunningWorkout, order_field="planned_date"):
        candidates.append(
            candidate("fitness", "RunningWorkout", item.id, item.title, subtitle=join_parts(item.workout_type, format_date(item.planned_date), distance_label(item.planned_distance, item.planned_distance_unit)), status=item.status, date_value=item.planned_date, route=f"/fitness/running/workouts/{item.id}", fields={"title": item.title, "type": item.workout_type, "status": item.status, "intensity": item.planned_intensity, "notes": item.notes}, updated_at=item.updated_at or item.created_at)
        )
    for item in recent(session, RunLog, order_field="date"):
        title = item.route_name or f"Run on {format_date(item.date)}"
        candidates.append(
            candidate("fitness", "RunLog", item.id, title, subtitle=join_parts(distance_label(item.distance, item.distance_unit), format_date(item.date), item.source), status=item.source, date_value=item.date, route=f"/fitness/running/logs/{item.id}", fields={"route": item.route_name, "notes": item.notes, "weather": item.weather, "source": item.source, "garmin_activity_id": item.garmin_activity_id}, updated_at=item.updated_at or item.created_at)
        )
    for item in recent(session, LiftingWorkout, order_field="planned_date"):
        candidates.append(
            candidate("fitness", "LiftingWorkout", item.id, item.title, subtitle=join_parts(item.focus, format_date(item.planned_date), f"{item.planned_duration_minutes} min"), status=item.status, date_value=item.planned_date, route=f"/fitness/lifting/workouts/{item.id}", fields={"title": item.title, "focus": item.focus, "status": item.status, "notes": item.notes}, updated_at=item.updated_at or item.created_at)
        )
    for item in recent(session, LiftingWorkoutTemplate):
        candidates.append(
            candidate("fitness", "LiftingWorkoutTemplate", item.id, item.name, subtitle=join_parts(item.focus, "Template"), status="active" if item.active else "inactive", date_value=item.created_at, route=f"/fitness/lifting/templates/{item.id}", fields={"name": item.name, "focus": item.focus, "description": item.description}, updated_at=item.updated_at or item.created_at)
        )
    return candidates


def garmin_candidates(session: Session) -> list[Candidate]:
    candidates: list[Candidate] = []
    for item in recent(session, GarminActivityImport, order_field="start_time"):
        title = item.activity_name or item.activity_type or f"Garmin activity {item.garmin_activity_id}"
        candidates.append(
            candidate("garmin", "GarminActivityImport", item.id, title, subtitle=join_parts(item.activity_type, format_datetime(item.start_time), distance_label(item.distance, item.distance_unit)), status="imported", date_value=item.start_time, route=f"/fitness/garmin/activities/{item.id}", fields={"activity_name": item.activity_name, "activity_type": item.activity_type, "garmin_activity_id": item.garmin_activity_id}, updated_at=item.updated_at or item.created_at)
        )
    for item in recent(session, GarminVO2MaxMetric, order_field="date"):
        title = f"VO2 max {item.vo2_max:g}"
        candidates.append(
            candidate("garmin", "GarminVO2MaxMetric", item.id, title, subtitle=join_parts(item.sport, item.source, format_date(item.date)), status="tracked", date_value=item.date, route="/fitness/garmin/vo2max", fields={"title": title, "sport": item.sport, "source": item.source}, updated_at=item.updated_at or item.created_at)
        )
    for item in recent(session, GarminDailyStepMetric, order_field="date"):
        title = f"{item.steps} steps"
        candidates.append(
            candidate("garmin", "GarminDailyStepMetric", item.id, title, subtitle=join_parts(format_date(item.date), step_goal_label(item.step_goal_percent)), status="tracked", date_value=item.date, route="/fitness/garmin/daily-steps", fields={"title": title, "date": format_date(item.date), "steps": str(item.steps)}, updated_at=item.updated_at or item.created_at)
        )
    return candidates


def assistant_candidates(session: Session) -> list[Candidate]:
    candidates: list[Candidate] = []
    for item in recent(session, AssistantConversation):
        candidates.append(
            candidate("assistant", "AssistantConversation", item.id, item.title, subtitle="Assistant conversation", status=item.status, date_value=item.created_at, route=f"/assistant/conversations/{item.id}", fields={"title": item.title, "status": item.status}, updated_at=item.updated_at or item.created_at)
        )
    return candidates


def system_candidates(session: Session) -> list[Candidate]:
    candidates: list[Candidate] = []
    for item in recent(session, BackupRun):
        title = item.file_path.rsplit("/", 1)[-1] if item.file_path else f"{item.backup_type} backup"
        candidates.append(
            candidate("system", "BackupRun", item.id, title, subtitle=join_parts(item.backup_type, format_datetime(item.started_at)), status=item.status, date_value=item.started_at, route="/system", fields={"title": title, "backup_type": item.backup_type, "status": item.status}, updated_at=item.updated_at or item.finished_at or item.created_at)
        )
    for item in recent(session, SystemLog):
        candidates.append(
            candidate("system", "SystemLog", item.id, item.message, subtitle=join_parts(item.module, item.level), status=item.level, date_value=item.created_at, route="/system", fields={"message": item.message, "module": item.module, "level": item.level}, updated_at=item.created_at, severity=item.level)
        )
    for item in recent(session, AuditLog):
        title = f"{item.action} {item.object_type}"
        candidates.append(
            candidate("system", "AuditLog", item.id, title, subtitle=join_parts(item.module, format_datetime(item.created_at)), status="recorded", date_value=item.created_at, route="/system", fields={"action": item.action, "module": item.module, "object_type": item.object_type, "actor": item.actor}, updated_at=item.created_at)
        )
    return candidates


def settings_shortcuts() -> list[Candidate]:
    shortcuts = [
        ("Calendar Settings", "Connect, sync, and Google Calendar settings", "/settings/calendar", "calendar"),
        ("Garmin Settings", "Garmin sync, VO2 max, daily steps, and recovery settings", "/fitness", "garmin"),
        ("Finance Settings", "Finance import folders, accounts, and rules", "/settings", "finance"),
        ("Security Settings", "Authentication, sessions, allowed origins, and local network access", "/settings", "security"),
        ("Backups", "Backup, restore, export, and backup folder settings", "/system", "system"),
        ("Feature Flags", "Enable or disable app modules and experimental features", "/settings", "settings"),
        ("Onboarding", "First-run setup and setup completion status", "/settings", "settings"),
    ]
    return [
        candidate(
            "settings",
            "SettingsShortcut",
            None,
            title,
            subtitle=subtitle,
            status="shortcut",
            date_value=None,
            route=route,
            fields={"title": title, "description": subtitle, "module": module},
            updated_at=None,
        )
        for title, subtitle, route, module in shortcuts
    ]


def recent(session: Session, model: type[Any], *, order_field: str = "created_at", limit: int = MAX_ROWS_PER_MODEL) -> list[Any]:
    field = getattr(model, order_field, None) or getattr(model, "created_at", None)
    statement = select(model)
    if field is not None:
        statement = statement.order_by(field.desc())
    return list(session.exec(statement.limit(limit)).all())


def candidate(
    source_module: str,
    source_object_type: str,
    source_object_id: int | None,
    title: str,
    *,
    subtitle: str | None,
    status: str | None,
    date_value: date | datetime | str | None,
    route: str,
    fields: dict[str, str | None],
    updated_at: datetime | None,
    severity: str | None = None,
) -> Candidate:
    return Candidate(
        result=GlobalSearchResult(
            source_module=source_module,
            source_object_type=source_object_type,
            source_object_id=source_object_id,
            title=title,
            subtitle=subtitle,
            status=status,
            date_value=format_date_value(date_value),
            route=route,
            matched_fields=[],
        ),
        search_fields=fields,
        updated_at=updated_at,
        severity=severity,
    )


def module_enabled(session: Session, module: str) -> bool:
    module_key = "fitness" if module == "garmin" else module
    module_setting = session.exec(select(ModuleSetting).where(ModuleSetting.module_key == module_key)).first()
    if module_setting is not None and not module_setting.enabled:
        return False
    flag = MODULE_FLAGS.get(module)
    if flag is None:
        return True
    return is_feature_enabled(session, flag, default=True)


def matched_fields_for(fields: dict[str, str | None], terms: list[str]) -> list[str]:
    combined = normalize(" ".join(value for value in fields.values() if value))
    if not combined or not all(term in combined for term in terms):
        return []
    matches: list[str] = []
    for name, value in fields.items():
        haystack = normalize(value)
        if haystack and any(term in haystack for term in terms):
            matches.append(name)
    return matches


def rank_candidate(candidate: Candidate, query: str, terms: list[str]) -> int:
    title = normalize(candidate.result.title)
    status = normalize(candidate.result.status)
    score = 0
    if title == query:
        score += 120
    if title.startswith(query):
        score += 90
    if all(term in title for term in terms):
        score += 55
    if status in OPEN_STATUSES:
        score += 20
    score += SEVERITY_WEIGHT.get(normalize(candidate.severity), 0)
    if candidate.updated_at:
        now = datetime.now(timezone.utc).replace(tzinfo=None)
        days_old = max((now - candidate.updated_at.replace(tzinfo=None)).days, 0)
        score += max(0, 20 - min(days_old, 20))
    return score


def normalize(value: Any) -> str:
    if value is None:
        return ""
    return re.sub(r"\s+", " ", str(value).strip().lower())


def join_parts(*parts: str | None) -> str | None:
    filtered = [str(part) for part in parts if part not in (None, "")]
    return " • ".join(filtered) if filtered else None


def format_date_value(value: date | datetime | str | None) -> str | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, date):
        return value.isoformat()
    return value


def format_date(value: date | datetime | None) -> str | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.date().isoformat()
    return value.isoformat()


def format_datetime(value: datetime | None) -> str | None:
    return value.isoformat(timespec="minutes") if value else None


def format_time(value: Any) -> str | None:
    return value.isoformat(timespec="minutes") if value else None


def money_label(amount: float | None, currency: str | None = None) -> str | None:
    if amount is None:
        return None
    prefix = f"{currency} " if currency else ""
    return f"{prefix}{amount:,.2f}"


def distance_label(distance: float | None, unit: str | None) -> str | None:
    if distance is None:
        return None
    return f"{distance:g} {unit or ''}".strip()


def quantity_label(quantity: float | None, unit: str | None) -> str | None:
    if quantity is None:
        return None
    return f"{quantity:g} {unit or ''}".strip()


def step_goal_label(percent: float | None) -> str | None:
    if percent is None:
        return None
    return f"{percent:.0f}% of goal"
