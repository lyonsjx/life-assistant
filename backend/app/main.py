from collections.abc import AsyncIterator
import calendar
from contextlib import asynccontextmanager, contextmanager
from datetime import date, datetime, time, timedelta
import json
from pathlib import Path
import subprocess

from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, Request, Response, UploadFile, status
from fastapi.staticfiles import StaticFiles
from sqlmodel import Session, select

from .assistant.command_registry import seed_command_registry
from .assistant.routes import router as assistant_router
from .auth.routes import router as auth_router
from .calendar_integrations.event_mapping import should_sync_time_block_by_default
from .calendar_integrations.import_filters import retire_unwanted_google_import_blocks
from .calendar_integrations.routes import router as calendar_router
from .core.audit_log import record_audit_log
from .core.feature_flags import seed_default_feature_flags
from .core.production import validate_production_configuration
from .core.system_log import record_system_log
from .core.routes import router as core_router
from .config import app_env, ensure_storage_dirs, is_production, static_dir
from .dashboard.routes import router as dashboard_router
from .database import create_db_and_tables, engine, get_session
from .finance_imports.cleanup import cleanup_archives
from .finance_imports.file_utils import SUPPORTED_EXTENSIONS, ensure_import_folders, unique_destination
from .finance_imports.import_service import (
    approve_raw_transaction,
    approve_statement,
    approve_statement_row,
    exclude_raw_transaction,
    exclude_statement_row,
    get_default_source,
    get_import_settings,
    process_file,
    reject_statement,
    resolve_import_run_account,
    retry_import_run,
    scan_inbox,
)
from .finance_imports.demo_seed import seed_demo_finance_review_data
from .finance_imports.watcher import build_import_status
from .fitness.routes import router as fitness_router
from .fitness.seed import seed_fitness_settings
from .housework.routes import router as housework_router
from .insights.routes import router as insights_router
from .meals.recipe_library_bootstrap import router as meal_library_bootstrap_router
from .meals.routes import router as meals_router
from .reminders.routes import router as reminders_router
from .reminders.service import (
    create_bill_reminders,
    create_time_block_reminders,
    complete_time_block_reminders,
    dismiss_reminders_for_object,
    dismiss_time_block_reminders,
    get_reminder_settings,
)
from .scheduling.conflict_detection import resolve_conflict
from .scheduling.routes import router as scheduling_router
from .scheduling.seed import seed_default_scheduling_data
from .scheduling.time_block_visibility import is_visible_in_schedule
from .search.routes import router as search_router
from .settings.modules import seed_default_modules
from .settings.onboarding import get_or_create_onboarding_state, seed_onboarding_steps
from .settings.routes import router as settings_router
from .settings.schedule_anchors import seed_default_schedule_anchors
from .settings.user_profile import get_or_create_profile
from .security.auth_middleware import AuthMiddleware
from .security.cors import DynamicCORSMiddleware, SecurityHeadersMiddleware
from .security.routes import router as security_router
from .security.settings import seed_default_security_settings
from .models import (
    AccountImportAlias,
    AccountImportAliasCreate,
    AccountImportAliasRead,
    AccountImportAliasUpdate,
    ActionItem,
    Bill,
    BillCreate,
    BillRead,
    BillUpdate,
    BulkActionFailure,
    BulkActionSummary,
    Budget,
    BudgetCreate,
    BudgetRead,
    BudgetUpdate,
    DailyPlan,
    Debt,
    DebtCreate,
    DebtRead,
    DebtUpdate,
    FinanceDashboardSummary,
    FinanceCleanupResult,
    FinanceImportRun,
    FinanceImportRunRead,
    FinanceImportScanResult,
    FinanceImportSettingsRead,
    FinanceImportSettingsUpdate,
    FinanceImportSource,
    FinanceImportSourceCreate,
    FinanceImportSourceRead,
    FinanceImportSourceUpdate,
    FinanceImportStatus,
    FinanceOpenInboxResult,
    FinanceImportRowBulkActionRequest,
    FinanceMapImportRunRequest,
    FinanceProcessFileRequest,
    FinanceResolveImportRunAccountRequest,
    FitnessPlan,
    LiftingWorkout,
    RunLog,
    RunningWorkout,
    FinancialStatement,
    FinancialStatementRead,
    FinancialAccount,
    FinancialAccountCreate,
    FinancialAccountRead,
    FinancialAccountUpdate,
    Habit,
    HabitCreate,
    HabitLog,
    HabitLogCreate,
    HabitLogRead,
    HabitRead,
    HabitStreakState,
    ImportedTransactionRaw,
    ImportedTransactionRawRead,
    ImportedTransactionRawUpdate,
    GroceryList,
    CleaningJob,
    CleaningJobChunk,
    HomeRoom,
    HouseworkSupply,
    MealPlan,
    MealPlanEntry,
    MealPrepSession,
    PantryItem,
    Recipe,
    Routine,
    RoutineCreate,
    RoutineRead,
    RoutineUpdate,
    ScheduleDay,
    ScheduleConflict,
    ScheduleGenerateRequest,
    ScheduleRequest,
    ScheduleTemplate,
    ScheduleTemplateCreate,
    ScheduleTemplateRead,
    ScheduleWeek,
    TimeBlock,
    TimeBlockRead,
    TimeBlockUpdate,
    Transaction,
    TransactionCategory,
    TransactionCategoryCreate,
    TransactionCategoryRead,
    TransactionCategoryUpdate,
    TransactionCreate,
    TransactionRead,
    TransactionUpdate,
    SavingsGoal,
    SavingsGoalCreate,
    SavingsGoalRead,
    SavingsGoalUpdate,
    WeeklyPlan,
    WeeklyReview,
    WeeklyReviewCreate,
    WeeklyReviewRead,
    WeeklyReviewSummary,
    InboxItem,
    InboxItemCreate,
    InboxItemRead,
    InboxItemUpdate,
    Task,
    TaskCreate,
    TaskRead,
    TaskUpdate,
    RawBulkActionRequest,
    StatementTransactionRaw,
    StatementTransactionRawRead,
    StatementTransactionRawUpdate,
    ShoppingTrip,
    TransactionImportRule,
    TransactionImportRuleCreate,
    TransactionImportRuleRead,
    TransactionImportRuleUpdate,
    utc_now,
)
from .core.habit_streaks import compute_active_habit_streaks, compute_habit_streak_state


PRIORITY_WEIGHT = {"high": 0, "medium": 1, "low": 2}
DEFAULT_FLEXIBLE_TASK_MINUTES = 45
FLEXIBLE_BLOCK_BUFFER_MINUTES = 15
INACTIVE_TIME_BLOCK_STATUSES = ["cancelled", "skipped", "completed", "archived"]


def minutes_from_time(value: time) -> int:
    return value.hour * 60 + value.minute


def time_from_minutes(value: int) -> time:
    value = max(0, min(value, 23 * 60 + 59))
    return time(hour=value // 60, minute=value % 60)


def duration_minutes(start: time, end: time) -> int:
    return minutes_from_time(end) - minutes_from_time(start)


def week_start_for(value: date) -> date:
    return value - timedelta(days=value.weekday())


def week_dates(week_start: date) -> list[date]:
    return [week_start + timedelta(days=offset) for offset in range(7)]


def matches_day(item_day: int | None, item_recurrence: str, day_of_week: int) -> bool:
    if item_recurrence == "daily":
        return True
    return item_day == day_of_week


def conflicts_json(conflicts: list[str]) -> str:
    return json.dumps(conflicts)


def conflicts_from_json(value: str) -> list[str]:
    if not value:
        return []
    try:
        loaded = json.loads(value)
    except json.JSONDecodeError:
        return [value]
    return loaded if isinstance(loaded, list) else [str(loaded)]


NORMAL_SLEEP_DAYS = {0, 1, 2, 3}  # Monday-Thursday mornings.
LATE_SLEEP_DAYS = {4, 5, 6}  # Friday-Sunday mornings after work nights.
SLEEP_CATEGORIES = {"rest", "sleep"}


def default_sleep_window_for_day(day_of_week: int) -> tuple[time, time, int, time, time]:
    if day_of_week in LATE_SLEEP_DAYS:
        return time(4, 0), time(11, 30), 450, time(11, 30), time(12, 0)
    return time(0, 0), time(9, 30), 570, time(9, 30), time(10, 0)


def reconcile_default_sleep_templates(session: Session) -> int:
    """Move old default late-sleep templates from Thu-Sat mornings to Fri-Sun mornings."""
    changed = 0
    sleep_windows = {(time(0, 0), time(9, 30)), (time(4, 0), time(11, 30))}
    routine_windows = {(time(9, 30), time(10, 0)), (time(11, 30), time(12, 0))}
    for day in range(7):
        sleep_start, sleep_end, sleep_minutes, routine_start, routine_end = default_sleep_window_for_day(day)
        sleep_templates = session.exec(
            select(ScheduleTemplate).where(
                ScheduleTemplate.title == "Sleep",
                ScheduleTemplate.category.in_(SLEEP_CATEGORIES),
                ScheduleTemplate.day_of_week == day,
                ScheduleTemplate.status == "active",
            )
        ).all()
        for template in sleep_templates:
            if (template.start_time, template.end_time) not in sleep_windows:
                continue
            template.start_time = sleep_start
            template.end_time = sleep_end
            template.estimated_minutes = sleep_minutes
            template.priority = "high"
            template.rigidity = "fixed"
            template.recurrence = "weekly"
            template.updated_at = utc_now()
            session.add(template)
            changed += 1

        am_routines = session.exec(
            select(ScheduleTemplate).where(
                ScheduleTemplate.title == "AM routine",
                ScheduleTemplate.category == "routine",
                ScheduleTemplate.day_of_week == day,
                ScheduleTemplate.status == "active",
            )
        ).all()
        for template in am_routines:
            if (template.start_time, template.end_time) not in routine_windows:
                continue
            template.start_time = routine_start
            template.end_time = routine_end
            template.estimated_minutes = 30
            template.priority = "high"
            template.rigidity = "fixed"
            template.recurrence = "weekly"
            template.updated_at = utc_now()
            session.add(template)
            changed += 1
    return changed


def reconcile_default_sleep_time_blocks(session: Session) -> int:
    changed = 0
    sleep_windows = {(time(0, 0), time(9, 30)), (time(4, 0), time(11, 30))}
    routine_windows = {(time(9, 30), time(10, 0)), (time(11, 30), time(12, 0))}
    blocks = session.exec(
        select(TimeBlock).where(
            TimeBlock.status.notin_(INACTIVE_TIME_BLOCK_STATUSES),
            TimeBlock.title.in_(["Sleep", "AM routine"]),
        )
    ).all()
    for block in blocks:
        sleep_start, sleep_end, sleep_minutes, routine_start, routine_end = default_sleep_window_for_day(block.date.weekday())
        if block.title == "Sleep" and block.category in SLEEP_CATEGORIES and (block.start_time, block.end_time) in sleep_windows:
            block.day_of_week = block.date.weekday()
            block.start_time = sleep_start
            block.end_time = sleep_end
            block.estimated_minutes = sleep_minutes
            block.updated_at = utc_now()
            session.add(block)
            changed += 1
        if block.title == "AM routine" and block.category == "routine" and (block.start_time, block.end_time) in routine_windows:
            block.day_of_week = block.date.weekday()
            block.start_time = routine_start
            block.end_time = routine_end
            block.estimated_minutes = 30
            block.updated_at = utc_now()
            session.add(block)
            changed += 1
    return changed


def ensure_schedule_template_blocks_for_week(session: Session, requested_week_start: date) -> None:
    reconciled = reconcile_default_sleep_templates(session) + reconcile_default_sleep_time_blocks(session)
    week_start = week_start_for(requested_week_start)
    week_end = week_start + timedelta(days=6)
    templates = list(session.exec(select(ScheduleTemplate).where(ScheduleTemplate.status == "active")).all())
    if not templates:
        return

    weekly_plan = session.exec(select(WeeklyPlan).where(WeeklyPlan.week_start == week_start)).first()
    if weekly_plan is None:
        weekly_plan = WeeklyPlan(week_start=week_start)
        session.add(weekly_plan)
        session.flush()

    daily_plans: dict[date, DailyPlan] = {}
    for target_date in week_dates(week_start):
        daily_plan = session.exec(select(DailyPlan).where(DailyPlan.date == target_date)).first()
        if daily_plan is None:
            daily_plan = DailyPlan(weekly_plan_id=weekly_plan.id, date=target_date, day_of_week=target_date.weekday(), status="draft")
            session.add(daily_plan)
            session.flush()
        daily_plans[target_date] = daily_plan

    existing_blocks = list(
        session.exec(
            select(TimeBlock)
            .where(TimeBlock.date >= week_start, TimeBlock.date <= week_end, TimeBlock.status.notin_(INACTIVE_TIME_BLOCK_STATUSES))
            .order_by(TimeBlock.date, TimeBlock.start_time)
        ).all()
    )
    blocks_by_date: dict[date, list[TimeBlock]] = {target_date: [] for target_date in week_dates(week_start)}
    for block in existing_blocks:
        blocks_by_date.setdefault(block.date, []).append(block)

    created = False
    for target_date in week_dates(week_start):
        day_blocks = blocks_by_date[target_date]
        for template in templates:
            if template.id is None or template.start_time is None or template.end_time is None:
                continue
            if not matches_day(template.day_of_week, template.recurrence, target_date.weekday()):
                continue
            if any(block.source_type == "schedule_template" and block.source_id == template.id for block in day_blocks):
                continue
            if minutes_from_time(template.end_time) <= minutes_from_time(template.start_time):
                continue
            if block_overlaps(day_blocks, template.start_time, template.end_time):
                continue

            sync_to_google = should_sync_time_block_by_default(template.title, template.category, "schedule_template", template.estimated_minutes)
            block = TimeBlock(
                weekly_plan_id=weekly_plan.id,
                daily_plan_id=daily_plans[target_date].id,
                source_type="schedule_template",
                source_id=template.id,
                title=template.title,
                category=template.category,
                day_of_week=target_date.weekday(),
                date=target_date,
                start_time=template.start_time,
                end_time=template.end_time,
                estimated_minutes=template.estimated_minutes,
                priority=template.priority,
                rigidity=template.rigidity,
                recurrence=template.recurrence,
                status="scheduled",
                sync_to_google_calendar=sync_to_google,
                google_sync_status="not_synced" if sync_to_google else "disabled",
            )
            session.add(block)
            session.flush()
            day_blocks.append(block)
            day_blocks.sort(key=lambda item: item.start_time)
            created = True

    if created or reconciled:
        session.commit()


def seed_default_schedule_data(session: Session) -> None:
    existing_template = session.exec(select(ScheduleTemplate)).first()
    if existing_template is None:
        template_rows: list[ScheduleTemplate] = []
        for day in sorted(NORMAL_SLEEP_DAYS):
            sleep_start, sleep_end, sleep_minutes, routine_start, routine_end = default_sleep_window_for_day(day)
            template_rows.extend(
                [
                    ScheduleTemplate(
                        title="Sleep",
                        category="rest",
                        day_of_week=day,
                        start_time=sleep_start,
                        end_time=sleep_end,
                        estimated_minutes=sleep_minutes,
                        priority="high",
                        rigidity="fixed",
                        recurrence="weekly",
                    ),
                    ScheduleTemplate(
                        title="AM routine",
                        category="routine",
                        day_of_week=day,
                        start_time=routine_start,
                        end_time=routine_end,
                        estimated_minutes=30,
                        priority="high",
                        rigidity="fixed",
                        recurrence="weekly",
                    ),
                    ScheduleTemplate(
                        title="PM routine",
                        category="routine",
                        day_of_week=day,
                        start_time=time(22, 30),
                        end_time=time(23, 0),
                        estimated_minutes=30,
                        priority="medium",
                        rigidity="fixed",
                        recurrence="weekly",
                    ),
                ]
            )

        for day in sorted(LATE_SLEEP_DAYS):
            sleep_start, sleep_end, sleep_minutes, routine_start, routine_end = default_sleep_window_for_day(day)
            template_rows.extend(
                [
                    ScheduleTemplate(
                        title="Sleep",
                        category="rest",
                        day_of_week=day,
                        start_time=sleep_start,
                        end_time=sleep_end,
                        estimated_minutes=sleep_minutes,
                        priority="high",
                        rigidity="fixed",
                        recurrence="weekly",
                    ),
                    ScheduleTemplate(
                        title="AM routine",
                        category="routine",
                        day_of_week=day,
                        start_time=routine_start,
                        end_time=routine_end,
                        estimated_minutes=30,
                        priority="high",
                        rigidity="fixed",
                        recurrence="weekly",
                    ),
                    ScheduleTemplate(
                        title="PM routine",
                        category="routine",
                        day_of_week=day,
                        start_time=time(22, 30),
                        end_time=time(23, 0),
                        estimated_minutes=30,
                        priority="medium",
                        rigidity="fixed",
                        recurrence="weekly",
                    ),
                ]
            )

        template_rows.append(
            ScheduleTemplate(
                title="Weekly review",
                category="planning",
                day_of_week=6,
                start_time=time(18, 0),
                end_time=time(19, 0),
                estimated_minutes=60,
                priority="high",
                rigidity="fixed",
                recurrence="weekly",
            )
        )
        session.add_all(template_rows)

    reconcile_default_sleep_templates(session)
    reconcile_default_sleep_time_blocks(session)

    existing_routine = session.exec(select(Routine)).first()
    if existing_routine is None:
        session.add_all(
            [
                Routine(
                    title="Lower A",
                    category="training",
                    day_of_week=0,
                    start_time=time(18, 0),
                    end_time=time(19, 15),
                    estimated_minutes=75,
                    priority="high",
                    rigidity="anchored",
                    recurrence="weekly",
                ),
                Routine(
                    title="Upper A + quality run",
                    category="training",
                    day_of_week=1,
                    start_time=time(18, 0),
                    end_time=time(19, 45),
                    estimated_minutes=105,
                    priority="high",
                    rigidity="anchored",
                    recurrence="weekly",
                ),
                Routine(
                    title="Easy run",
                    category="training",
                    day_of_week=2,
                    start_time=time(18, 0),
                    end_time=time(18, 45),
                    estimated_minutes=45,
                    priority="medium",
                    rigidity="anchored",
                    recurrence="weekly",
                ),
                Routine(
                    title="Lower B",
                    category="training",
                    day_of_week=3,
                    start_time=time(18, 0),
                    end_time=time(19, 15),
                    estimated_minutes=75,
                    priority="high",
                    rigidity="anchored",
                    recurrence="weekly",
                ),
                Routine(
                    title="Upper B + easy run",
                    category="training",
                    day_of_week=4,
                    start_time=time(17, 30),
                    end_time=time(19, 0),
                    estimated_minutes=90,
                    priority="high",
                    rigidity="anchored",
                    recurrence="weekly",
                ),
                Routine(
                    title="Long run",
                    category="training",
                    day_of_week=5,
                    start_time=time(12, 30),
                    end_time=time(14, 0),
                    estimated_minutes=90,
                    priority="high",
                    rigidity="anchored",
                    recurrence="weekly",
                ),
                Routine(
                    title="Off or optional easy",
                    category="training",
                    day_of_week=6,
                    start_time=time(11, 0),
                    end_time=time(11, 30),
                    estimated_minutes=30,
                    priority="low",
                    rigidity="optional",
                    recurrence="weekly",
                ),
                Routine(
                    title="Weekly finance review",
                    category="finances",
                    day_of_week=6,
                    start_time=time(19, 0),
                    end_time=time(19, 30),
                    estimated_minutes=30,
                    priority="high",
                    rigidity="anchored",
                    recurrence="weekly",
                ),
            ]
        )

    existing_finance_review = session.exec(select(Routine).where(Routine.title == "Weekly finance review")).first()
    if existing_finance_review is None:
        session.add(
            Routine(
                title="Weekly finance review",
                category="finances",
                day_of_week=6,
                start_time=time(19, 0),
                end_time=time(19, 30),
                estimated_minutes=30,
                priority="high",
                rigidity="anchored",
                recurrence="weekly",
            )
        )

    session.commit()


def seed_default_finance_import_data(session: Session) -> None:
    settings = get_import_settings(session)
    get_default_source(session, settings)

    default_accounts = [
        {
            "name": "TD Chequing",
            "account_type": "chequing",
            "institution": "TD",
            "currency": "CAD",
            "source": "file_import",
        },
        {
            "name": "TD Infinite Visa",
            "account_type": "credit_card",
            "institution": "TD",
            "currency": "CAD",
            "source": "file_import",
        },
        {
            "name": "TD USD Visa",
            "account_type": "credit_card",
            "institution": "TD",
            "currency": "USD",
            "source": "file_import",
        },
        {
            "name": "American Express",
            "account_type": "credit_card",
            "institution": "American Express",
            "currency": "CAD",
            "source": "file_import",
        },
    ]

    accounts_by_name: dict[str, FinancialAccount] = {}
    for account_data in default_accounts:
        account = session.exec(select(FinancialAccount).where(FinancialAccount.name == account_data["name"])).first()
        if account is None:
            account = FinancialAccount(**account_data)
        else:
            for field in ["account_type", "institution", "currency", "source"]:
                if not getattr(account, field, None):
                    setattr(account, field, account_data[field])
        session.add(account)
        session.flush()
        accounts_by_name[account.name] = account

    default_aliases = [
        ("TD Chequing", "TD", "filename_contains", "chequing", 10),
        ("TD Chequing", "TD", "filename_contains", "checking", 10),
        ("TD Infinite Visa", "TD", "filename_contains", "infinite", 10),
        ("TD Infinite Visa", "TD", "filename_contains", "visa infinite", 10),
        ("TD USD Visa", "TD", "filename_contains", "usd", 10),
        ("American Express", "American Express", "filename_contains", "amex", 10),
        ("American Express", "American Express", "pdf_text_contains", "American Express", 10),
        ("American Express", "American Express", "pdf_text_contains", "AMEX", 20),
    ]
    for account_name, institution, alias_type, alias_value, priority in default_aliases:
        account = accounts_by_name.get(account_name)
        if account is None or account.id is None:
            continue
        existing = session.exec(
            select(AccountImportAlias).where(
                AccountImportAlias.account_id == account.id,
                AccountImportAlias.alias_type == alias_type,
                AccountImportAlias.alias_value == alias_value,
            )
        ).first()
        if existing is None:
            session.add(
                AccountImportAlias(
                    account_id=account.id,
                    institution=institution,
                    alias_type=alias_type,
                    alias_value=alias_value,
                    priority=priority,
                    active=True,
                )
            )

    default_categories = [
        ("Income", None, "income"),
        ("Transfers", None, "transfer"),
        ("Housing", None, "expense"),
        ("Groceries", None, "expense"),
        ("Restaurants", None, "expense"),
        ("Transportation", None, "expense"),
        ("Fitness", None, "expense"),
        ("Health", None, "expense"),
        ("Subscriptions", None, "expense"),
        ("Debt Payments", None, "expense"),
        ("Education", None, "expense"),
        ("Entertainment", None, "expense"),
        ("Shopping", None, "expense"),
        ("Household", None, "expense"),
        ("Fees & Interest", None, "expense"),
        ("Savings", None, "transfer"),
        ("Other", None, "expense"),
    ]
    for name, parent_category, category_type in default_categories:
        existing = session.exec(select(TransactionCategory).where(TransactionCategory.name == name)).first()
        if existing is None:
            session.add(
                TransactionCategory(
                    name=name,
                    parent_category=parent_category,
                    category_type=category_type,
                    monthly_budget_default=0,
                    active=True,
                )
            )

    session.commit()


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    ensure_storage_dirs()
    create_db_and_tables()
    with Session(engine) as session:
        # New installs stay empty until the user imports a lifting plan or
        # deliberately creates planner blocks. Do not seed generic routines.
        seed_fitness_settings(session)
        seed_default_feature_flags(session)
        seed_default_scheduling_data(session)
        get_or_create_profile(session)
        seed_default_modules(session)
        get_or_create_onboarding_state(session)
        seed_onboarding_steps(session)
        seed_default_schedule_anchors(session)
        get_reminder_settings(session)
        seed_command_registry(session)
        seed_default_security_settings(session)
        validate_production_configuration(session)
    yield


app = FastAPI(title="Life Assistant API", version="0.1.0", lifespan=lifespan)

@contextmanager
def request_session_context(request: Request):
    override = request.app.dependency_overrides.get(get_session)
    if override is not None:
        generator = override()
        session = next(generator)
        try:
            yield session
        finally:
            try:
                next(generator)
            except StopIteration:
                pass
        return
    with Session(engine) as session:
        yield session


app.add_middleware(AuthMiddleware, session_factory=request_session_context)
app.add_middleware(DynamicCORSMiddleware, session_factory=request_session_context)
app.add_middleware(SecurityHeadersMiddleware)
app.mount("/static", StaticFiles(directory=str(static_dir()), check_dir=False), name="static")

app.include_router(auth_router)
app.include_router(security_router)
app.include_router(meals_router)
app.include_router(meal_library_bootstrap_router)
app.include_router(calendar_router)
app.include_router(housework_router)
app.include_router(fitness_router)
app.include_router(reminders_router)
app.include_router(core_router)
app.include_router(scheduling_router)
app.include_router(settings_router)
app.include_router(dashboard_router)
app.include_router(insights_router)
app.include_router(assistant_router)
app.include_router(search_router)


@app.get("/health")
def health_check() -> dict[str, str]:
    return {"status": "ok"}


def current_week_range() -> tuple[date, date]:
    today = date.today()
    start = today - timedelta(days=today.weekday())
    end = start + timedelta(days=6)
    return start, end


def current_week_datetimes() -> tuple[datetime, datetime]:
    start, end = current_week_range()
    return datetime.combine(start, time.min), datetime.combine(end + timedelta(days=1), time.min)


def without_timezone(value: datetime) -> datetime:
    return value.replace(tzinfo=None)


def parse_dashboard_month(month: str | None) -> tuple[int, int, str]:
    if month is None:
        today = date.today()
        return today.year, today.month, today.strftime("%Y-%m")
    try:
        parsed = datetime.strptime(month, "%Y-%m")
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="month must use YYYY-MM format") from exc
    return parsed.year, parsed.month, month


def month_bounds(year: int, month: int) -> tuple[date, date]:
    start = date(year, month, 1)
    end = date(year, month, calendar.monthrange(year, month)[1])
    return start, end


def get_day_blocks(session: Session, target_date: date) -> list[TimeBlock]:
    """Return actionable blocks for scheduling and conflict detection."""
    statement = (
        select(TimeBlock)
        .where(TimeBlock.date == target_date, TimeBlock.status.notin_(INACTIVE_TIME_BLOCK_STATUSES))
        .order_by(TimeBlock.start_time, TimeBlock.end_time, TimeBlock.created_at)
    )
    return list(session.exec(statement).all())


def get_visible_day_blocks(session: Session, target_date: date) -> list[TimeBlock]:
    """Return Planner display blocks, including completed lifting sessions as history."""
    statement = (
        select(TimeBlock)
        .where(TimeBlock.date == target_date, TimeBlock.status.notin_(["cancelled", "skipped", "archived"]))
        .order_by(TimeBlock.start_time, TimeBlock.end_time, TimeBlock.created_at)
    )
    return [block for block in session.exec(statement).all() if is_visible_in_schedule(block)]


def get_daily_plan(session: Session, target_date: date) -> DailyPlan | None:
    return session.exec(select(DailyPlan).where(DailyPlan.date == target_date)).first()


def build_schedule_day(session: Session, target_date: date) -> ScheduleDay:
    ensure_schedule_template_blocks_for_week(session, target_date)
    return ScheduleDay(
        date=target_date,
        day_of_week=target_date.weekday(),
        daily_plan=get_daily_plan(session, target_date),
        time_blocks=get_visible_day_blocks(session, target_date),
    )


def build_schedule_week(session: Session, week_start: date) -> ScheduleWeek:
    week_start = week_start_for(week_start)
    retire_summary = retire_unwanted_google_import_blocks(session)
    if retire_summary.get("events_filtered") or retire_summary.get("blocks_cancelled") or retire_summary.get("events_restored"):
        session.commit()
    ensure_schedule_template_blocks_for_week(session, week_start)
    week_end = week_start + timedelta(days=6)
    weekly_plan = session.exec(select(WeeklyPlan).where(WeeklyPlan.week_start == week_start)).first()
    return ScheduleWeek(
        week_start=week_start,
        week_end=week_end,
        weekly_plan=weekly_plan,
        days=[build_schedule_day(session, target_date) for target_date in week_dates(week_start)],
        conflicts=conflicts_from_json(weekly_plan.conflicts) if weekly_plan else [],
    )


def ensure_lifting_workouts_for_visible_week(session: Session, week_start: date) -> None:
    normalized_week_start = week_start_for(week_start)
    current_week_start = week_start_for(date.today())
    if normalized_week_start < current_week_start:
        return
    week_end = normalized_week_start + timedelta(days=6)
    try:
        from .fitness.scheduling_hooks import repair_lifting_planner_blocks

        repair_lifting_planner_blocks(session, start=normalized_week_start, end=week_end)
    except Exception as exc:  # pragma: no cover - Planner should still render if fitness repair fails.
        record_system_log(
            session,
            level="warning",
            module="fitness",
            message="Fitness workouts could not be materialized while loading Planner week",
            details={"error": str(exc), "week_start": normalized_week_start.isoformat()},
        )


def block_overlaps(existing_blocks: list[TimeBlock], start_value: time, end_value: time) -> TimeBlock | None:
    start_minutes = minutes_from_time(start_value)
    end_minutes = minutes_from_time(end_value)
    for block in existing_blocks:
        if start_minutes < minutes_from_time(block.end_time) and end_minutes > minutes_from_time(block.start_time):
            return block
    return None


def active_uncompleted_tasks_for_week(session: Session, week_start: date) -> list[Task]:
    week_end = week_start + timedelta(days=6)
    tasks = list(session.exec(select(Task)).all())
    eligible = [
        task
        for task in tasks
        if task.status.lower() not in {"completed", "done"}
        and (task.due_date is None or task.due_date <= week_end)
    ]
    return sorted(
        eligible,
        key=lambda task: (
            PRIORITY_WEIGHT.get(task.priority.lower(), 1),
            task.due_date or week_end,
            task.created_at,
        ),
    )


def find_open_slot(blocks: list[TimeBlock], minutes_needed: int) -> tuple[time, time] | None:
    occupied: list[tuple[int, int]] = []
    for block in blocks:
        start = minutes_from_time(block.start_time)
        end = minutes_from_time(block.end_time)
        if block.rigidity == "flexible":
            end += FLEXIBLE_BLOCK_BUFFER_MINUTES
        occupied.append((max(0, start), min(23 * 60 + 59, end)))

    occupied.sort()
    cursor = 0
    for start, end in occupied:
        if start - cursor >= minutes_needed:
            return time_from_minutes(cursor), time_from_minutes(cursor + minutes_needed)
        cursor = max(cursor, end)

    day_end = 23 * 60 + 59
    if day_end - cursor >= minutes_needed:
        return time_from_minutes(cursor), time_from_minutes(cursor + minutes_needed)
    return None


def due_date_for_bill(bill: Bill, year: int, month: int) -> date:
    if bill.due_date is not None and bill.due_date.year == year and bill.due_date.month == month:
        return bill.due_date
    last_day = calendar.monthrange(year, month)[1]
    return date(year, month, min(bill.due_day, last_day))


def bill_reminders_for_week(session: Session, week_start: date) -> list[tuple[Bill, date, date]]:
    week_end = week_start + timedelta(days=6)
    month_candidates = {
        (week_start.year, week_start.month),
        (week_end.year, week_end.month),
        ((week_end + timedelta(days=31)).year, (week_end + timedelta(days=31)).month),
    }
    bills = list(session.exec(select(Bill).where(Bill.active == True)).all())  # noqa: E712
    reminders: list[tuple[Bill, date, date]] = []

    for bill in bills:
        for year, month in month_candidates:
            bill_due_date = due_date_for_bill(bill, year, month)
            reminder_date = bill_due_date - timedelta(days=bill.reminder_days_before)
            if week_start <= reminder_date <= week_end:
                reminders.append((bill, reminder_date, bill_due_date))

    return reminders


def generate_week_schedule(session: Session, requested_week_start: date) -> ScheduleWeek:
    week_start = week_start_for(requested_week_start)
    week_end = week_start + timedelta(days=6)
    conflicts: list[str] = []

    weekly_plan = session.exec(select(WeeklyPlan).where(WeeklyPlan.week_start == week_start)).first()
    if weekly_plan is None:
        weekly_plan = WeeklyPlan(week_start=week_start)
        session.add(weekly_plan)
        session.flush()
    else:
        weekly_plan.updated_at = utc_now()
        weekly_plan.status = "draft"

    preserved_blocks = list(
        session.exec(
            select(TimeBlock).where(
                TimeBlock.date >= week_start,
                TimeBlock.date <= week_end,
                TimeBlock.status.notin_(INACTIVE_TIME_BLOCK_STATUSES),
                (
                    (TimeBlock.source_type == "google_calendar")
                    | (TimeBlock.source_schedule_request_id != None)  # noqa: E711
                    | (TimeBlock.google_calendar_event_id != None)  # noqa: E711
                    | (TimeBlock.sync_to_google_calendar == True)  # noqa: E712
                ),
            )
        ).all()
    )
    for block in preserved_blocks:
        block.weekly_plan_id = weekly_plan.id
        block.daily_plan_id = None
        session.add(block)
    session.flush()

    for block in session.exec(select(TimeBlock).where(TimeBlock.date >= week_start, TimeBlock.date <= week_end)).all():
        if block.source_type == "google_calendar" or block.source_schedule_request_id is not None or block.google_calendar_event_id is not None or block.sync_to_google_calendar:
            continue
        session.delete(block)
    for daily_plan in session.exec(select(DailyPlan).where(DailyPlan.date >= week_start, DailyPlan.date <= week_end)).all():
        session.delete(daily_plan)
    session.flush()

    daily_plans: dict[date, DailyPlan] = {}
    blocks_by_date: dict[date, list[TimeBlock]] = {target_date: [] for target_date in week_dates(week_start)}
    for block in preserved_blocks:
        blocks_by_date.setdefault(block.date, []).append(block)
    for day_blocks in blocks_by_date.values():
        day_blocks.sort(key=lambda item: item.start_time)
    for target_date in week_dates(week_start):
        daily_plan = DailyPlan(
            weekly_plan_id=weekly_plan.id,
            date=target_date,
            day_of_week=target_date.weekday(),
            status="draft",
        )
        session.add(daily_plan)
        session.flush()
        daily_plans[target_date] = daily_plan
    for block in preserved_blocks:
        block.weekly_plan_id = weekly_plan.id
        block.daily_plan_id = daily_plans.get(block.date).id if daily_plans.get(block.date) else None
        session.add(block)
    session.flush()

    def add_generated_block(
        target_date: date,
        *,
        title: str,
        category: str,
        start_value: time,
        end_value: time,
        estimated_minutes: int,
        priority: str,
        rigidity: str,
        recurrence: str,
        source_type: str,
        source_id: int | None,
    ) -> TimeBlock | None:
        if minutes_from_time(end_value) <= minutes_from_time(start_value):
            conflicts.append(f"{title} on {target_date.isoformat()} has an invalid time range.")
            return None

        existing_blocks = blocks_by_date[target_date]
        overlapping = block_overlaps(existing_blocks, start_value, end_value)
        if overlapping:
            conflicts.append(
                f"{title} on {target_date.isoformat()} overlaps with {overlapping.title} "
                f"({overlapping.start_time.strftime('%H:%M')}-{overlapping.end_time.strftime('%H:%M')})."
            )
            return None

        sync_to_google = should_sync_time_block_by_default(title, category, source_type, estimated_minutes)
        block = TimeBlock(
            weekly_plan_id=weekly_plan.id,
            daily_plan_id=daily_plans[target_date].id,
            source_type=source_type,
            source_id=source_id,
            title=title,
            category=category,
            day_of_week=target_date.weekday(),
            date=target_date,
            start_time=start_value,
            end_time=end_value,
            estimated_minutes=estimated_minutes,
            priority=priority,
            rigidity=rigidity,
            recurrence=recurrence,
            status="scheduled",
            sync_to_google_calendar=sync_to_google,
            google_sync_status="not_synced" if sync_to_google else "disabled",
        )
        session.add(block)
        session.flush()
        existing_blocks.append(block)
        existing_blocks.sort(key=lambda item: item.start_time)
        return block

    templates = list(session.exec(select(ScheduleTemplate).where(ScheduleTemplate.status == "active")).all())
    for target_date in week_dates(week_start):
        for template in templates:
            if (
                template.start_time
                and template.end_time
                and template.id is not None
                and matches_day(template.day_of_week, template.recurrence, target_date.weekday())
            ):
                add_generated_block(
                    target_date,
                    title=template.title,
                    category=template.category,
                    start_value=template.start_time,
                    end_value=template.end_time,
                    estimated_minutes=template.estimated_minutes,
                    priority=template.priority,
                    rigidity=template.rigidity,
                    recurrence=template.recurrence,
                    source_type="schedule_template",
                    source_id=template.id,
                )

    routines = list(session.exec(select(Routine).where(Routine.status == "active")).all())
    for target_date in week_dates(week_start):
        for routine in routines:
            if not routine.id or not matches_day(routine.day_of_week, routine.recurrence, target_date.weekday()):
                continue
            if not routine.start_time:
                conflicts.append(f"{routine.title} on {target_date.isoformat()} has no anchor time.")
                continue
            routine_end = routine.end_time or time_from_minutes(minutes_from_time(routine.start_time) + routine.estimated_minutes)
            add_generated_block(
                target_date,
                title=routine.title,
                category=routine.category,
                start_value=routine.start_time,
                end_value=routine_end,
                estimated_minutes=routine.estimated_minutes,
                priority=routine.priority,
                rigidity=routine.rigidity,
                recurrence=routine.recurrence,
                source_type="routine",
                source_id=routine.id,
            )

    for bill, reminder_date, bill_due_date in bill_reminders_for_week(session, week_start):
        if bill.id is None:
            continue
        existing_reminder = any(
            block.source_type == "bill" and block.source_id == bill.id and block.date == reminder_date
            for block in blocks_by_date[reminder_date]
        )
        if existing_reminder:
            continue

        minutes_needed = 30
        slot = find_open_slot(blocks_by_date[reminder_date], minutes_needed)
        if not slot:
            conflicts.append(f"Could not schedule bill reminder for {bill.name} on {reminder_date.isoformat()}.")
            continue
        start_value, end_value = slot
        add_generated_block(
            reminder_date,
            title=f"Bill reminder: {bill.name}",
            category="finances",
            start_value=start_value,
            end_value=end_value,
            estimated_minutes=minutes_needed,
            priority="high",
            rigidity="optional",
            recurrence="monthly",
            source_type="bill",
            source_id=bill.id,
        )

    for task in active_uncompleted_tasks_for_week(session, week_start):
        scheduled = False
        candidate_dates = week_dates(week_start)
        if task.due_date:
            candidate_dates = [target_date for target_date in candidate_dates if target_date <= task.due_date]
            if not candidate_dates:
                candidate_dates = [week_start]

        for target_date in candidate_dates:
            slot = find_open_slot(blocks_by_date[target_date], DEFAULT_FLEXIBLE_TASK_MINUTES)
            if not slot:
                continue
            task_id = task.id
            if task_id is None:
                continue
            start_value, end_value = slot
            add_generated_block(
                target_date,
                title=task.title,
                category=task.area or "task",
                start_value=start_value,
                end_value=end_value,
                estimated_minutes=DEFAULT_FLEXIBLE_TASK_MINUTES,
                priority=task.priority,
                rigidity="flexible",
                recurrence="none",
                source_type="task",
                source_id=task_id,
            )
            scheduled = True
            break

        if not scheduled:
            conflicts.append(f"Could not schedule flexible task: {task.title}.")

    weekly_plan.conflicts = conflicts_json(conflicts)
    for target_date, daily_plan in daily_plans.items():
        daily_conflicts = [message for message in conflicts if target_date.isoformat() in message]
        daily_plan.conflicts = conflicts_json(daily_conflicts)

    session.add(weekly_plan)
    session.commit()
    for blocks in blocks_by_date.values():
        for block in blocks:
            create_time_block_reminders(session, block)
    try:
        from .fitness.scheduling_hooks import create_next_week_fitness_requests
        from .scheduling.planner_engine import process_pending_requests

        create_next_week_fitness_requests(session, week_start=week_start)
        process_pending_requests(session, start_date=week_start, end_date=week_end)
    except Exception as exc:  # pragma: no cover - defensive guard; generation should still return the rest of the plan.
        record_system_log(
            session,
            level="warning",
            module="fitness",
            message="Fitness workouts could not be scheduled during weekly generation",
            details={"error": str(exc), "week_start": week_start.isoformat()},
        )
    return build_schedule_week(session, week_start)


@app.get("/schedule/week", response_model=ScheduleWeek)
def get_schedule_week(
    week_start: date | None = None,
    session: Session = Depends(get_session),
) -> ScheduleWeek:
    normalized_week_start = week_start_for(week_start or date.today())
    ensure_lifting_workouts_for_visible_week(session, normalized_week_start)
    return build_schedule_week(session, normalized_week_start)


@app.post("/schedule/generate-week", response_model=ScheduleWeek, status_code=status.HTTP_201_CREATED)
def generate_schedule_week(
    request: ScheduleGenerateRequest | None = None,
    session: Session = Depends(get_session),
) -> ScheduleWeek:
    requested_week_start = request.week_start if request and request.week_start else date.today()
    return generate_week_schedule(session, requested_week_start)


@app.get("/schedule/day", response_model=ScheduleDay)
def get_schedule_day(
    target_date: date = Query(alias="date"),
    session: Session = Depends(get_session),
) -> ScheduleDay:
    return build_schedule_day(session, target_date)


@app.post("/schedule/generate-day", response_model=ScheduleDay, status_code=status.HTTP_201_CREATED)
def generate_schedule_day(
    request: ScheduleGenerateRequest | None = None,
    session: Session = Depends(get_session),
) -> ScheduleDay:
    target_date = request.date if request and request.date else date.today()
    generate_week_schedule(session, target_date)
    return build_schedule_day(session, target_date)


@app.post("/routines", response_model=RoutineRead, status_code=status.HTTP_201_CREATED)
def create_routine(routine: RoutineCreate, session: Session = Depends(get_session)) -> Routine:
    db_routine = Routine.model_validate(routine)
    session.add(db_routine)
    session.commit()
    session.refresh(db_routine)
    return db_routine


@app.get("/routines", response_model=list[RoutineRead])
def list_routines(session: Session = Depends(get_session)) -> list[Routine]:
    statement = select(Routine).order_by(Routine.day_of_week, Routine.start_time, Routine.created_at)
    return list(session.exec(statement).all())


@app.patch("/routines/{routine_id}", response_model=RoutineRead)
def update_routine(
    routine_id: int,
    routine_update: RoutineUpdate,
    session: Session = Depends(get_session),
) -> Routine:
    db_routine = session.get(Routine, routine_id)
    if db_routine is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Routine not found")

    for field, value in routine_update.model_dump(exclude_unset=True).items():
        setattr(db_routine, field, value)
    db_routine.updated_at = utc_now()
    session.add(db_routine)
    session.commit()
    session.refresh(db_routine)
    return db_routine


@app.delete("/routines/{routine_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_routine(routine_id: int, session: Session = Depends(get_session)) -> Response:
    db_routine = session.get(Routine, routine_id)
    if db_routine is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Routine not found")

    session.delete(db_routine)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.post("/schedule-templates", response_model=ScheduleTemplateRead, status_code=status.HTTP_201_CREATED)
def create_schedule_template(
    template: ScheduleTemplateCreate,
    session: Session = Depends(get_session),
) -> ScheduleTemplate:
    db_template = ScheduleTemplate.model_validate(template)
    session.add(db_template)
    session.commit()
    session.refresh(db_template)
    return db_template


@app.get("/schedule-templates", response_model=list[ScheduleTemplateRead])
def list_schedule_templates(session: Session = Depends(get_session)) -> list[ScheduleTemplate]:
    statement = select(ScheduleTemplate).order_by(ScheduleTemplate.day_of_week, ScheduleTemplate.start_time, ScheduleTemplate.created_at)
    return list(session.exec(statement).all())


@app.patch("/time-blocks/{block_id}", response_model=TimeBlockRead)
def update_time_block(
    block_id: int,
    block_update: TimeBlockUpdate,
    session: Session = Depends(get_session),
) -> TimeBlock:
    db_block = session.get(TimeBlock, block_id)
    if db_block is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Time block not found")

    update_data = block_update.model_dump(exclude_unset=True)
    before_status = db_block.status
    for field, value in update_data.items():
        setattr(db_block, field, value)

    if "date" in update_data:
        db_block.day_of_week = db_block.date.weekday()

    time_fields_changed = bool({"date", "start_time", "end_time"}.intersection(update_data))
    activating_block = "status" in update_data and before_status in {"cancelled", "skipped"} and db_block.status not in {"cancelled", "skipped"}
    deactivating_block = "status" in update_data and db_block.status in {"completed", "skipped", "cancelled", "archived"}

    if not deactivating_block and minutes_from_time(db_block.end_time) <= minutes_from_time(db_block.start_time):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Time block end_time must be after start_time")

    if not deactivating_block and (time_fields_changed or activating_block) and db_block.status not in {"cancelled", "skipped"}:
        sibling_blocks = [
            block
            for block in get_day_blocks(session, db_block.date)
            if block.id != db_block.id
        ]
        overlapping = block_overlaps(sibling_blocks, db_block.start_time, db_block.end_time)
        if overlapping:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Time block overlaps with {overlapping.title} "
                    f"({overlapping.start_time.strftime('%H:%M')}-{overlapping.end_time.strftime('%H:%M')})"
                ),
            )

    local_sync_fields = {
        "title",
        "category",
        "date",
        "start_time",
        "end_time",
        "estimated_minutes",
        "status",
        "source_type",
        "source_id",
        "source_schedule_request_id",
    }
    if db_block.sync_to_google_calendar and local_sync_fields.intersection(update_data) and "google_sync_status" not in update_data:
        db_block.google_sync_status = "not_synced"
        db_block.google_sync_error = None
    if "sync_to_google_calendar" in update_data and db_block.sync_to_google_calendar and not db_block.google_calendar_event_id:
        db_block.google_sync_status = "not_synced"
        db_block.google_sync_error = None
    if "sync_to_google_calendar" in update_data and not db_block.sync_to_google_calendar:
        db_block.google_sync_status = "disabled"
        db_block.google_sync_error = None
    if (
        db_block.source_type == "google_calendar"
        and "status" in update_data
        and db_block.status in {"cancelled", "skipped"}
        and update_data.get("google_sync_status") is None
    ):
        db_block.google_sync_status = "hidden"
        db_block.google_sync_error = "Hidden by user in Life Assistant"

    db_block.updated_at = utc_now()
    if db_block.source_type == "LiftingWorkout" and db_block.source_id is not None:
        try:
            from .fitness.scheduling_hooks import sync_lifting_workout_from_time_block

            sync_lifting_workout_from_time_block(session, db_block)
        except Exception as exc:  # pragma: no cover - Planner edits should still save if fitness sync fails.
            record_system_log(
                session,
                level="warning",
                module="fitness",
                message="Lifting workout could not be synced after Planner block edit",
                details={"time_block_id": db_block.id, "source_id": db_block.source_id, "error": str(exc)},
            )
    if db_block.status in {"completed", "skipped"}:
        linked_request = session.get(ScheduleRequest, db_block.source_schedule_request_id) if db_block.source_schedule_request_id else None
        action_id = None
        if db_block.source_type == "action_item":
            action_id = db_block.source_id
        if linked_request and linked_request.source_object_type == "action_item":
            action_id = linked_request.source_object_id
        if action_id is not None:
            action_item = session.get(ActionItem, action_id)
            if action_item is not None and action_item.status not in {"completed", "skipped", "archived"}:
                action_item.status = db_block.status
                action_item.updated_at = utc_now()
                session.add(action_item)

        chunk_id = None
        if db_block.source_type == "housework_chunk":
            chunk_id = db_block.source_id
        if linked_request and linked_request.source_object_type in {"cleaning_job_chunk", "CleaningJobChunk"}:
            chunk_id = linked_request.source_object_id
        if chunk_id is not None:
            chunk = session.get(CleaningJobChunk, chunk_id)
            if chunk is not None and chunk.status not in {"completed", "skipped", "archived"}:
                chunk.status = db_block.status
                chunk.completed_at = utc_now() if db_block.status == "completed" else chunk.completed_at
                chunk.updated_at = utc_now()
                session.add(chunk)

    session.add(db_block)
    session.commit()
    session.refresh(db_block)
    if db_block.status == "completed":
        complete_time_block_reminders(session, db_block)
    elif db_block.status in {"skipped", "cancelled", "archived"}:
        dismiss_time_block_reminders(session, db_block)
        if db_block.id is not None:
            related_conflicts = list(
                session.exec(
                    select(ScheduleConflict).where(
                        ScheduleConflict.status == "open",
                        ScheduleConflict.related_time_block_id == db_block.id,
                    )
                ).all()
            )
            source_conflicts = list(
                session.exec(
                    select(ScheduleConflict).where(
                        ScheduleConflict.status == "open",
                        ScheduleConflict.source_object_type == "time_block",
                        ScheduleConflict.source_object_id == db_block.id,
                    )
                ).all()
            )
            for conflict in {conflict.id: conflict for conflict in related_conflicts + source_conflicts if conflict.id is not None}.values():
                resolve_conflict(session, conflict)
            session.refresh(db_block)
    else:
        create_time_block_reminders(session, db_block)
    return db_block


@app.get("/tasks", response_model=list[TaskRead])
def list_tasks(session: Session = Depends(get_session)) -> list[Task]:
    statement = select(Task).order_by(Task.created_at.desc())
    return list(session.exec(statement).all())


@app.post("/tasks", response_model=TaskRead, status_code=status.HTTP_201_CREATED)
def create_task(task: TaskCreate, session: Session = Depends(get_session)) -> Task:
    db_task = Task.model_validate(task)
    if db_task.status.lower() in {"completed", "done"}:
        db_task.completed_at = utc_now()

    session.add(db_task)
    session.commit()
    session.refresh(db_task)
    return db_task


@app.patch("/tasks/{task_id}", response_model=TaskRead)
def update_task(
    task_id: int,
    task_update: TaskUpdate,
    session: Session = Depends(get_session),
) -> Task:
    db_task = session.get(Task, task_id)
    if db_task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")

    update_data = task_update.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(db_task, field, value)

    if "status" in update_data and "completed_at" not in update_data:
        db_task.completed_at = utc_now() if db_task.status.lower() in {"completed", "done"} else None

    session.add(db_task)
    session.commit()
    session.refresh(db_task)
    return db_task


@app.delete("/tasks/{task_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_task(task_id: int, session: Session = Depends(get_session)) -> Response:
    db_task = session.get(Task, task_id)
    if db_task is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Task not found")

    session.delete(db_task)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.get("/inbox", response_model=list[InboxItemRead])
def list_inbox_items(session: Session = Depends(get_session)) -> list[InboxItem]:
    statement = select(InboxItem).order_by(InboxItem.created_at.desc())
    return list(session.exec(statement).all())


@app.post("/inbox", response_model=InboxItemRead, status_code=status.HTTP_201_CREATED)
def create_inbox_item(item: InboxItemCreate, session: Session = Depends(get_session)) -> InboxItem:
    db_item = InboxItem.model_validate(item)
    if db_item.status.lower() in {"processed", "done"}:
        db_item.processed_at = utc_now()

    session.add(db_item)
    session.commit()
    session.refresh(db_item)
    return db_item


@app.patch("/inbox/{item_id}", response_model=InboxItemRead)
def update_inbox_item(
    item_id: int,
    item_update: InboxItemUpdate,
    session: Session = Depends(get_session),
) -> InboxItem:
    db_item = session.get(InboxItem, item_id)
    if db_item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Inbox item not found")

    update_data = item_update.model_dump(exclude_unset=True)
    for field, value in update_data.items():
        setattr(db_item, field, value)

    if "status" in update_data and "processed_at" not in update_data:
        db_item.processed_at = utc_now() if db_item.status.lower() in {"processed", "done"} else None

    session.add(db_item)
    session.commit()
    session.refresh(db_item)
    return db_item


@app.delete("/inbox/{item_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_inbox_item(item_id: int, session: Session = Depends(get_session)) -> Response:
    db_item = session.get(InboxItem, item_id)
    if db_item is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Inbox item not found")

    session.delete(db_item)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.get("/habits", response_model=list[HabitRead])
def list_habits(session: Session = Depends(get_session)) -> list[Habit]:
    statement = select(Habit).where(Habit.is_active == True).order_by(Habit.created_at.desc())  # noqa: E712
    return list(session.exec(statement).all())


@app.post("/habits", response_model=HabitRead, status_code=status.HTTP_201_CREATED)
def create_habit(habit: HabitCreate, session: Session = Depends(get_session)) -> Habit:
    db_habit = Habit.model_validate(habit)
    if db_habit.unlocks_habit_id is not None and session.get(Habit, db_habit.unlocks_habit_id) is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unlocked habit was not found")
    session.add(db_habit)
    session.commit()
    session.refresh(db_habit)
    return db_habit


@app.get("/habits/streak-summary", response_model=list[HabitStreakState])
def habit_streak_summary(session: Session = Depends(get_session)) -> list[HabitStreakState]:
    return compute_active_habit_streaks(session)


@app.get("/habits/{habit_id}/streak", response_model=HabitStreakState)
def habit_streak(habit_id: int, session: Session = Depends(get_session)) -> HabitStreakState:
    habit = session.get(Habit, habit_id)
    if habit is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Habit not found")
    return compute_habit_streak_state(session, habit)


@app.get("/habit-logs/week", response_model=list[HabitLogRead])
def list_current_week_habit_logs(session: Session = Depends(get_session)) -> list[HabitLog]:
    start, end = current_week_range()
    statement = (
        select(HabitLog)
        .where(HabitLog.log_date >= start, HabitLog.log_date <= end)
        .order_by(HabitLog.log_date.desc(), HabitLog.created_at.desc())
    )
    return list(session.exec(statement).all())


@app.post("/habits/{habit_id}/logs", response_model=HabitLogRead, status_code=status.HTTP_201_CREATED)
def log_habit_completion(
    habit_id: int,
    habit_log: HabitLogCreate,
    session: Session = Depends(get_session),
) -> HabitLog:
    habit = session.get(Habit, habit_id)
    if habit is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Habit not found")

    log_date = habit_log.log_date or date.today()
    existing_statement = select(HabitLog).where(HabitLog.habit_id == habit_id, HabitLog.log_date == log_date)
    db_log = session.exec(existing_statement).first()

    if db_log is None:
        db_log = HabitLog(habit_id=habit_id, log_date=log_date, completed=habit_log.completed)
    else:
        db_log.completed = habit_log.completed

    session.add(db_log)
    session.commit()
    session.refresh(db_log)
    return db_log


@app.get("/weekly-review", response_model=WeeklyReviewSummary)
def get_weekly_review_summary(session: Session = Depends(get_session)) -> WeeklyReviewSummary:
    week_start, week_end = current_week_range()
    week_start_at, next_week_start_at = current_week_datetimes()
    today = date.today()

    tasks = list(session.exec(select(Task).order_by(Task.created_at.desc())).all())
    tasks_completed = [
        task
        for task in tasks
        if task.completed_at and week_start_at <= without_timezone(task.completed_at) < next_week_start_at
    ]
    tasks_overdue = [
        task
        for task in tasks
        if task.due_date and task.due_date < today and task.status.lower() not in {"completed", "done"}
    ]

    inbox_items = list(session.exec(select(InboxItem).order_by(InboxItem.created_at.desc())).all())
    inbox_items_captured = [
        item for item in inbox_items if week_start_at <= without_timezone(item.created_at) < next_week_start_at
    ]

    habits = list(session.exec(select(Habit).where(Habit.is_active == True).order_by(Habit.created_at.desc())).all())  # noqa: E712
    habit_logs = list(
        session.exec(
            select(HabitLog).where(
                HabitLog.log_date >= week_start,
                HabitLog.log_date <= week_end,
                HabitLog.completed == True,  # noqa: E712
            )
        ).all()
    )
    habit_log_counts = {habit.id: 0 for habit in habits if habit.id is not None}
    for log in habit_logs:
        habit_log_counts[log.habit_id] = habit_log_counts.get(log.habit_id, 0) + 1

    latest_review = session.exec(
        select(WeeklyReview).where(WeeklyReview.week_start == week_start).order_by(WeeklyReview.created_at.desc())
    ).first()

    next_week_start = week_start + timedelta(days=7)
    next_meal_plan = session.exec(
        select(MealPlan)
        .where(MealPlan.week_start_date == next_week_start, MealPlan.status.in_(["draft", "active"]))
        .order_by(MealPlan.created_at.desc())
    ).first()
    next_grocery_list = None
    grocery_shopping_scheduled = False
    meal_prep_scheduled = False
    if next_meal_plan and next_meal_plan.id is not None:
        next_grocery_list = session.exec(select(GroceryList).where(GroceryList.meal_plan_id == next_meal_plan.id)).first()
        meal_prep_sessions = list(session.exec(select(MealPrepSession).where(MealPrepSession.meal_plan_id == next_meal_plan.id)).all())
        meal_prep_scheduled = any(item.schedule_request_id is not None or item.planner_time_block_id is not None for item in meal_prep_sessions)
        if next_grocery_list and next_grocery_list.id is not None:
            shopping_trips = list(session.exec(select(ShoppingTrip).where(ShoppingTrip.grocery_list_id == next_grocery_list.id)).all())
            grocery_shopping_scheduled = any(item.schedule_request_id is not None or item.planner_time_block_id is not None for item in shopping_trips)

    low_stock_staples = list(
        session.exec(
            select(PantryItem).where(
                PantryItem.active == True,  # noqa: E712
                PantryItem.staple == True,  # noqa: E712
            )
        ).all()
    )
    pantry_low_stock_count = sum(
        1 for item in low_stock_staples if item.low_stock_threshold is not None and (item.quantity or 0) <= item.low_stock_threshold
    )
    meal_entries_this_week = list(
        session.exec(select(MealPlanEntry).where(MealPlanEntry.date >= week_start, MealPlanEntry.date <= week_end)).all()
    )
    recipe_by_id = {
        recipe.id: recipe.title
        for recipe in session.exec(select(Recipe)).all()
        if recipe.id is not None
    }
    recipes_worked_well = [
        recipe_by_id.get(entry.recipe_id, "Recipe")
        for entry in meal_entries_this_week
        if entry.status in {"cooked", "made"} or entry.was_made
    ]
    meals_skipped = [
        recipe_by_id.get(entry.recipe_id, "Recipe")
        for entry in meal_entries_this_week
        if entry.status == "skipped" or entry.was_skipped
    ]
    rooms_by_id = {
        room.id: room.name
        for room in session.exec(select(HomeRoom)).all()
        if room.id is not None
    }
    completed_housework_jobs = [
        job
        for job in session.exec(select(CleaningJob).where(CleaningJob.status == "completed")).all()
        if job.last_completed_at and week_start_at <= without_timezone(job.last_completed_at) < next_week_start_at
    ]
    housework_rooms_cleaned = sorted(
        {
            rooms_by_id.get(job.room_id, "General")
            for job in completed_housework_jobs
        }
    )
    housework_jobs_skipped = [
        job.title
        for job in session.exec(select(CleaningJob).where(CleaningJob.status == "skipped").order_by(CleaningJob.updated_at.desc())).all()
    ][:8]
    active_housework_jobs = list(
        session.exec(select(CleaningJob).where(CleaningJob.status.in_(["approved", "scheduled", "suggested", "skipped"]))).all()
    )
    active_housework_counts: dict[int, int] = {}
    for job in active_housework_jobs:
        if job.room_id is not None:
            active_housework_counts[job.room_id] = active_housework_counts.get(job.room_id, 0) + 1
    housework_rooms_building_up = [
        rooms_by_id.get(room_id, "General")
        for room_id, count in sorted(active_housework_counts.items(), key=lambda item: item[1], reverse=True)
        if count >= 3
    ][:5]
    housework_overdue_recurring_jobs = [
        job.title
        for job in active_housework_jobs
        if job.recurrence_rule and job.due_date and job.due_date < today and job.status != "completed"
    ][:8]
    housework_suggested_next_week_minutes = sum(
        chunk.estimated_minutes
        for chunk in session.exec(select(CleaningJobChunk).where(CleaningJobChunk.status.in_(["approved", "skipped"]))).all()
    )
    fitness_plan = session.exec(select(FitnessPlan).where(FitnessPlan.status == "active").order_by(FitnessPlan.created_at.desc())).first()
    running_workouts = list(session.exec(select(RunningWorkout).where(RunningWorkout.planned_date >= week_start, RunningWorkout.planned_date <= week_end)).all())
    lifting_workouts = list(session.exec(select(LiftingWorkout).where(LiftingWorkout.planned_date >= week_start, LiftingWorkout.planned_date <= week_end)).all())
    run_logs = list(session.exec(select(RunLog).where(RunLog.date >= week_start, RunLog.date <= week_end)).all())
    fitness_total_mileage = round(
        sum(log.distance * 0.621371 if log.distance_unit == "km" else log.distance for log in run_logs),
        2,
    )

    return WeeklyReviewSummary(
        week_start=week_start,
        week_end=week_end,
        tasks_completed=tasks_completed,
        tasks_overdue=tasks_overdue,
        inbox_items_captured=inbox_items_captured,
        habit_completion_counts=[
            {
                "habit_id": habit.id,
                "habit_name": habit.name,
                "completed_count": habit_log_counts.get(habit.id, 0),
            }
            for habit in habits
            if habit.id is not None
        ],
        latest_review=latest_review,
        next_week_has_meal_plan=next_meal_plan is not None,
        next_week_has_grocery_list=next_grocery_list is not None,
        grocery_shopping_scheduled=grocery_shopping_scheduled,
        meal_prep_scheduled=meal_prep_scheduled,
        pantry_low_stock_count=pantry_low_stock_count,
        recipes_worked_well=recipes_worked_well,
        meals_skipped=meals_skipped,
        housework_rooms_cleaned=housework_rooms_cleaned,
        housework_jobs_skipped=housework_jobs_skipped,
        housework_rooms_building_up=housework_rooms_building_up,
        housework_overdue_recurring_jobs=housework_overdue_recurring_jobs,
        housework_suggested_next_week_minutes=housework_suggested_next_week_minutes,
        fitness_planned_runs=len(running_workouts),
        fitness_completed_runs=len([workout for workout in running_workouts if workout.status == "completed"]),
        fitness_total_mileage=fitness_total_mileage,
        fitness_mileage_target=fitness_plan.weekly_mileage_target if fitness_plan else None,
        fitness_planned_lifts=len(lifting_workouts),
        fitness_completed_lifts=len([workout for workout in lifting_workouts if workout.status == "completed"]),
        fitness_skipped_workouts=len([workout for workout in running_workouts if workout.status == "skipped"]) + len([workout for workout in lifting_workouts if workout.status == "skipped"]),
    )


@app.post("/weekly-reviews", response_model=WeeklyReviewRead, status_code=status.HTTP_201_CREATED)
def create_weekly_review(review: WeeklyReviewCreate, session: Session = Depends(get_session)) -> WeeklyReview:
    week_start, _ = current_week_range()
    selected_week_start = review.week_start or review.week_start_date or week_start
    db_review = WeeklyReview(
        week_start=selected_week_start,
        week_start_date=review.week_start_date or selected_week_start,
        week_end_date=review.week_end_date or selected_week_start + timedelta(days=6),
        reflection=review.reflection,
        priorities_next_week=review.priorities_next_week,
        status=review.status,
        summary=review.summary,
        wins=review.wins,
        blockers=review.blockers,
        too_heavy_categories=review.too_heavy_categories,
        needs_more_structure=review.needs_more_structure,
        needs_less_structure=review.needs_less_structure,
        next_week_focus=review.next_week_focus,
    )
    session.add(db_review)
    session.commit()
    session.refresh(db_review)
    return db_review


@app.get("/finance/dashboard", response_model=FinanceDashboardSummary)
def get_finance_dashboard(month: str | None = None, session: Session = Depends(get_session)) -> FinanceDashboardSummary:
    year, month_number, month_label = parse_dashboard_month(month)
    start_date, end_date = month_bounds(year, month_number)

    accounts = list(session.exec(select(FinancialAccount).where(FinancialAccount.active == True)).all())  # noqa: E712
    debts = list(session.exec(select(Debt).where(Debt.active == True)).all())  # noqa: E712
    transactions = list(session.exec(select(Transaction).where(Transaction.date >= start_date, Transaction.date <= end_date)).all())
    categories = list(session.exec(select(TransactionCategory).where(TransactionCategory.active == True)).all())  # noqa: E712
    budgets = list(session.exec(select(Budget).where(Budget.year == year, Budget.month == month_number)).all())
    bills = list(session.exec(select(Bill).where(Bill.active == True)).all())  # noqa: E712
    goals = list(session.exec(select(SavingsGoal).where(SavingsGoal.active == True)).all())  # noqa: E712

    account_by_id = {account.id: account for account in accounts if account.id is not None}
    total_cash_balance = sum(account.balance for account in accounts)
    total_debt_balance = sum(debt.current_balance for debt in debts)
    net_worth = sum(account.balance for account in accounts if account.include_in_net_worth) - total_debt_balance
    monthly_income = sum(abs(transaction.amount) for transaction in transactions if transaction.transaction_type == "income")
    monthly_expenses = sum(abs(transaction.amount) for transaction in transactions if transaction.transaction_type == "expense")
    actual_by_category: dict[int | None, float] = {}
    for transaction in transactions:
        if transaction.transaction_type == "expense":
            actual_by_category[transaction.category_id] = actual_by_category.get(transaction.category_id, 0) + abs(transaction.amount)

    budget_by_category = {budget.category_id: budget for budget in budgets}
    category_by_id = {category.id: category for category in categories}
    category_ids = set(actual_by_category) | set(budget_by_category)
    category_ids.update(category.id for category in categories if category.category_type == "expense")

    budget_vs_actual = []
    for category_id in category_ids:
        category = category_by_id.get(category_id)
        budget = budget_by_category.get(category_id)
        budgeted_amount = budget.budgeted_amount if budget else (category.monthly_budget_default if category else 0)
        actual_amount = actual_by_category.get(category_id, 0)
        budget_vs_actual.append(
            {
                "category_id": category_id,
                "category_name": category.name if category else "Uncategorized",
                "budgeted_amount": budgeted_amount,
                "actual_amount": actual_amount,
                "remaining_amount": budgeted_amount - actual_amount,
            }
        )

    upcoming_bills = [
        {
            "id": bill.id,
            "name": bill.name,
            "amount": bill.amount,
            "due_date": due_date_for_bill(bill, year, month_number),
            "autopay": bill.autopay,
        }
        for bill in bills
        if bill.id is not None and start_date <= due_date_for_bill(bill, year, month_number) <= end_date
    ]
    upcoming_bills.sort(key=lambda bill: bill["due_date"])

    successful_runs = list(
        session.exec(
            select(FinanceImportRun)
            .where(FinanceImportRun.status.in_(["imported", "imported_with_review"]))
            .order_by(FinanceImportRun.finished_at.desc())
        ).all()
    )

    def latest_import_for(account_name: str) -> datetime | None:
        for run in successful_runs:
            final_account = account_by_id.get(run.final_account_id) if run.final_account_id is not None else None
            if (final_account and final_account.name == account_name) or run.detected_account_name == account_name:
                return run.finished_at
        return None

    imported_transactions = list(session.exec(select(Transaction).where(Transaction.source == "file_import")).all())
    uncategorized_imported_transactions = sum(1 for transaction in imported_transactions if transaction.category_id is None)
    raw_rows_needing_review = session.exec(
        select(ImportedTransactionRaw).where(ImportedTransactionRaw.status == "needs_review")
    ).all()
    statement_rows_needing_review = session.exec(
        select(StatementTransactionRaw).where(StatementTransactionRaw.status == "needs_review")
    ).all()
    failed_imports = len(list(session.exec(select(FinanceImportRun).where(FinanceImportRun.status == "failed")).all()))
    last_amex_statement = session.exec(
        select(FinancialStatement)
        .where(FinancialStatement.institution == "American Express")
        .order_by(FinancialStatement.statement_date.desc(), FinancialStatement.created_at.desc())
    ).first()

    account_spending: dict[tuple[str, str], float] = {}
    category_spending: dict[tuple[str, str], float] = {}
    currency_totals: dict[tuple[str, str], float] = {}
    for transaction in transactions:
        currency = transaction.currency or account_by_id.get(transaction.account_id).currency if transaction.account_id in account_by_id else transaction.currency
        currency = currency or "USD"
        if transaction.transaction_type == "expense":
            account_name = account_by_id.get(transaction.account_id).name if transaction.account_id in account_by_id else "No account"
            category_name = category_by_id.get(transaction.category_id).name if transaction.category_id in category_by_id else "Uncategorized"
            account_spending[(account_name, currency)] = account_spending.get((account_name, currency), 0) + abs(transaction.amount)
            category_spending[(category_name, currency)] = category_spending.get((category_name, currency), 0) + abs(transaction.amount)
            currency_totals[("Expenses", currency)] = currency_totals.get(("Expenses", currency), 0) + abs(transaction.amount)
        if transaction.transaction_type == "income":
            currency_totals[("Income", currency)] = currency_totals.get(("Income", currency), 0) + abs(transaction.amount)

    return FinanceDashboardSummary(
        month=month_label,
        total_cash_balance=total_cash_balance,
        total_debt_balance=total_debt_balance,
        net_worth=net_worth,
        monthly_income=monthly_income,
        monthly_expenses=monthly_expenses,
        monthly_surplus=monthly_income - monthly_expenses,
        budget_vs_actual=sorted(budget_vs_actual, key=lambda row: row["category_name"]),
        upcoming_bills=upcoming_bills,
        savings_goal_progress=[
            {
                "id": goal.id,
                "name": goal.name,
                "target_amount": goal.target_amount,
                "current_amount": goal.current_amount,
                "progress_percent": 0 if goal.target_amount <= 0 else min(100, round((goal.current_amount / goal.target_amount) * 100, 1)),
            }
            for goal in goals
            if goal.id is not None
        ],
        latest_successful_import_date=successful_runs[0].finished_at if successful_runs else None,
        latest_td_chequing_import_date=latest_import_for("TD Chequing"),
        latest_td_infinite_import_date=latest_import_for("TD Infinite Visa"),
        latest_td_usd_visa_import_date=latest_import_for("TD USD Visa"),
        latest_amex_import_date=latest_import_for("American Express"),
        uncategorized_imported_transactions=uncategorized_imported_transactions,
        raw_rows_needing_review=len(raw_rows_needing_review) + len(statement_rows_needing_review),
        failed_imports=failed_imports,
        last_amex_statement_balance=last_amex_statement.new_balance if last_amex_statement else None,
        last_amex_payment_due_date=last_amex_statement.payment_due_date if last_amex_statement else None,
        spending_by_account=[
            {"name": name, "amount": amount, "currency": currency}
            for (name, currency), amount in sorted(account_spending.items())
        ],
        spending_by_category=[
            {"name": name, "amount": amount, "currency": currency}
            for (name, currency), amount in sorted(category_spending.items())
        ],
        totals_by_currency=[
            {"name": name, "amount": amount, "currency": currency}
            for (name, currency), amount in sorted(currency_totals.items())
        ],
    )


@app.get("/finance/import-settings", response_model=FinanceImportSettingsRead)
def read_import_settings(session: Session = Depends(get_session)):
    return get_import_settings(session)


@app.patch("/finance/import-settings", response_model=FinanceImportSettingsRead)
def update_import_settings(settings_update: FinanceImportSettingsUpdate, session: Session = Depends(get_session)):
    settings = get_import_settings(session)
    for field, value in settings_update.model_dump(exclude_unset=True).items():
        setattr(settings, field, value)
    settings.updated_at = utc_now()
    session.add(settings)
    session.commit()
    session.refresh(settings)
    ensure_import_folders(settings.default_watch_folder)
    get_default_source(session, settings)
    return settings


@app.get("/finance/import-sources", response_model=list[FinanceImportSourceRead])
def list_import_sources(session: Session = Depends(get_session)) -> list[FinanceImportSource]:
    get_default_source(session)
    return list(session.exec(select(FinanceImportSource).order_by(FinanceImportSource.name)).all())


@app.post("/finance/import-sources", response_model=FinanceImportSourceRead, status_code=status.HTTP_201_CREATED)
def create_import_source(source: FinanceImportSourceCreate, session: Session = Depends(get_session)) -> FinanceImportSource:
    db_source = FinanceImportSource.model_validate(source)
    session.add(db_source)
    session.commit()
    session.refresh(db_source)
    ensure_import_folders(Path(db_source.watch_folder).expanduser().parent)
    return db_source


@app.patch("/finance/import-sources/{source_id}", response_model=FinanceImportSourceRead)
def update_import_source(source_id: int, source_update: FinanceImportSourceUpdate, session: Session = Depends(get_session)) -> FinanceImportSource:
    db_source = session.get(FinanceImportSource, source_id)
    if db_source is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Import source not found")
    for field, value in source_update.model_dump(exclude_unset=True).items():
        setattr(db_source, field, value)
    db_source.updated_at = utc_now()
    session.add(db_source)
    session.commit()
    session.refresh(db_source)
    return db_source


@app.delete("/finance/import-sources/{source_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_import_source(source_id: int, session: Session = Depends(get_session)) -> Response:
    db_source = session.get(FinanceImportSource, source_id)
    if db_source is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Import source not found")
    session.delete(db_source)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.get("/finance/imports/status", response_model=FinanceImportStatus)
def get_import_status(session: Session = Depends(get_session)) -> FinanceImportStatus:
    return build_import_status(session)


@app.post("/finance/imports/scan-now", response_model=FinanceImportScanResult)
def scan_import_inbox(session: Session = Depends(get_session)) -> FinanceImportScanResult:
    processed, ignored = scan_inbox(session)
    return FinanceImportScanResult(processed=processed, ignored=ignored)


@app.post("/finance/imports/process-file", response_model=FinanceImportRunRead)
def process_import_file(request: FinanceProcessFileRequest, session: Session = Depends(get_session)) -> FinanceImportRun:
    try:
        return process_file(session, request.file_path)
    except (ValueError, RuntimeError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@app.post("/finance/imports/upload", response_model=FinanceImportRunRead)
async def upload_finance_import_file(
    file: UploadFile = File(...),
    account_id: int | None = Form(default=None),
    account_mode: str = Form(default="auto"),
    session: Session = Depends(get_session),
) -> FinanceImportRun:
    filename = Path(file.filename or "finance-import").name
    if Path(filename).suffix.lower() not in SUPPORTED_EXTENSIONS:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Unsupported finance import file type")
    if account_mode not in {"auto", "selected"}:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid account_mode")
    account = None
    if account_id is not None:
        account = session.get(FinancialAccount, account_id)
        if account is None or not account.active:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Selected finance account is inactive or does not exist")
        account_mode = "selected"
    settings = get_import_settings(session)
    folders = ensure_import_folders(settings.default_watch_folder)
    target = unique_destination(folders.inbox, filename)
    try:
        contents = await file.read()
        if not contents:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Uploaded file is empty")
        target.write_bytes(contents)
        run = process_file(session, target, stable_seconds=0, account_hint_id=account.id if account else None, account_mode=account_mode)
        record_audit_log(
            session,
            actor="user",
            module="finance",
            action="upload_finance_import_file",
            object_type="finance_import_run",
            object_id=run.id,
            after={"filename": filename, "selected_account_id": account.id if account else None, "account_mode": account_mode},
        )
        return run
    except HTTPException:
        raise
    except Exception as exc:
        record_system_log(
            session,
            level="error",
            module="finance",
            message="Finance upload import failed",
            details={"filename": filename, "error": str(exc)},
        )
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@app.post("/finance/imports/retry/{run_id}", response_model=FinanceImportRunRead)
def retry_import(run_id: int, session: Session = Depends(get_session)) -> FinanceImportRun:
    try:
        return retry_import_run(session, run_id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@app.post("/finance/imports/cleanup", response_model=FinanceCleanupResult)
def cleanup_finance_imports(session: Session = Depends(get_session)) -> FinanceCleanupResult:
    settings = get_import_settings(session)
    deleted = cleanup_archives(
        settings.default_watch_folder,
        archive_retention_days=settings.archive_retention_days,
        pdf_retention_days=settings.pdf_retention_days,
        duplicate_retention_days=settings.duplicate_file_retention_days,
    )
    record_system_log(
        session,
        level="info",
        module="finance",
        message="Finance import cleanup completed",
        details={"deleted_files": deleted, "base_folder": settings.default_watch_folder},
    )
    return FinanceCleanupResult(deleted_files=deleted, message=f"Deleted {deleted} archived import files.")


@app.post("/finance/imports/open-inbox", response_model=FinanceOpenInboxResult)
def open_finance_inbox(session: Session = Depends(get_session)) -> FinanceOpenInboxResult:
    settings = get_import_settings(session)
    folders = ensure_import_folders(settings.default_watch_folder)
    if is_production():
        return FinanceOpenInboxResult(
            path=str(folders.inbox),
            opened=False,
            error="Open Finance Inbox is local-only. Upload finance files through the app in production.",
        )
    try:
        subprocess.run(["open", str(folders.inbox)], check=True, capture_output=True)
    except Exception as exc:
        return FinanceOpenInboxResult(path=str(folders.inbox), opened=False, error=str(exc))
    return FinanceOpenInboxResult(path=str(folders.inbox), opened=True)


@app.post("/finance/demo-data/review-rows", response_model=FinanceImportRunRead)
def seed_finance_demo_review_rows(session: Session = Depends(get_session)) -> FinanceImportRun:
    if app_env() != "local":
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Finance demo review rows can only be seeded in local mode.")
    return seed_demo_finance_review_data(session)


@app.get("/finance/import-runs", response_model=list[FinanceImportRunRead])
def list_import_runs(session: Session = Depends(get_session)) -> list[FinanceImportRun]:
    return list(session.exec(select(FinanceImportRun).order_by(FinanceImportRun.started_at.desc())).all())


@app.get("/finance/import-runs/{run_id}", response_model=FinanceImportRunRead)
def get_import_run(run_id: int, session: Session = Depends(get_session)) -> FinanceImportRun:
    run = session.get(FinanceImportRun, run_id)
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Import run not found")
    return run


@app.post("/finance/import-runs/{run_id}/map-account", response_model=FinanceImportRunRead)
def map_import_run_account(run_id: int, request: FinanceMapImportRunRequest, session: Session = Depends(get_session)) -> FinanceImportRun:
    try:
        return resolve_import_run_account(session, run_id, final_account_id=request.account_id, confirm_mismatch=True)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@app.patch("/finance/import-runs/{run_id}/account", response_model=FinanceImportRunRead)
def update_import_run_account(run_id: int, request: FinanceResolveImportRunAccountRequest, session: Session = Depends(get_session)) -> FinanceImportRun:
    try:
        return resolve_import_run_account(
            session,
            run_id,
            final_account_id=request.final_account_id,
            confirm_mismatch=request.confirm_mismatch,
        )
    except ValueError as exc:
        status_code = status.HTTP_404_NOT_FOUND if "not found" in str(exc).lower() else status.HTTP_400_BAD_REQUEST
        raise HTTPException(status_code=status_code, detail=str(exc)) from exc


@app.post("/finance/import-runs/{run_id}/confirm-account", response_model=FinanceImportRunRead)
def confirm_import_run_account(run_id: int, session: Session = Depends(get_session)) -> FinanceImportRun:
    run = session.get(FinanceImportRun, run_id)
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Import run not found")
    account_id = run.final_account_id or run.selected_account_id or run.detected_account_id
    if account_id is None:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No account is available to confirm")
    try:
        return resolve_import_run_account(session, run_id, final_account_id=account_id, confirm_mismatch=True)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@app.get("/finance/import-runs/{run_id}/raw-transactions")
def get_import_run_raw_transactions(run_id: int, session: Session = Depends(get_session)) -> dict[str, list]:
    run = session.get(FinanceImportRun, run_id)
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Import run not found")
    return {
        "raw_transactions": list(session.exec(select(ImportedTransactionRaw).where(ImportedTransactionRaw.import_run_id == run_id)).all()),
        "statement_transactions": list(session.exec(select(StatementTransactionRaw).where(StatementTransactionRaw.import_run_id == run_id)).all()),
    }


@app.get("/finance/imports/review")
def list_import_review_rows(session: Session = Depends(get_session)) -> dict[str, list]:
    return {
        "raw_transactions": list(
            session.exec(
                select(ImportedTransactionRaw)
                .where(ImportedTransactionRaw.status == "needs_review")
                .order_by(ImportedTransactionRaw.created_at.desc())
            ).all()
        ),
        "statement_transactions": list(
            session.exec(
                select(StatementTransactionRaw)
                .where(StatementTransactionRaw.status == "needs_review")
                .order_by(StatementTransactionRaw.created_at.desc())
            ).all()
        ),
    }


def finance_bulk_summary(affected_ids: list[int], failed: list[BulkActionFailure]) -> BulkActionSummary:
    return BulkActionSummary(resolved=len(affected_ids), affected_ids=affected_ids, failed=failed)


def record_finance_import_row_bulk_audit(
    session: Session,
    *,
    action: str,
    row_type: str,
    requested_ids: list[int],
    affected_ids: list[int],
    failed: list[BulkActionFailure],
) -> None:
    record_audit_log(
        session,
        actor="user",
        module="finance",
        action=f"bulk_{action}_{row_type}_import_rows",
        object_type=row_type,
        after={
            "requested_ids": requested_ids,
            "affected_ids": affected_ids,
            "failed": [failure.model_dump() for failure in failed],
        },
    )


@app.post("/finance/imports/raw/bulk/approve", response_model=BulkActionSummary)
def bulk_approve_import_raw_summary(payload: FinanceImportRowBulkActionRequest, session: Session = Depends(get_session)) -> BulkActionSummary:
    affected_ids: list[int] = []
    failed: list[BulkActionFailure] = []
    for raw_id in payload.item_ids:
        raw = session.get(ImportedTransactionRaw, raw_id)
        if raw is None:
            failed.append(BulkActionFailure(item_id=raw_id, reason="Raw transaction not found"))
            continue
        if raw.status == "imported" and raw.transaction_id is not None:
            affected_ids.append(raw_id)
            continue
        if payload.category_id is not None:
            raw.suggested_category_id = payload.category_id
        if payload.transaction_type is not None:
            raw.parsed_transaction_type = payload.transaction_type
        if payload.category_id is not None or payload.transaction_type is not None:
            raw.updated_at = utc_now()
            session.add(raw)
            session.commit()
        try:
            transaction = approve_raw_transaction(session, raw_id)
            if transaction.id is not None:
                affected_ids.append(raw_id)
        except ValueError as exc:
            failed.append(BulkActionFailure(item_id=raw_id, reason=str(exc)))
    record_finance_import_row_bulk_audit(session, action="approve", row_type="imported_transaction_raw", requested_ids=payload.item_ids, affected_ids=affected_ids, failed=failed)
    return finance_bulk_summary(affected_ids, failed)


@app.post("/finance/imports/raw/bulk/exclude", response_model=BulkActionSummary)
def bulk_exclude_import_raw_summary(payload: FinanceImportRowBulkActionRequest, session: Session = Depends(get_session)) -> BulkActionSummary:
    affected_ids: list[int] = []
    failed: list[BulkActionFailure] = []
    for raw_id in payload.item_ids:
        raw = session.get(ImportedTransactionRaw, raw_id)
        if raw is None:
            failed.append(BulkActionFailure(item_id=raw_id, reason="Raw transaction not found"))
            continue
        if raw.status == "excluded":
            affected_ids.append(raw_id)
            continue
        try:
            updated = exclude_raw_transaction(session, raw_id)
            if updated.id is not None:
                affected_ids.append(updated.id)
        except ValueError as exc:
            failed.append(BulkActionFailure(item_id=raw_id, reason=str(exc)))
    record_finance_import_row_bulk_audit(session, action="exclude", row_type="imported_transaction_raw", requested_ids=payload.item_ids, affected_ids=affected_ids, failed=failed)
    return finance_bulk_summary(affected_ids, failed)


@app.patch("/finance/imports/raw/{raw_id}", response_model=ImportedTransactionRawRead)
def update_import_raw(raw_id: int, raw_update: ImportedTransactionRawUpdate, session: Session = Depends(get_session)) -> ImportedTransactionRaw:
    raw = session.get(ImportedTransactionRaw, raw_id)
    if raw is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Raw transaction not found")
    for field, value in raw_update.model_dump(exclude_unset=True).items():
        setattr(raw, field, value)
    raw.updated_at = utc_now()
    session.add(raw)
    session.commit()
    session.refresh(raw)
    return raw


@app.post("/finance/imports/raw/{raw_id}/approve", response_model=TransactionRead)
def approve_import_raw(raw_id: int, session: Session = Depends(get_session)) -> Transaction:
    try:
        return approve_raw_transaction(session, raw_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@app.post("/finance/imports/raw/{raw_id}/exclude", response_model=ImportedTransactionRawRead)
def exclude_import_raw(raw_id: int, session: Session = Depends(get_session)) -> ImportedTransactionRaw:
    try:
        return exclude_raw_transaction(session, raw_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@app.post("/finance/imports/raw/bulk-approve", response_model=list[TransactionRead])
def bulk_approve_import_raw(request: RawBulkActionRequest, session: Session = Depends(get_session)) -> list[Transaction]:
    transactions: list[Transaction] = []
    for raw_id in request.raw_ids:
        raw = session.get(ImportedTransactionRaw, raw_id)
        if raw and request.category_id is not None:
            raw.suggested_category_id = request.category_id
            raw.updated_at = utc_now()
            session.add(raw)
            session.commit()
        if raw and request.transaction_type is not None:
            raw.parsed_transaction_type = request.transaction_type
            raw.updated_at = utc_now()
            session.add(raw)
            session.commit()
        try:
            transactions.append(approve_raw_transaction(session, raw_id))
        except ValueError:
            continue
    return transactions


@app.post("/finance/imports/raw/bulk-exclude", response_model=list[ImportedTransactionRawRead])
def bulk_exclude_import_raw(request: RawBulkActionRequest, session: Session = Depends(get_session)) -> list[ImportedTransactionRaw]:
    rows: list[ImportedTransactionRaw] = []
    for raw_id in request.raw_ids:
        try:
            rows.append(exclude_raw_transaction(session, raw_id))
        except ValueError:
            continue
    return rows


@app.get("/finance/statements", response_model=list[FinancialStatementRead])
def list_statements(session: Session = Depends(get_session)) -> list[FinancialStatement]:
    return list(session.exec(select(FinancialStatement).order_by(FinancialStatement.created_at.desc())).all())


@app.get("/finance/statements/{statement_id}", response_model=FinancialStatementRead)
def get_statement(statement_id: int, session: Session = Depends(get_session)) -> FinancialStatement:
    statement = session.get(FinancialStatement, statement_id)
    if statement is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Statement not found")
    return statement


@app.get("/finance/statements/{statement_id}/transactions", response_model=list[StatementTransactionRawRead])
def get_statement_transactions(statement_id: int, session: Session = Depends(get_session)) -> list[StatementTransactionRaw]:
    return list(session.exec(select(StatementTransactionRaw).where(StatementTransactionRaw.statement_id == statement_id)).all())


@app.post("/finance/statements/raw-transactions/bulk/approve", response_model=BulkActionSummary)
def bulk_approve_statement_raw_summary(payload: FinanceImportRowBulkActionRequest, session: Session = Depends(get_session)) -> BulkActionSummary:
    affected_ids: list[int] = []
    failed: list[BulkActionFailure] = []
    for raw_id in payload.item_ids:
        raw = session.get(StatementTransactionRaw, raw_id)
        if raw is None:
            failed.append(BulkActionFailure(item_id=raw_id, reason="Statement row not found"))
            continue
        if raw.status == "imported" and raw.transaction_id is not None:
            affected_ids.append(raw_id)
            continue
        try:
            transaction = approve_statement_row(session, raw_id)
            if transaction.id is not None:
                affected_ids.append(raw_id)
        except ValueError as exc:
            failed.append(BulkActionFailure(item_id=raw_id, reason=str(exc)))
    record_finance_import_row_bulk_audit(session, action="approve", row_type="statement_transaction_raw", requested_ids=payload.item_ids, affected_ids=affected_ids, failed=failed)
    return finance_bulk_summary(affected_ids, failed)


@app.post("/finance/statements/raw-transactions/bulk/exclude", response_model=BulkActionSummary)
def bulk_exclude_statement_raw_summary(payload: FinanceImportRowBulkActionRequest, session: Session = Depends(get_session)) -> BulkActionSummary:
    affected_ids: list[int] = []
    failed: list[BulkActionFailure] = []
    for raw_id in payload.item_ids:
        raw = session.get(StatementTransactionRaw, raw_id)
        if raw is None:
            failed.append(BulkActionFailure(item_id=raw_id, reason="Statement row not found"))
            continue
        if raw.status == "excluded":
            affected_ids.append(raw_id)
            continue
        try:
            updated = exclude_statement_row(session, raw_id)
            if updated.id is not None:
                affected_ids.append(updated.id)
        except ValueError as exc:
            failed.append(BulkActionFailure(item_id=raw_id, reason=str(exc)))
    record_finance_import_row_bulk_audit(session, action="exclude", row_type="statement_transaction_raw", requested_ids=payload.item_ids, affected_ids=affected_ids, failed=failed)
    return finance_bulk_summary(affected_ids, failed)


@app.patch("/finance/statements/raw-transactions/{raw_id}", response_model=StatementTransactionRawRead)
def update_statement_raw(raw_id: int, raw_update: StatementTransactionRawUpdate, session: Session = Depends(get_session)) -> StatementTransactionRaw:
    raw = session.get(StatementTransactionRaw, raw_id)
    if raw is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Statement row not found")
    for field, value in raw_update.model_dump(exclude_unset=True).items():
        setattr(raw, field, value)
    raw.updated_at = utc_now()
    session.add(raw)
    session.commit()
    session.refresh(raw)
    return raw


@app.post("/finance/statements/raw-transactions/{raw_id}/approve", response_model=TransactionRead)
def approve_statement_raw(raw_id: int, session: Session = Depends(get_session)) -> Transaction:
    try:
        return approve_statement_row(session, raw_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@app.post("/finance/statements/raw-transactions/{raw_id}/exclude", response_model=StatementTransactionRawRead)
def exclude_statement_raw(raw_id: int, session: Session = Depends(get_session)) -> StatementTransactionRaw:
    try:
        return exclude_statement_row(session, raw_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@app.post("/finance/statements/{statement_id}/approve", response_model=list[TransactionRead])
def approve_financial_statement(statement_id: int, session: Session = Depends(get_session)) -> list[Transaction]:
    try:
        return approve_statement(session, statement_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@app.post("/finance/statements/{statement_id}/reject", response_model=FinancialStatementRead)
def reject_financial_statement(statement_id: int, session: Session = Depends(get_session)) -> FinancialStatement:
    try:
        return reject_statement(session, statement_id)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@app.get("/finance/import-rules", response_model=list[TransactionImportRuleRead])
def list_import_rules(session: Session = Depends(get_session)) -> list[TransactionImportRule]:
    return list(session.exec(select(TransactionImportRule).order_by(TransactionImportRule.name)).all())


@app.post("/finance/import-rules", response_model=TransactionImportRuleRead, status_code=status.HTTP_201_CREATED)
def create_import_rule(rule: TransactionImportRuleCreate, session: Session = Depends(get_session)) -> TransactionImportRule:
    db_rule = TransactionImportRule.model_validate(rule)
    session.add(db_rule)
    session.commit()
    session.refresh(db_rule)
    return db_rule


@app.patch("/finance/import-rules/{rule_id}", response_model=TransactionImportRuleRead)
def update_import_rule(rule_id: int, rule_update: TransactionImportRuleUpdate, session: Session = Depends(get_session)) -> TransactionImportRule:
    db_rule = session.get(TransactionImportRule, rule_id)
    if db_rule is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Import rule not found")
    for field, value in rule_update.model_dump(exclude_unset=True).items():
        setattr(db_rule, field, value)
    db_rule.updated_at = utc_now()
    session.add(db_rule)
    session.commit()
    session.refresh(db_rule)
    return db_rule


@app.post("/finance/import-rules/{rule_id}/apply")
def apply_import_rule_retroactively(rule_id: int, session: Session = Depends(get_session)) -> dict[str, int]:
    rule = session.get(TransactionImportRule, rule_id)
    if rule is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Import rule not found")

    def matches(merchant: str | None, description: str | None, amount: float | None, account_id: int | None) -> bool:
        merchant_text = (merchant or "").lower()
        description_text = (description or "").lower()
        if rule.account_id is not None and rule.account_id != account_id:
            return False
        if rule.amount_min is not None and (amount is None or amount < rule.amount_min):
            return False
        if rule.amount_max is not None and (amount is None or amount > rule.amount_max):
            return False
        if rule.merchant_contains and rule.merchant_contains.lower() not in merchant_text:
            return False
        if rule.description_contains and rule.description_contains.lower() not in description_text:
            return False
        return True

    updated_transactions = 0
    transactions_to_update = session.exec(
        select(Transaction).where(Transaction.source == "file_import", Transaction.category_id == None)  # noqa: E711
    ).all()
    for transaction in transactions_to_update:
        if matches(transaction.merchant, transaction.description, transaction.amount, transaction.account_id):
            if rule.category_id is not None:
                transaction.category_id = rule.category_id
            if rule.transaction_type:
                transaction.transaction_type = rule.transaction_type
            transaction.updated_at = utc_now()
            session.add(transaction)
            updated_transactions += 1

    updated_raw_rows = 0
    raw_rows = session.exec(select(ImportedTransactionRaw).where(ImportedTransactionRaw.status == "needs_review")).all()
    for raw in raw_rows:
        if matches(raw.parsed_merchant, raw.parsed_description, raw.parsed_amount, raw.account_id):
            if rule.category_id is not None:
                raw.suggested_category_id = rule.category_id
            if rule.transaction_type:
                raw.parsed_transaction_type = rule.transaction_type
            raw.updated_at = utc_now()
            session.add(raw)
            updated_raw_rows += 1

    session.commit()
    record_audit_log(
        session,
        actor="user",
        module="finance",
        action="apply_import_rule",
        object_type="transaction_import_rule",
        object_id=rule.id,
        after={"updated_transactions": updated_transactions, "updated_raw_rows": updated_raw_rows},
    )
    return {"updated_transactions": updated_transactions, "updated_raw_rows": updated_raw_rows}


@app.post("/finance/import-rules/{rule_id}/apply-retroactively")
def apply_import_rule_retroactively_alias(rule_id: int, session: Session = Depends(get_session)) -> dict[str, int]:
    return apply_import_rule_retroactively(rule_id, session)


@app.delete("/finance/import-rules/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_import_rule(rule_id: int, session: Session = Depends(get_session)) -> Response:
    db_rule = session.get(TransactionImportRule, rule_id)
    if db_rule is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Import rule not found")
    session.delete(db_rule)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.get("/finance/account-aliases", response_model=list[AccountImportAliasRead])
def list_account_aliases(session: Session = Depends(get_session)) -> list[AccountImportAlias]:
    return list(session.exec(select(AccountImportAlias).order_by(AccountImportAlias.priority, AccountImportAlias.alias_value)).all())


@app.post("/finance/account-aliases", response_model=AccountImportAliasRead, status_code=status.HTTP_201_CREATED)
def create_account_alias(alias: AccountImportAliasCreate, session: Session = Depends(get_session)) -> AccountImportAlias:
    db_alias = AccountImportAlias.model_validate(alias)
    session.add(db_alias)
    session.commit()
    session.refresh(db_alias)
    return db_alias


@app.patch("/finance/account-aliases/{alias_id}", response_model=AccountImportAliasRead)
def update_account_alias(alias_id: int, alias_update: AccountImportAliasUpdate, session: Session = Depends(get_session)) -> AccountImportAlias:
    db_alias = session.get(AccountImportAlias, alias_id)
    if db_alias is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account alias not found")
    for field, value in alias_update.model_dump(exclude_unset=True).items():
        setattr(db_alias, field, value)
    db_alias.updated_at = utc_now()
    session.add(db_alias)
    session.commit()
    session.refresh(db_alias)
    return db_alias


@app.delete("/finance/account-aliases/{alias_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_account_alias(alias_id: int, session: Session = Depends(get_session)) -> Response:
    db_alias = session.get(AccountImportAlias, alias_id)
    if db_alias is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Account alias not found")
    session.delete(db_alias)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.get("/finance/accounts", response_model=list[FinancialAccountRead])
def list_financial_accounts(session: Session = Depends(get_session)) -> list[FinancialAccount]:
    return list(session.exec(select(FinancialAccount).order_by(FinancialAccount.name)).all())


@app.get("/finance/accounts/{account_id}", response_model=FinancialAccountRead)
def get_financial_account(account_id: int, session: Session = Depends(get_session)) -> FinancialAccount:
    db_account = session.get(FinancialAccount, account_id)
    if db_account is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Financial account not found")
    return db_account


@app.post("/finance/accounts", response_model=FinancialAccountRead, status_code=status.HTTP_201_CREATED)
def create_financial_account(account: FinancialAccountCreate, session: Session = Depends(get_session)) -> FinancialAccount:
    db_account = FinancialAccount.model_validate(account)
    session.add(db_account)
    session.commit()
    session.refresh(db_account)
    record_audit_log(session, actor="user", module="finance", action="create_account", object_type="financial_account", object_id=db_account.id, after=db_account.model_dump())
    return db_account


@app.patch("/finance/accounts/{account_id}", response_model=FinancialAccountRead)
def update_financial_account(account_id: int, account_update: FinancialAccountUpdate, session: Session = Depends(get_session)) -> FinancialAccount:
    db_account = session.get(FinancialAccount, account_id)
    if db_account is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Financial account not found")
    before = db_account.model_dump()
    for field, value in account_update.model_dump(exclude_unset=True).items():
        setattr(db_account, field, value)
    db_account.updated_at = utc_now()
    session.add(db_account)
    session.commit()
    session.refresh(db_account)
    record_audit_log(session, actor="user", module="finance", action="update_account", object_type="financial_account", object_id=db_account.id, before=before, after=db_account.model_dump())
    return db_account


@app.delete("/finance/accounts/{account_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_financial_account(account_id: int, session: Session = Depends(get_session)) -> Response:
    db_account = session.get(FinancialAccount, account_id)
    if db_account is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Financial account not found")
    session.delete(db_account)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.get("/finance/categories", response_model=list[TransactionCategoryRead])
def list_transaction_categories(session: Session = Depends(get_session)) -> list[TransactionCategory]:
    return list(session.exec(select(TransactionCategory).order_by(TransactionCategory.category_type, TransactionCategory.name)).all())


@app.post("/finance/categories", response_model=TransactionCategoryRead, status_code=status.HTTP_201_CREATED)
def create_transaction_category(category: TransactionCategoryCreate, session: Session = Depends(get_session)) -> TransactionCategory:
    db_category = TransactionCategory.model_validate(category)
    session.add(db_category)
    session.commit()
    session.refresh(db_category)
    return db_category


@app.patch("/finance/categories/{category_id}", response_model=TransactionCategoryRead)
def update_transaction_category(category_id: int, category_update: TransactionCategoryUpdate, session: Session = Depends(get_session)) -> TransactionCategory:
    db_category = session.get(TransactionCategory, category_id)
    if db_category is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Transaction category not found")
    for field, value in category_update.model_dump(exclude_unset=True).items():
        setattr(db_category, field, value)
    session.add(db_category)
    session.commit()
    session.refresh(db_category)
    return db_category


@app.delete("/finance/categories/{category_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_transaction_category(category_id: int, session: Session = Depends(get_session)) -> Response:
    db_category = session.get(TransactionCategory, category_id)
    if db_category is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Transaction category not found")
    session.delete(db_category)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.get("/finance/transactions", response_model=list[TransactionRead])
def list_transactions(session: Session = Depends(get_session)) -> list[Transaction]:
    return list(session.exec(select(Transaction).order_by(Transaction.date.desc(), Transaction.created_at.desc())).all())


@app.get("/finance/transactions/{transaction_id}", response_model=TransactionRead)
def get_transaction(transaction_id: int, session: Session = Depends(get_session)) -> Transaction:
    db_transaction = session.get(Transaction, transaction_id)
    if db_transaction is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Transaction not found")
    return db_transaction


@app.post("/finance/transactions", response_model=TransactionRead, status_code=status.HTTP_201_CREATED)
def create_transaction(transaction: TransactionCreate, session: Session = Depends(get_session)) -> Transaction:
    db_transaction = Transaction.model_validate(transaction)
    session.add(db_transaction)
    session.commit()
    session.refresh(db_transaction)
    record_audit_log(session, actor="user", module="finance", action="create_transaction", object_type="transaction", object_id=db_transaction.id, after=db_transaction.model_dump())
    return db_transaction


@app.patch("/finance/transactions/{transaction_id}", response_model=TransactionRead)
def update_transaction(transaction_id: int, transaction_update: TransactionUpdate, session: Session = Depends(get_session)) -> Transaction:
    db_transaction = session.get(Transaction, transaction_id)
    if db_transaction is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Transaction not found")
    before = db_transaction.model_dump()
    for field, value in transaction_update.model_dump(exclude_unset=True).items():
        setattr(db_transaction, field, value)
    db_transaction.updated_at = utc_now()
    session.add(db_transaction)
    session.commit()
    session.refresh(db_transaction)
    record_audit_log(session, actor="user", module="finance", action="update_transaction", object_type="transaction", object_id=db_transaction.id, before=before, after=db_transaction.model_dump())
    return db_transaction


@app.post("/finance/transactions/{transaction_id}/mark-reviewed", response_model=TransactionRead)
def mark_transaction_reviewed(transaction_id: int, session: Session = Depends(get_session)) -> Transaction:
    db_transaction = session.get(Transaction, transaction_id)
    if db_transaction is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Transaction not found")
    before = db_transaction.model_dump()
    db_transaction.reviewed = True
    db_transaction.updated_at = utc_now()
    session.add(db_transaction)
    session.commit()
    session.refresh(db_transaction)
    record_audit_log(session, actor="user", module="finance", action="mark_transaction_reviewed", object_type="transaction", object_id=db_transaction.id, before=before, after=db_transaction.model_dump())
    return db_transaction


@app.delete("/finance/transactions/{transaction_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_transaction(transaction_id: int, session: Session = Depends(get_session)) -> Response:
    db_transaction = session.get(Transaction, transaction_id)
    if db_transaction is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Transaction not found")
    session.delete(db_transaction)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.get("/finance/budgets", response_model=list[BudgetRead])
def list_budgets(session: Session = Depends(get_session)) -> list[Budget]:
    return list(session.exec(select(Budget).order_by(Budget.year.desc(), Budget.month.desc())).all())


@app.post("/finance/budgets", response_model=BudgetRead, status_code=status.HTTP_201_CREATED)
def create_budget(budget: BudgetCreate, session: Session = Depends(get_session)) -> Budget:
    db_budget = Budget.model_validate(budget)
    session.add(db_budget)
    session.commit()
    session.refresh(db_budget)
    return db_budget


@app.patch("/finance/budgets/{budget_id}", response_model=BudgetRead)
def update_budget(budget_id: int, budget_update: BudgetUpdate, session: Session = Depends(get_session)) -> Budget:
    db_budget = session.get(Budget, budget_id)
    if db_budget is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Budget not found")
    for field, value in budget_update.model_dump(exclude_unset=True).items():
        setattr(db_budget, field, value)
    session.add(db_budget)
    session.commit()
    session.refresh(db_budget)
    return db_budget


@app.delete("/finance/budgets/{budget_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_budget(budget_id: int, session: Session = Depends(get_session)) -> Response:
    db_budget = session.get(Budget, budget_id)
    if db_budget is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Budget not found")
    session.delete(db_budget)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.get("/finance/bills", response_model=list[BillRead])
def list_bills(session: Session = Depends(get_session)) -> list[Bill]:
    return list(session.exec(select(Bill).order_by(Bill.due_day, Bill.name)).all())


@app.post("/finance/bills", response_model=BillRead, status_code=status.HTTP_201_CREATED)
def create_bill(bill: BillCreate, session: Session = Depends(get_session)) -> Bill:
    db_bill = Bill.model_validate(bill)
    session.add(db_bill)
    session.commit()
    session.refresh(db_bill)
    create_bill_reminders(session, db_bill)
    return db_bill


@app.patch("/finance/bills/{bill_id}", response_model=BillRead)
def update_bill(bill_id: int, bill_update: BillUpdate, session: Session = Depends(get_session)) -> Bill:
    db_bill = session.get(Bill, bill_id)
    if db_bill is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bill not found")
    for field, value in bill_update.model_dump(exclude_unset=True).items():
        setattr(db_bill, field, value)
    session.add(db_bill)
    session.commit()
    session.refresh(db_bill)
    if db_bill.active:
        create_bill_reminders(session, db_bill)
    else:
        dismiss_reminders_for_object(session, source_module="finance", source_object_type="Bill", source_object_id=db_bill.id or 0)
    return db_bill


@app.delete("/finance/bills/{bill_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_bill(bill_id: int, session: Session = Depends(get_session)) -> Response:
    db_bill = session.get(Bill, bill_id)
    if db_bill is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bill not found")
    dismiss_reminders_for_object(session, source_module="finance", source_object_type="Bill", source_object_id=db_bill.id or 0)
    session.delete(db_bill)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.get("/finance/debts", response_model=list[DebtRead])
def list_debts(session: Session = Depends(get_session)) -> list[Debt]:
    return list(session.exec(select(Debt).order_by(Debt.priority, Debt.name)).all())


@app.post("/finance/debts", response_model=DebtRead, status_code=status.HTTP_201_CREATED)
def create_debt(debt: DebtCreate, session: Session = Depends(get_session)) -> Debt:
    db_debt = Debt.model_validate(debt)
    session.add(db_debt)
    session.commit()
    session.refresh(db_debt)
    return db_debt


@app.patch("/finance/debts/{debt_id}", response_model=DebtRead)
def update_debt(debt_id: int, debt_update: DebtUpdate, session: Session = Depends(get_session)) -> Debt:
    db_debt = session.get(Debt, debt_id)
    if db_debt is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Debt not found")
    for field, value in debt_update.model_dump(exclude_unset=True).items():
        setattr(db_debt, field, value)
    session.add(db_debt)
    session.commit()
    session.refresh(db_debt)
    return db_debt


@app.delete("/finance/debts/{debt_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_debt(debt_id: int, session: Session = Depends(get_session)) -> Response:
    db_debt = session.get(Debt, debt_id)
    if db_debt is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Debt not found")
    session.delete(db_debt)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@app.get("/finance/goals", response_model=list[SavingsGoalRead])
def list_savings_goals(session: Session = Depends(get_session)) -> list[SavingsGoal]:
    return list(session.exec(select(SavingsGoal).order_by(SavingsGoal.priority, SavingsGoal.name)).all())


@app.post("/finance/goals", response_model=SavingsGoalRead, status_code=status.HTTP_201_CREATED)
def create_savings_goal(goal: SavingsGoalCreate, session: Session = Depends(get_session)) -> SavingsGoal:
    db_goal = SavingsGoal.model_validate(goal)
    session.add(db_goal)
    session.commit()
    session.refresh(db_goal)
    return db_goal


@app.patch("/finance/goals/{goal_id}", response_model=SavingsGoalRead)
def update_savings_goal(goal_id: int, goal_update: SavingsGoalUpdate, session: Session = Depends(get_session)) -> SavingsGoal:
    db_goal = session.get(SavingsGoal, goal_id)
    if db_goal is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Savings goal not found")
    for field, value in goal_update.model_dump(exclude_unset=True).items():
        setattr(db_goal, field, value)
    session.add(db_goal)
    session.commit()
    session.refresh(db_goal)
    return db_goal


@app.delete("/finance/goals/{goal_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_savings_goal(goal_id: int, session: Session = Depends(get_session)) -> Response:
    db_goal = session.get(SavingsGoal, goal_id)
    if db_goal is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Savings goal not found")
    session.delete(db_goal)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
