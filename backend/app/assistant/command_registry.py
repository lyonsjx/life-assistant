from __future__ import annotations

from sqlmodel import Session, select

from ..config import is_production
from ..core.audit_log import record_audit_log
from ..core.feature_flags import is_feature_enabled
from ..models import CommandRegistryItem, CommandRegistryItemCreate, CommandRegistryItemRead, utc_now


DEFAULT_COMMANDS: list[CommandRegistryItemCreate] = [
    CommandRegistryItemCreate(command_key="open.today", title="Open Today", description="Go to the Today dashboard.", category="Navigation"),
    CommandRegistryItemCreate(command_key="open.planner", title="Open Planner", description="Go to Planner.", category="Navigation"),
    CommandRegistryItemCreate(command_key="action.add", title="Add Action Item", description="Create a suggested Action Item.", category="Tasks", requires_confirmation=True),
    CommandRegistryItemCreate(command_key="schedule_request.add", title="Add Schedule Request", description="Ask Planner for time.", category="Planner", requires_confirmation=True),
    CommandRegistryItemCreate(command_key="planner.find_slot_for", title="Find Planner Slot", description="Find an open planner slot for a named request without placing it.", category="Planner"),
    CommandRegistryItemCreate(command_key="planner.move_blocks_to_window", title="Move Blocks to Time Window", description="Move matching Planner blocks to morning, afternoon, evening, or night.", category="Planner", requires_confirmation=True),
    CommandRegistryItemCreate(command_key="scheduling.process_pending", title="Process Pending Schedule Requests", description="Let Planner process pending requests.", category="Planner", requires_confirmation=True),
    CommandRegistryItemCreate(command_key="scheduling.detect_conflicts", title="Detect Schedule Conflicts", description="Run deterministic schedule conflict checks.", category="Planner", requires_confirmation=True),
    CommandRegistryItemCreate(command_key="fitness.log_lift", title="Log Lift", description="Open lifting logging.", category="Fitness", required_feature_flag="lifting_enabled"),
]


def seed_command_registry(session: Session) -> None:
    active_keys = {command.command_key for command in DEFAULT_COMMANDS}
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
    stale_commands = session.exec(select(CommandRegistryItem).where(CommandRegistryItem.command_key.notin_(active_keys))).all()
    for command in stale_commands:
        if command.enabled:
            command.enabled = False
            command.updated_at = utc_now()
            session.add(command)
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
