from __future__ import annotations

import json
from collections.abc import Callable
from datetime import date, datetime, time, timedelta
from pathlib import Path
from typing import Any

from sqlalchemy import inspect, text
from sqlmodel import Field, SQLModel, Session, select

from ..config import (
    app_env,
    auth_required,
    backup_dir,
    data_dir,
    finance_import_dir,
    garmin_configured,
    google_calendar_configured,
    housework_photo_dir,
    housework_thumbnail_dir,
    is_production,
    recipe_import_dir,
    scheduler_enabled,
)
from ..dashboard.today_service import get_today_dashboard
from ..fitness.smoke import run_fitness_placement_smoke
from ..models import (
    ActionItem,
    BackupRun,
    BackupRunRequest,
    CleaningJob,
    FeatureFlag,
    FinancialAccount,
    FitnessPlan,
    GarminDailyStepMetric,
    GarminIntegration,
    GarminVO2MaxMetric,
    Insight,
    Recipe,
    RecipeIngredient,
    RecipeInstruction,
    Reminder,
    ReminderSettings,
    ReviewItem,
    ScheduleConflict,
    ScheduleRequest,
    TimeBlock,
    Transaction,
    UserAuth,
    utc_now,
)
from ..scheduling.time_utils import week_start_for
from .audit_log import record_audit_log
from .backups import create_database_backup
from .review_queue import get_review_summary
from .system_log import record_system_log


SmokeStatus = str
DEMO_PREFIX = "[Demo]"
DEMO_SOURCE = "demo"


class SmokeCheck(SQLModel):
    key: str
    label: str
    status: SmokeStatus
    details: str | None = None
    action_url: str | None = None


class SmokeCheckResult(SQLModel):
    status: SmokeStatus
    checks: list[SmokeCheck] = Field(default_factory=list)
    created_at: datetime = Field(default_factory=utc_now)


class DemoSeedRequest(SQLModel):
    confirm: bool = False
    include_meals: bool = True


class DemoDataResult(SQLModel):
    status: str
    created: dict[str, int] = Field(default_factory=dict)
    deleted: dict[str, int] = Field(default_factory=dict)
    backup_path: str | None = None
    message: str


def _check(key: str, label: str, status: SmokeStatus, details: str | None = None, action_url: str | None = None) -> SmokeCheck:
    return SmokeCheck(key=key, label=label, status=status, details=details, action_url=action_url)


def _safe_call(key: str, label: str, callback: Callable[[], SmokeCheck]) -> SmokeCheck:
    try:
        return callback()
    except Exception as exc:  # pragma: no cover - defensive smoke checks should keep going.
        return _check(key, label, "error", f"{type(exc).__name__}: {exc}")


def _overall_status(checks: list[SmokeCheck]) -> SmokeStatus:
    if any(check.status == "error" for check in checks):
        return "error"
    if any(check.status == "warning" for check in checks):
        return "warning"
    return "ok"


def _path_writable(path: Path, *, create: bool = True) -> tuple[bool, str]:
    resolved = path.expanduser()
    if create:
        resolved.mkdir(parents=True, exist_ok=True)
    if not resolved.exists():
        return False, "path does not exist"
    if not resolved.is_dir():
        return False, "path is not a directory"
    probe = resolved / ".life-assistant-smoke-test"
    probe.write_text("ok", encoding="utf-8")
    probe.unlink(missing_ok=True)
    return True, str(resolved)


def _count_for_week(session: Session) -> tuple[int, int, int]:
    start = week_start_for(date.today())
    end = start + timedelta(days=6)
    blocks = len(list(session.exec(select(TimeBlock).where(TimeBlock.date >= start, TimeBlock.date <= end)).all()))
    requests = len(list(session.exec(select(ScheduleRequest).where(ScheduleRequest.status == "pending")).all()))
    conflicts = len(list(session.exec(select(ScheduleConflict).where(ScheduleConflict.status == "open")).all()))
    return blocks, requests, conflicts


def run_smoke_checks(session: Session) -> SmokeCheckResult:
    checks: list[SmokeCheck] = []

    checks.append(
        _safe_call(
            "database",
            "Database reachable",
            lambda: (
                session.exec(text("SELECT 1")).first()
                and _check("database", "Database reachable", "ok", "database responded to SELECT 1")
            )
            or _check("database", "Database reachable", "error", "database did not return a result"),
        )
    )

    def auth_check() -> SmokeCheck:
        user = session.exec(select(UserAuth).where(UserAuth.auth_enabled == True)).first()  # noqa: E712
        if is_production() and not user:
            return _check("auth", "Auth enabled in production", "error", "production requires a configured login", "/settings/security")
        if auth_required() and not user:
            return _check("auth", "Auth setup", "warning", "auth is required but no password is configured", "/settings/security")
        return _check("auth", "Auth enabled in production", "ok" if user else "warning", "single-user auth configured" if user else "auth is optional in local mode")

    checks.append(_safe_call("auth", "Auth enabled in production", auth_check))

    storage_paths = [
        ("storage", "Storage base writable", data_dir()),
        ("finance_storage", "Finance storage writable", finance_import_dir()),
        ("housework_photo_storage", "Housework photo storage writable", housework_photo_dir()),
        ("housework_thumbnail_storage", "Housework thumbnail storage writable", housework_thumbnail_dir()),
        ("backup_storage", "Backup folder writable", backup_dir()),
        ("recipe_storage", "Recipe import storage writable", recipe_import_dir()),
    ]
    for key, label, path in storage_paths:
        checks.append(
            _safe_call(
                key,
                label,
                lambda key=key, label=label, path=path: (
                    lambda ok, details: _check(key, label, "ok" if ok else "error", details)
                )(*_path_writable(path)),
            )
        )

    def table_check() -> SmokeCheck:
        required = {
            ActionItem.__tablename__,
            ReviewItem.__tablename__,
            FeatureFlag.__tablename__,
            ScheduleRequest.__tablename__,
            TimeBlock.__tablename__,
            Reminder.__tablename__,
            BackupRun.__tablename__,
        }
        table_names = set(inspect(session.get_bind()).get_table_names())
        missing = sorted(required - table_names)
        if missing:
            return _check("core_tables", "Core tables exist", "error", f"missing tables: {', '.join(missing)}")
        return _check("core_tables", "Core tables exist", "ok", f"{len(required)} required tables present")

    checks.append(_safe_call("core_tables", "Core tables exist", table_check))

    checks.append(
        _safe_call(
            "feature_flags",
            "Feature flags readable",
            lambda: _check("feature_flags", "Feature flags readable", "ok", f"{len(list(session.exec(select(FeatureFlag).limit(25)).all()))} flags readable"),
        )
    )

    checks.append(
        _safe_call(
            "today_dashboard",
            "Today dashboard service works",
            lambda: (
                get_today_dashboard(session, date.today())
                and _check("today_dashboard", "Today dashboard service works", "ok", "today summary built without external API calls", "/today")
            ),
        )
    )

    checks.append(
        _safe_call(
            "planner_week",
            "Planner week query works",
            lambda: (
                lambda blocks, requests, conflicts: _check(
                    "planner_week",
                    "Planner week query works",
                    "ok",
                    f"{blocks} blocks this week, {requests} pending requests, {conflicts} open conflicts",
                    "/planner",
                )
            )(*_count_for_week(session)),
        )
    )

    checks.append(
        _safe_call(
            "review_queue",
            "Review Queue summary works",
            lambda: (
                lambda summary: _check(
                    "review_queue",
                    "Review Queue summary works",
                    "ok",
                    f"{summary.total_open} open, {summary.critical_open} critical",
                    "/review",
                )
            )(get_review_summary(session)),
        )
    )

    def reminders_check() -> SmokeCheck:
        settings = session.exec(select(ReminderSettings)).first()
        active = len(list(session.exec(select(Reminder).where(Reminder.status.in_(["pending", "triggered", "snoozed"])).limit(50)).all()))
        detail = f"{active} active reminders; scheduler {'enabled' if scheduler_enabled() else 'disabled'}"
        if settings is None:
            return _check("reminders", "Reminder service status", "warning", f"{detail}; reminder settings not seeded", "/reminders")
        return _check("reminders", "Reminder service status", "ok", detail, "/reminders")

    checks.append(_safe_call("reminders", "Reminder service status", reminders_check))

    checks.append(
        _safe_call(
            "google_calendar",
            "Google Calendar config status",
            lambda: _check(
                "google_calendar",
                "Google Calendar config status",
                "ok" if google_calendar_configured() else "warning",
                "configured" if google_calendar_configured() else "client ID/secret not configured",
                "/calendar",
            ),
        )
    )

    def garmin_check() -> SmokeCheck:
        integration = session.exec(select(GarminIntegration).order_by(GarminIntegration.id.desc())).first()
        status = integration.status if integration else "not connected"
        configured = garmin_configured() or bool(integration and integration.auth_storage_mode == "encrypted_session")
        return _check("garmin", "Garmin config status", "ok" if configured or integration else "warning", f"status: {status}", "/fitness/garmin")

    checks.append(_safe_call("garmin", "Garmin config status", garmin_check))

    def fitness_placement_check() -> SmokeCheck:
        result = run_fitness_placement_smoke(session, create_reviews=False)
        details = (
            f"{result.planned_workouts_count} planned workouts, "
            f"{result.schedule_requests_count} schedule requests, "
            f"{result.time_blocks_count} Planner blocks"
        )
        return _check("fitness_placement", "Fitness placement chain", result.status, details, "/fitness")

    checks.append(_safe_call("fitness_placement", "Fitness placement chain", fitness_placement_check))

    record_system_log(
        session,
        level="info",
        module="core",
        message="Smoke checks completed",
        details={"status": _overall_status(checks), "checks": len(checks), "app_env": app_env()},
    )
    return SmokeCheckResult(status=_overall_status(checks), checks=checks)


def _demo_exists(session: Session, model: type[Any], where_clause: Any) -> bool:
    return session.exec(select(model).where(where_clause).limit(1)).first() is not None


def _add_once(session: Session, model_name: str, created: dict[str, int], instance: Any, exists_clause: Any) -> None:
    if _demo_exists(session, type(instance), exists_clause):
        created.setdefault(model_name, 0)
        return
    session.add(instance)
    created[model_name] = created.get(model_name, 0) + 1


def _demo_title(value: str) -> str:
    return f"{DEMO_PREFIX} {value}"


def seed_demo_data(session: Session, request: DemoSeedRequest | None = None) -> DemoDataResult:
    request = request or DemoSeedRequest()
    if is_production() and not request.confirm:
        raise ValueError("Demo data seeding in production requires explicit confirmation.")

    now = utc_now()
    today = now.date()
    created: dict[str, int] = {}

    account = session.exec(select(FinancialAccount).where(FinancialAccount.name == _demo_title("Checking Account"))).first()
    if account is None:
        account = FinancialAccount(
            name=_demo_title("Checking Account"),
            account_type="checking",
            institution="Demo Bank",
            currency="USD",
            source=DEMO_SOURCE,
        )
        session.add(account)
        created["financial_accounts"] = created.get("financial_accounts", 0) + 1
        session.flush()

    _add_once(
        session,
        "action_items",
        created,
        ActionItem(
            title=_demo_title("Review tomorrow's plan"),
            description="Fake task for smoke testing the action list.",
            source_module=DEMO_SOURCE,
            priority="medium",
            due_date=today + timedelta(days=1),
        ),
        ActionItem.source_module == DEMO_SOURCE,
    )
    _add_once(
        session,
        "review_items",
        created,
        ReviewItem(
            source_module=DEMO_SOURCE,
            title=_demo_title("Sample review item"),
            description="Fake review item used to verify triage UI.",
            severity="info",
            action_url="/review",
        ),
        ReviewItem.source_module == DEMO_SOURCE,
    )
    _add_once(
        session,
        "schedule_requests",
        created,
        ScheduleRequest(
            title=_demo_title("Schedule a fake admin block"),
            description="Fake request for planner smoke testing.",
            source_module=DEMO_SOURCE,
            requested_category="admin",
            estimated_minutes=30,
            earliest_date=today,
            latest_date=today + timedelta(days=3),
        ),
        ScheduleRequest.source_module == DEMO_SOURCE,
    )
    _add_once(
        session,
        "time_blocks",
        created,
        TimeBlock(
            title=_demo_title("Planning block"),
            category="admin",
            date=today,
            start_time=time(10, 0),
            end_time=time(10, 30),
            estimated_minutes=30,
            source_type=DEMO_SOURCE,
            status="scheduled",
        ),
        TimeBlock.source_type == DEMO_SOURCE,
    )
    _add_once(
        session,
        "insights",
        created,
        Insight(
            title=_demo_title("Balanced week looks possible"),
            description="Fake insight used to verify dashboard rendering.",
            insight_type="suggestion",
            source_module=DEMO_SOURCE,
            severity="info",
            raw_context_json=json.dumps({"demo": True}),
        ),
        Insight.source_module == DEMO_SOURCE,
    )
    _add_once(
        session,
        "reminders",
        created,
        Reminder(
            title=_demo_title("Check the fake reminder"),
            description="Fake reminder for reminder card smoke testing.",
            source_module=DEMO_SOURCE,
            reminder_type="time_based",
            trigger_at=now + timedelta(hours=2),
            priority="low",
            category="demo",
        ),
        Reminder.source_module == DEMO_SOURCE,
    )
    _add_once(
        session,
        "housework_jobs",
        created,
        CleaningJob(
            title=_demo_title("Kitchen reset"),
            description="Fake housework job.",
            source=DEMO_SOURCE,
            estimated_minutes=15,
            due_date=today + timedelta(days=2),
        ),
        CleaningJob.source == DEMO_SOURCE,
    )
    _add_once(
        session,
        "transactions",
        created,
        Transaction(
            account_id=account.id,
            date=today,
            description=_demo_title("Grocery sample"),
            merchant="Demo Grocery Co",
            amount=-42.15,
            transaction_type="expense",
            currency=account.currency,
            source=DEMO_SOURCE,
            reviewed=False,
            notes="demo=true",
        ),
        Transaction.source == DEMO_SOURCE,
    )
    _add_once(
        session,
        "fitness_plans",
        created,
        FitnessPlan(
            name=_demo_title("Hybrid Week"),
            plan_type="hybrid",
            start_date=week_start_for(today),
            end_date=week_start_for(today) + timedelta(days=27),
            status="draft",
            weekly_mileage_target=20,
            lifting_days_per_week=4,
            running_days_per_week=4,
            notes="demo=true",
        ),
        FitnessPlan.name.like(f"{DEMO_PREFIX}%"),
    )
    _add_once(
        session,
        "garmin_steps",
        created,
        GarminDailyStepMetric(
            date=today,
            steps=8432,
            step_goal=10000,
            step_goal_percent=84.32,
            distance_unit="mi",
            raw_json=json.dumps({"demo": True}),
        ),
        GarminDailyStepMetric.raw_json.like('%"demo": true%'),
    )
    _add_once(
        session,
        "garmin_vo2max",
        created,
        GarminVO2MaxMetric(
            date=today,
            vo2_max=47.2,
            sport="running",
            source=DEMO_SOURCE,
            confidence_score=0.8,
            raw_json=json.dumps({"demo": True}),
        ),
        GarminVO2MaxMetric.source == DEMO_SOURCE,
    )

    if request.include_meals:
        recipe = session.exec(select(Recipe).where(Recipe.title == _demo_title("Lemon Chicken Rice Bowl"))).first()
        if recipe is None:
            recipe = Recipe(
                title=_demo_title("Lemon Chicken Rice Bowl"),
                description="Fake recipe for meal planning and grocery list smoke tests.",
                source_type=DEMO_SOURCE,
                source_url="https://example.invalid/demo/lemon-chicken-rice-bowl",
                source_domain="example.invalid",
                source_site_name="Demo Recipes",
                servings=2,
                total_minutes=30,
                meal_type="dinner",
                notes="demo=true",
                user_status="candidate",
            )
            session.add(recipe)
            created["recipes"] = created.get("recipes", 0) + 1
            session.flush()
            session.add(RecipeIngredient(recipe_id=recipe.id, ingredient_name="chicken breast", normalized_ingredient_name="chicken breast", quantity=1, unit="lb", grocery_category="Meat"))
            session.add(RecipeIngredient(recipe_id=recipe.id, ingredient_name="brown rice", normalized_ingredient_name="brown rice", quantity=1, unit="cup", grocery_category="Pantry"))
            session.add(RecipeInstruction(recipe_id=recipe.id, step_number=1, instruction_text="Cook rice, warm chicken, and assemble with lemon dressing."))
            created["recipe_details"] = created.get("recipe_details", 0) + 3

    session.commit()
    record_audit_log(session, actor="user", module="core", action="seed_demo_data", object_type="demo_data", after={"created": created})
    record_system_log(session, level="info", module="core", message="Demo data seeded", details={"created": created, "app_env": app_env()})
    return DemoDataResult(status="ok", created=created, message="Demo data is available. Existing demo rows were left untouched.")


def _delete_matching(session: Session, model: type[Any], where_clause: Any) -> int:
    rows = list(session.exec(select(model).where(where_clause)).all())
    for row in rows:
        session.delete(row)
    return len(rows)


def clear_demo_data(session: Session, request: DemoSeedRequest | None = None) -> DemoDataResult:
    request = request or DemoSeedRequest()
    if is_production() and not request.confirm:
        raise ValueError("Clearing demo data in production requires explicit confirmation.")

    backup = create_database_backup(session, BackupRunRequest(backup_type="database"))
    deleted: dict[str, int] = {}

    demo_recipes = list(session.exec(select(Recipe).where((Recipe.source_type == DEMO_SOURCE) | (Recipe.title.like(f"{DEMO_PREFIX}%")))).all())
    demo_recipe_ids = [recipe.id for recipe in demo_recipes if recipe.id is not None]
    if demo_recipe_ids:
        deleted["recipe_instructions"] = _delete_matching(session, RecipeInstruction, RecipeInstruction.recipe_id.in_(demo_recipe_ids))
        deleted["recipe_ingredients"] = _delete_matching(session, RecipeIngredient, RecipeIngredient.recipe_id.in_(demo_recipe_ids))
    deleted["recipes"] = len(demo_recipes)
    for recipe in demo_recipes:
        session.delete(recipe)

    deleted["garmin_vo2max"] = _delete_matching(session, GarminVO2MaxMetric, (GarminVO2MaxMetric.source == DEMO_SOURCE) | (GarminVO2MaxMetric.raw_json.like('%"demo": true%')))
    deleted["garmin_steps"] = _delete_matching(session, GarminDailyStepMetric, GarminDailyStepMetric.raw_json.like('%"demo": true%'))
    deleted["transactions"] = _delete_matching(session, Transaction, (Transaction.source == DEMO_SOURCE) | (Transaction.description.like(f"{DEMO_PREFIX}%")))
    deleted["fitness_plans"] = _delete_matching(session, FitnessPlan, FitnessPlan.name.like(f"{DEMO_PREFIX}%"))
    deleted["housework_jobs"] = _delete_matching(session, CleaningJob, (CleaningJob.source == DEMO_SOURCE) | (CleaningJob.title.like(f"{DEMO_PREFIX}%")))
    deleted["reminders"] = _delete_matching(session, Reminder, (Reminder.source_module == DEMO_SOURCE) | (Reminder.title.like(f"{DEMO_PREFIX}%")))
    deleted["insights"] = _delete_matching(session, Insight, (Insight.source_module == DEMO_SOURCE) | (Insight.title.like(f"{DEMO_PREFIX}%")))
    deleted["time_blocks"] = _delete_matching(session, TimeBlock, (TimeBlock.source_type == DEMO_SOURCE) | (TimeBlock.title.like(f"{DEMO_PREFIX}%")))
    deleted["schedule_requests"] = _delete_matching(session, ScheduleRequest, (ScheduleRequest.source_module == DEMO_SOURCE) | (ScheduleRequest.title.like(f"{DEMO_PREFIX}%")))
    deleted["review_items"] = _delete_matching(session, ReviewItem, (ReviewItem.source_module == DEMO_SOURCE) | (ReviewItem.title.like(f"{DEMO_PREFIX}%")))
    deleted["action_items"] = _delete_matching(session, ActionItem, (ActionItem.source_module == DEMO_SOURCE) | (ActionItem.title.like(f"{DEMO_PREFIX}%")))
    deleted["financial_accounts"] = _delete_matching(session, FinancialAccount, (FinancialAccount.source == DEMO_SOURCE) | (FinancialAccount.name.like(f"{DEMO_PREFIX}%")))

    session.commit()
    record_audit_log(session, actor="user", module="core", action="clear_demo_data", object_type="demo_data", before={"deleted": deleted, "backup_path": backup.file_path})
    record_system_log(session, level="info", module="core", message="Demo data cleared", details={"deleted": deleted, "backup_run_id": backup.id})
    return DemoDataResult(status="ok", deleted=deleted, backup_path=backup.file_path, message="Demo-marked data was cleared after creating a database backup.")
