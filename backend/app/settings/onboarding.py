from __future__ import annotations

import json

from sqlmodel import Session, select

from ..core.audit_log import record_audit_log
from ..core.review_queue import create_review_item
from ..models import OnboardingState, OnboardingStepStatus, OnboardingStepUpdate, utc_now
from .modules import seed_default_modules
from .schedule_anchors import seed_default_schedule_anchors
from .user_profile import get_or_create_profile


ONBOARDING_STEPS: list[tuple[str, str, bool]] = [
    ("welcome", "Welcome", False),
    ("profile", "Profile", True),
    ("modules", "Modules", True),
    ("schedule_anchors", "Sleep and Work Anchors", False),
    ("energy_profile", "Energy Profile", False),
    ("load_limits", "Category Load Limits", False),
    ("calendar", "Google Calendar", False),
    ("finance", "Finance Setup", False),
    ("meals", "Meals Setup", False),
    ("housework", "Housework Setup", False),
    ("fitness", "Fitness Setup", False),
    ("reminders", "Reminders Setup", False),
    ("backups", "Backup Setup", True),
    ("finish", "Finish", False),
]


def json_list(value: str) -> list[str]:
    try:
        loaded = json.loads(value or "[]")
    except json.JSONDecodeError:
        return []
    return [str(item) for item in loaded] if isinstance(loaded, list) else []


def get_or_create_onboarding_state(session: Session) -> OnboardingState:
    state = session.exec(select(OnboardingState).order_by(OnboardingState.id)).first()
    if state is None:
        state = OnboardingState()
        session.add(state)
        session.commit()
        session.refresh(state)
    seed_onboarding_steps(session)
    return state


def seed_onboarding_steps(session: Session) -> list[OnboardingStepStatus]:
    for step_key, title, required in ONBOARDING_STEPS:
        existing = session.exec(select(OnboardingStepStatus).where(OnboardingStepStatus.step_key == step_key)).first()
        if existing is None:
            session.add(OnboardingStepStatus(step_key=step_key, title=title, required=required))
    session.commit()
    return list_steps(session)


def list_steps(session: Session) -> list[OnboardingStepStatus]:
    rows = list(session.exec(select(OnboardingStepStatus)).all())
    order = {step_key: index for index, (step_key, _, _) in enumerate(ONBOARDING_STEPS)}
    return sorted(rows, key=lambda item: order.get(item.step_key, 999))


def sync_state_step_lists(session: Session, state: OnboardingState) -> None:
    completed = [step.step_key for step in list_steps(session) if step.status == "completed"]
    skipped = [step.step_key for step in list_steps(session) if step.status == "skipped"]
    state.completed_steps_json = json.dumps(completed)
    state.skipped_steps_json = json.dumps(skipped)
    state.updated_at = utc_now()
    session.add(state)
    session.commit()
    session.refresh(state)


def start_onboarding(session: Session) -> OnboardingState:
    get_or_create_profile(session)
    seed_default_modules(session)
    seed_onboarding_steps(session)
    state = get_or_create_onboarding_state(session)
    before = state.model_dump()
    state.status = "in_progress"
    state.started_at = state.started_at or utc_now()
    state.current_step = state.current_step or "welcome"
    state.updated_at = utc_now()
    session.add(state)
    session.commit()
    session.refresh(state)
    record_audit_log(session, actor="user", module="settings", action="onboarding_started", object_type="onboarding_state", object_id=state.id, before=before, after=state.model_dump())
    return state


def step_by_key(session: Session, step_key: str) -> OnboardingStepStatus:
    seed_onboarding_steps(session)
    step = session.exec(select(OnboardingStepStatus).where(OnboardingStepStatus.step_key == step_key)).first()
    if step is None:
        raise ValueError(f"Unknown onboarding step: {step_key}")
    return step


def next_pending_step(session: Session) -> str:
    for step in list_steps(session):
        if step.status == "pending":
            return step.step_key
    return "finish"


def complete_step(session: Session, payload: OnboardingStepUpdate) -> OnboardingState:
    state = start_onboarding(session)
    step = step_by_key(session, payload.step_key)
    before = step.model_dump()
    step.status = "completed"
    step.completed_at = utc_now()
    step.skipped_at = None
    step.notes = payload.notes
    step.updated_at = utc_now()
    session.add(step)
    session.commit()
    record_audit_log(session, actor="user", module="settings", action="onboarding_step_completed", object_type="onboarding_step", object_id=step.id, before=before, after=step.model_dump())
    state.current_step = next_pending_step(session)
    sync_state_step_lists(session, state)
    return state


def skip_step(session: Session, payload: OnboardingStepUpdate) -> OnboardingState:
    state = start_onboarding(session)
    step = step_by_key(session, payload.step_key)
    before = step.model_dump()
    step.status = "skipped"
    step.skipped_at = utc_now()
    step.completed_at = None
    step.notes = payload.notes
    step.updated_at = utc_now()
    session.add(step)
    session.commit()
    if step.required:
        create_review_item(
            session,
            source_module="settings",
            source_object_type="onboarding_step",
            source_object_id=step.id or 0,
            title=f"Required setup skipped: {step.title}",
            description="Return to First-Run Setup from Settings to complete this required setup item.",
            severity="important",
            action_url="/settings/onboarding",
        )
    else:
        create_review_item(
            session,
            source_module="settings",
            source_object_type="onboarding_step",
            source_object_id=step.id or 0,
            title=f"Optional setup skipped: {step.title}",
            description="This can be completed later from Settings.",
            severity="info",
            action_url="/settings/onboarding",
        )
    record_audit_log(session, actor="user", module="settings", action="onboarding_step_skipped", object_type="onboarding_step", object_id=step.id, before=before, after=step.model_dump())
    state.current_step = next_pending_step(session)
    sync_state_step_lists(session, state)
    return state


def complete_onboarding(session: Session) -> OnboardingState:
    state = get_or_create_onboarding_state(session)
    before = state.model_dump()
    state.status = "completed"
    state.completed_at = utc_now()
    state.current_step = "finish"
    state.updated_at = utc_now()
    finish = step_by_key(session, "finish")
    if finish.status != "completed":
        finish.status = "completed"
        finish.completed_at = utc_now()
        session.add(finish)
    session.add(state)
    session.commit()
    session.refresh(state)
    sync_state_step_lists(session, state)
    seed_default_schedule_anchors(session)
    record_audit_log(session, actor="user", module="settings", action="onboarding_completed", object_type="onboarding_state", object_id=state.id, before=before, after=state.model_dump())
    return state


def reset_onboarding(session: Session) -> OnboardingState:
    state = get_or_create_onboarding_state(session)
    before = state.model_dump()
    for step in list_steps(session):
        step.status = "pending"
        step.completed_at = None
        step.skipped_at = None
        step.notes = None
        step.updated_at = utc_now()
        session.add(step)
    state.status = "not_started"
    state.started_at = None
    state.completed_at = None
    state.current_step = "welcome"
    state.completed_steps_json = "[]"
    state.skipped_steps_json = "[]"
    state.updated_at = utc_now()
    session.add(state)
    session.commit()
    session.refresh(state)
    record_audit_log(session, actor="user", module="settings", action="onboarding_reset", object_type="onboarding_state", object_id=state.id, before=before, after=state.model_dump())
    return state
