from __future__ import annotations

from sqlmodel import Session, select

from ..config import is_production
from ..core.audit_log import record_audit_log
from ..core.feature_flags import is_feature_enabled
from ..models import CommandRegistryItem, CommandRegistryItemCreate, CommandRegistryItemRead, utc_now


DEFAULT_COMMANDS: list[CommandRegistryItemCreate] = [
    CommandRegistryItemCreate(command_key="open.today", title="Open Today", description="Go to the Today dashboard.", category="Navigation"),
    CommandRegistryItemCreate(command_key="open.weekly_review", title="Open Weekly Review", description="Go to Weekly Review.", category="Navigation"),
    CommandRegistryItemCreate(command_key="open.planner", title="Open Planner", description="Go to Planner.", category="Navigation"),
    CommandRegistryItemCreate(command_key="open.insights", title="Open Insights", description="Go to Insights.", category="Navigation", required_feature_flag="insights_enabled"),
    CommandRegistryItemCreate(command_key="open.review_queue", title="Open Review Queue", description="Open review items in System.", category="Navigation"),
    CommandRegistryItemCreate(command_key="open.system", title="Open System Page", description="Go to System.", category="Navigation"),
    CommandRegistryItemCreate(command_key="review.show_critical", title="Show Critical Review Items", description="Open Review Queue filtered to critical items.", category="Review"),
    CommandRegistryItemCreate(command_key="review.summary", title="Run Review Summary", description="Calculate the current Review Queue summary.", category="Review"),
    CommandRegistryItemCreate(command_key="action.add", title="Add Action Item", description="Create a suggested Action Item.", category="Review", requires_confirmation=True),
    CommandRegistryItemCreate(command_key="schedule_request.add", title="Add Schedule Request", description="Ask Planner for time.", category="Planner", requires_confirmation=True),
    CommandRegistryItemCreate(command_key="planner.find_slot_for", title="Find Planner Slot", description="Find an open planner slot for a named request without placing it.", category="Planner"),
    CommandRegistryItemCreate(command_key="planner.move_blocks_to_window", title="Move Blocks to Time Window", description="Move matching Planner blocks to morning, afternoon, evening, or night.", category="Planner", requires_confirmation=True),
    CommandRegistryItemCreate(command_key="reminder.add", title="Add Reminder", description="Create an in-app reminder.", category="Review", requires_confirmation=True, required_feature_flag="reminders_enabled"),
    CommandRegistryItemCreate(command_key="insights.run", title="Run Insights", description="Run all deterministic insight rules.", category="Review", requires_confirmation=True, required_feature_flag="insights_enabled"),
    CommandRegistryItemCreate(command_key="insights.run_weekly", title="Run Weekly Insights", description="Run insight rules for the current week.", category="Review", requires_confirmation=True, required_feature_flag="insights_enabled"),
    CommandRegistryItemCreate(command_key="scheduling.process_pending", title="Process Pending Schedule Requests", description="Let Planner process pending requests.", category="Planner", requires_confirmation=True),
    CommandRegistryItemCreate(command_key="scheduling.detect_conflicts", title="Detect Schedule Conflicts", description="Run deterministic schedule conflict checks.", category="Planner", requires_confirmation=True),
    CommandRegistryItemCreate(command_key="calendar.sync", title="Sync Google Calendar", description="Push selected TimeBlocks to Google Calendar.", category="Calendar", requires_confirmation=True, required_feature_flag="google_calendar_sync_enabled"),
    CommandRegistryItemCreate(command_key="calendar.import_busy", title="Import Google Busy Events", description="Read Google busy events for conflict detection.", category="Calendar", requires_confirmation=True, required_feature_flag="google_busy_import_enabled"),
    CommandRegistryItemCreate(command_key="garmin.sync", title="Run Garmin Sync", description="Sync all enabled Garmin categories.", category="Garmin", requires_confirmation=True, required_feature_flag="garmin_connect_import_enabled"),
    CommandRegistryItemCreate(command_key="finance.open_inbox", title="Open Finance Inbox", description="Open the local finance inbox folder.", category="Finance", required_feature_flag="finance_imports_enabled"),
    CommandRegistryItemCreate(command_key="finance.scan", title="Scan Finance Imports", description="Scan the local finance inbox.", category="Finance", requires_confirmation=True, required_feature_flag="finance_imports_enabled"),
    CommandRegistryItemCreate(command_key="finance.review_summary_for_account", title="Open Account Review", description="Open Finance review filtered to an account by name.", category="Finance", required_feature_flag="finance_enabled"),
    CommandRegistryItemCreate(command_key="meals.generate_grocery_list", title="Generate Grocery List", description="Generate a grocery list from a meal plan.", category="Meals", requires_confirmation=True, required_feature_flag="meals_enabled"),
    CommandRegistryItemCreate(command_key="meals.generate_plan", title="Generate Meal Plan", description="Generate a simple meal plan.", category="Meals", requires_confirmation=True, required_feature_flag="meal_plan_generation_enabled"),
    CommandRegistryItemCreate(command_key="meals.plan_by_name", title="Use Meal Plan by Name", description="Resolve a meal plan by name and prepare the next meal-planning action.", category="Meals", requires_confirmation=True, required_feature_flag="meals_enabled"),
    CommandRegistryItemCreate(command_key="meals.schedule_shopping", title="Schedule Grocery Shopping", description="Create a shopping ScheduleRequest.", category="Meals", requires_confirmation=True, required_feature_flag="meals_enabled"),
    CommandRegistryItemCreate(command_key="meals.schedule_prep", title="Schedule Meal Prep", description="Create a meal prep ScheduleRequest.", category="Meals", requires_confirmation=True, required_feature_flag="meals_enabled"),
    CommandRegistryItemCreate(command_key="housework.generate_week", title="Generate Housework Week", description="Create housework schedule requests for the week.", category="Housework", requires_confirmation=True, required_feature_flag="housework_enabled"),
    CommandRegistryItemCreate(command_key="housework.add_job", title="Add Housework Job", description="Create a manual housework job.", category="Housework", requires_confirmation=True, required_feature_flag="housework_enabled"),
    CommandRegistryItemCreate(command_key="fitness.log_run", title="Log Run", description="Open run logging.", category="Fitness", required_feature_flag="running_enabled"),
    CommandRegistryItemCreate(command_key="fitness.log_lift", title="Log Lift", description="Open lifting logging.", category="Fitness", required_feature_flag="lifting_enabled"),
    CommandRegistryItemCreate(command_key="backup.run_full", title="Run Full Backup", description="Create a full local backup.", category="System", requires_confirmation=True),
    CommandRegistryItemCreate(command_key="system.health", title="Run System Health Check", description="Open the System health page.", category="System"),
]


def seed_command_registry(session: Session) -> None:
    for command in DEFAULT_COMMANDS:
        existing = session.exec(select(CommandRegistryItem).where(CommandRegistryItem.command_key == command.command_key)).first()
        if existing is None:
            session.add(CommandRegistryItem.model_validate(command))
        else:
            changed = False
            for field in ["title", "description", "category", "requires_confirmation", "required_feature_flag"]:
                value = getattr(command, field)
                if getattr(existing, field) != value:
                    setattr(existing, field, value)
                    changed = True
            if changed:
                existing.updated_at = utc_now()
                session.add(existing)
    session.commit()


def command_available(session: Session, command: CommandRegistryItem) -> tuple[bool, str | None]:
    if not command.enabled:
        return False, "Command disabled"
    if is_production() and command.command_key == "finance.open_inbox":
        return False, "Open Finance Inbox is local-only in production. Upload finance files through the app."
    if command.required_feature_flag and not is_feature_enabled(session, command.required_feature_flag, default=True):
        return False, f"Feature flag disabled: {command.required_feature_flag}"
    return True, None


def read_command(session: Session, command: CommandRegistryItem) -> CommandRegistryItemRead:
    available, reason = command_available(session, command)
    payload = command.model_dump()
    payload["available"] = available
    payload["disabled_reason"] = reason
    return CommandRegistryItemRead.model_validate(payload)


def list_commands(session: Session) -> list[CommandRegistryItemRead]:
    seed_command_registry(session)
    commands = list(session.exec(select(CommandRegistryItem).order_by(CommandRegistryItem.category, CommandRegistryItem.title)).all())
    return [read_command(session, command) for command in commands]


def search_commands(session: Session, query: str) -> list[CommandRegistryItemRead]:
    normalized = query.strip().lower()
    commands = list_commands(session)
    if not normalized:
        return commands
    return [
        command
        for command in commands
        if normalized in command.title.lower()
        or normalized in command.command_key.lower()
        or normalized in command.category.lower()
        or (command.description and normalized in command.description.lower())
    ]


def set_command_enabled(session: Session, command: CommandRegistryItem, enabled: bool) -> CommandRegistryItem:
    before = command.model_dump()
    command.enabled = enabled
    command.updated_at = utc_now()
    session.add(command)
    session.commit()
    session.refresh(command)
    record_audit_log(session, actor="user", module="assistant", action="update_command", object_type="command", object_id=command.id, before=before, after=command.model_dump())
    return command
