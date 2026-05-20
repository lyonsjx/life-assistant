from __future__ import annotations

from collections import Counter
from datetime import datetime, timedelta, timezone

from sqlmodel import Session, select

from ..models import (
    ActionItem,
    ActionItemCreate,
    FinanceImportRun,
    ReviewItem,
    ReviewItemAction,
    ReviewItemBulkActionFailure,
    ReviewItemBulkActionRequest,
    ReviewItemBulkActionSummary,
    ReviewItemBulkRequest,
    ReviewItemCreate,
    ReviewItemCreateActionRequest,
    ReviewItemCreateScheduleRequest,
    ReviewItemReasonRequest,
    ReviewItemSnoozeRequest,
    ReviewItemUpdate,
    ReviewQueueGrouped,
    ReviewQueueSummary,
    ScheduleRequest,
    ScheduleRequestCreate,
    utc_now,
)
from ..scheduling.schedule_requests import create_schedule_request
from .action_items import create_action_item
from .audit_log import record_audit_log
from .system_log import record_system_log


SEVERITY_WEIGHT = {
    "critical": 100,
    "important": 80,
    "high": 80,
    "error": 75,
    "warning": 55,
    "medium": 50,
    "low": 25,
    "info": 10,
}
IMPORTANT_SEVERITIES = {"important", "high", "warning", "medium"}
CRITICAL_SEVERITIES = {"critical", "error"}

PERSONAL_MODULES = {
    "fitness",
    "housework",
    "meals",
    "meal",
    "planner",
    "scheduling",
    "schedule",
    "reminders",
    "actions",
    "tasks",
    "finance",
    "finances",
}
SYSTEM_MODULES = {
    "system",
    "core",
    "backup",
    "backups",
    "deployment",
    "calendar",
    "google_calendar",
    "garmin",
    "settings",
    "auth",
    "security",
    "assistant",
}
TECHNICAL_KEYWORDS = {
    "auth",
    "backend",
    "cors",
    "database",
    "deployment",
    "google busy event import failed",
    "oauth",
    "parser",
    "production",
    "railway",
    "scheduler",
    "smoke",
    "storage",
    "sync failed",
    "token",
    "watcher",
}
PERSONAL_FINANCE_KEYWORDS = {"bill", "budget", "category", "payment", "transaction", "uncategorized"}
PERSONAL_URGENCY_KEYWORDS = {"conflict", "due", "missed", "overdue", "today", "workout", "meal", "grocery", "housework", "transaction", "bill"}
REVIEW_PRESETS = {"personal_today", "personal_this_week", "system_maintenance", "all_open", "snoozed_parked"}


def aware_now() -> datetime:
    return datetime.now(timezone.utc)


def normalize_datetime(value: datetime | None) -> datetime | None:
    if value is None:
        return None
    return value if value.tzinfo else value.replace(tzinfo=timezone.utc)


def log_review_action(session: Session, item: ReviewItem, action_type: str, *, actor: str = "user", notes: str | None = None) -> ReviewItemAction:
    action = ReviewItemAction(review_item_id=item.id or 0, action_type=action_type, actor=actor, notes=notes)
    session.add(action)
    session.commit()
    session.refresh(action)
    return action


def is_snoozed(item: ReviewItem, now: datetime | None = None) -> bool:
    now = now or aware_now()
    snoozed_until = normalize_datetime(item.snoozed_until)
    return item.status == "open" and snoozed_until is not None and snoozed_until > now


def is_active_review(item: ReviewItem, now: datetime | None = None) -> bool:
    return item.status == "open" and not is_snoozed(item, now)


def classify_review_item(item: ReviewItem) -> tuple[str, str]:
    """Classify review work without requiring a schema migration.

    Domain keeps "what I need to do in life" apart from app maintenance noise.
    Priority is user-facing and intentionally calmer than technical severity.
    """
    source = (item.source_module or "").lower()
    text = f"{item.title} {item.description or ''} {item.source_object_type or ''}".lower()
    severity = (item.severity or "info").lower()

    if source in SYSTEM_MODULES or any(keyword in text for keyword in TECHNICAL_KEYWORDS):
        if source in {"settings", "auth", "security", "deployment"} or "production" in text:
            domain = "admin"
        elif "parser" in text or "smoke" in text or "watcher" in text or "scheduler" in text:
            domain = "technical"
        else:
            domain = "system"
    elif source in {"finance", "finances"} and not any(keyword in text for keyword in PERSONAL_FINANCE_KEYWORDS):
        domain = "admin"
    elif source in PERSONAL_MODULES:
        domain = "personal"
    else:
        domain = "personal" if item.action_url and not any(keyword in text for keyword in TECHNICAL_KEYWORDS) else "system"

    if domain != "personal":
        priority = "system_only"
    elif severity in CRITICAL_SEVERITIES or any(keyword in text for keyword in PERSONAL_URGENCY_KEYWORDS):
        priority = "today"
    elif severity in IMPORTANT_SEVERITIES:
        priority = "this_week"
    else:
        priority = "later"
    return domain, priority


def review_preset_matches(item: ReviewItem, preset: str | None, now: datetime | None = None) -> bool:
    preset = preset or "all_open"
    if preset not in REVIEW_PRESETS:
        preset = "all_open"
    snoozed = is_snoozed(item, now)
    domain, user_priority = classify_review_item(item)
    if preset == "all_open":
        return item.status == "open" and not snoozed
    if preset == "snoozed_parked":
        return item.status == "open" and snoozed
    if item.status != "open" or snoozed:
        return False
    if preset == "system_maintenance":
        return domain in {"system", "admin", "technical"}
    if preset == "personal_today":
        return domain == "personal" and user_priority == "today"
    if preset == "personal_this_week":
        return domain == "personal" and user_priority in {"today", "this_week"}
    return True


def calculate_priority_score(item: ReviewItem, now: datetime | None = None) -> int:
    now = now or aware_now()
    score = SEVERITY_WEIGHT.get(item.severity.lower(), 10)
    if item.pinned:
        score += 50
    if item.action_url:
        score += 5
    created_at = normalize_datetime(item.created_at) or now
    age_days = max((now - created_at).days, 0)
    score += min(age_days, 30)
    if item.source_module in {"system", "finance", "calendar", "garmin"}:
        score += 5
    if is_snoozed(item, now):
        score -= 500
    return max(score, 0)


def refresh_priority_score(session: Session, item: ReviewItem) -> ReviewItem:
    item.priority_score = calculate_priority_score(item)
    session.add(item)
    return item


def create_review_item(
    session: Session,
    *,
    source_module: str,
    title: str,
    description: str | None = None,
    severity: str = "info",
    source_object_type: str | None = None,
    source_object_id: int | None = None,
    action_url: str | None = None,
) -> ReviewItem:
    existing = None
    if source_object_type and source_object_id is not None:
        existing = session.exec(
            select(ReviewItem).where(
                ReviewItem.source_module == source_module,
                ReviewItem.source_object_type == source_object_type,
                ReviewItem.source_object_id == source_object_id,
                ReviewItem.status == "open",
            )
        ).first()
    if existing is not None:
        return existing

    item = ReviewItem(
        source_module=source_module,
        source_object_type=source_object_type,
        source_object_id=source_object_id,
        title=title,
        description=description,
        severity=severity,
        status="open",
        action_url=action_url,
    )
    refresh_priority_score(session, item)
    session.add(item)
    session.commit()
    session.refresh(item)
    record_audit_log(
        session,
        actor="system",
        module=source_module,
        action="create_review_item",
        object_type="review_item",
        object_id=item.id,
        after=item.model_dump(),
    )
    from ..reminders.service import create_review_item_reminder

    create_review_item_reminder(session, item)
    return item


def create_review_item_from_payload(session: Session, payload: ReviewItemCreate) -> ReviewItem:
    return create_review_item(
        session,
        source_module=payload.source_module,
        source_object_type=payload.source_object_type,
        source_object_id=payload.source_object_id,
        title=payload.title,
        description=payload.description,
        severity=payload.severity,
        action_url=payload.action_url,
    )


def update_review_item(session: Session, item: ReviewItem, update: ReviewItemUpdate) -> ReviewItem:
    before = item.model_dump()
    for key, value in update.model_dump(exclude_unset=True).items():
        setattr(item, key, value)
    if item.status in {"resolved", "dismissed"} and item.resolved_at is None:
        item.resolved_at = utc_now()
        item.action_taken_at = item.resolved_at
    if item.status == "open" and item.snoozed_until is not None:
        # A snoozed item is still open, but hidden from active triage until the defer time.
        item.resolved_at = None
    refresh_priority_score(session, item)
    session.add(item)
    session.commit()
    session.refresh(item)
    record_audit_log(
        session,
        actor="user",
        module=item.source_module,
        action="update_review_item",
        object_type="review_item",
        object_id=item.id,
        before=before,
        after=item.model_dump(),
    )
    if item.id is not None and item.status in {"resolved", "dismissed"}:
        from ..reminders.service import complete_reminders_for_object, dismiss_reminders_for_object

        if item.status == "resolved":
            complete_reminders_for_object(session, source_module=item.source_module, source_object_type="ReviewItem", source_object_id=item.id)
        else:
            dismiss_reminders_for_object(session, source_module=item.source_module, source_object_type="ReviewItem", source_object_id=item.id)
    return item


def resolve_review_item(session: Session, item: ReviewItem, reason: str | None = None) -> ReviewItem:
    updated = update_review_item(session, item, ReviewItemUpdate(status="resolved", resolved_reason=reason))
    log_review_action(session, updated, "resolved", notes=reason)
    return updated


def dismiss_review_item(session: Session, item: ReviewItem, reason: str | None = None) -> ReviewItem:
    updated = update_review_item(session, item, ReviewItemUpdate(status="dismissed", dismissed_reason=reason))
    log_review_action(session, updated, "dismissed", notes=reason)
    return updated


def snooze_review_item(session: Session, item: ReviewItem, payload: ReviewItemSnoozeRequest) -> ReviewItem:
    updated = update_review_item(session, item, ReviewItemUpdate(status="open", snoozed_until=payload.snoozed_until))
    log_review_action(session, updated, "snoozed", notes=payload.reason)
    return updated


def pin_review_item(session: Session, item: ReviewItem) -> ReviewItem:
    updated = update_review_item(session, item, ReviewItemUpdate(pinned=True))
    log_review_action(session, updated, "pinned")
    return updated


def unpin_review_item(session: Session, item: ReviewItem) -> ReviewItem:
    updated = update_review_item(session, item, ReviewItemUpdate(pinned=False))
    log_review_action(session, updated, "unpinned")
    return updated


def list_review_items_for_triage(
    session: Session,
    *,
    status_filter: str | None = "open",
    source_module: str | None = None,
    severity: str | None = None,
    pinned: bool | None = None,
    snoozed: bool | None = None,
    has_action_url: bool | None = None,
    q: str | None = None,
    sort_by: str = "priority_score",
    preset: str | None = None,
) -> list[ReviewItem]:
    if preset == "snoozed_parked":
        snoozed = None
    statement = select(ReviewItem)
    if status_filter:
        statement = statement.where(ReviewItem.status == status_filter)
    if source_module:
        statement = statement.where(ReviewItem.source_module == source_module)
    if severity:
        statement = statement.where(ReviewItem.severity == severity)
    if pinned is not None:
        statement = statement.where(ReviewItem.pinned == pinned)
    items = list(session.exec(statement).all())
    now = aware_now()
    if snoozed is True:
        items = [item for item in items if is_snoozed(item, now)]
    elif snoozed is False:
        items = [item for item in items if not is_snoozed(item, now)]
    if has_action_url is True:
        items = [item for item in items if item.action_url]
    elif has_action_url is False:
        items = [item for item in items if not item.action_url]
    if q:
        normalized = q.strip().lower()
        items = [
            item
            for item in items
            if normalized in item.title.lower()
            or normalized in (item.description or "").lower()
            or normalized in item.source_module.lower()
            or normalized in item.severity.lower()
        ]
    if preset:
        items = [item for item in items if review_preset_matches(item, preset, now)]
    for item in items:
        score = calculate_priority_score(item, now)
        if item.priority_score != score:
            item.priority_score = score
            session.add(item)
    session.commit()
    if sort_by == "newest":
        return sorted(items, key=lambda item: item.created_at, reverse=True)
    if sort_by == "oldest":
        return sorted(items, key=lambda item: item.created_at)
    if sort_by == "severity":
        return sorted(items, key=lambda item: (SEVERITY_WEIGHT.get(item.severity.lower(), 0), item.created_at), reverse=True)
    if sort_by == "source_module":
        return sorted(items, key=lambda item: (item.source_module, -item.priority_score, item.created_at))
    return sorted(items, key=lambda item: (item.pinned, item.priority_score, item.created_at), reverse=True)


def get_review_summary(session: Session, preset: str | None = None) -> ReviewQueueSummary:
    now = aware_now()
    week_start = now - timedelta(days=7)
    open_items = list(session.exec(select(ReviewItem).where(ReviewItem.status == "open")).all())
    all_active_items = [item for item in open_items if not is_snoozed(item, now)]
    active_items = [item for item in all_active_items if review_preset_matches(item, preset, now)] if preset else all_active_items
    for item in open_items:
        score = calculate_priority_score(item, now)
        if item.priority_score != score:
            item.priority_score = score
            session.add(item)
    session.commit()
    active_items = sorted(active_items, key=lambda item: (item.pinned, item.priority_score, item.created_at), reverse=True)
    oldest = min(active_items, key=lambda item: item.created_at, default=None)
    resolved_this_week = len(
        list(
            session.exec(
                select(ReviewItem).where(
                    ReviewItem.status == "resolved",
                    ReviewItem.resolved_at != None,  # noqa: E711
                    ReviewItem.resolved_at >= week_start,
                )
            ).all()
        )
    )
    dismissed_this_week = len(
        list(
            session.exec(
                select(ReviewItem).where(
                    ReviewItem.status == "dismissed",
                    ReviewItem.resolved_at != None,  # noqa: E711
                    ReviewItem.resolved_at >= week_start,
                )
            ).all()
        )
    )
    stale_cutoff = now - timedelta(days=14)
    domain_counts = Counter(classify_review_item(item)[0] for item in all_active_items)
    return ReviewQueueSummary(
        total_open=len(active_items),
        critical_open=len([item for item in active_items if item.severity.lower() in CRITICAL_SEVERITIES]),
        important_open=len([item for item in active_items if item.severity.lower() in IMPORTANT_SEVERITIES]),
        snoozed_count=len([item for item in open_items if is_snoozed(item, now)]),
        pinned_count=len([item for item in open_items if item.pinned]),
        by_source_module=dict(Counter(item.source_module for item in active_items)),
        by_severity=dict(Counter(item.severity for item in active_items)),
        by_review_domain=dict(domain_counts),
        personal_open=domain_counts.get("personal", 0),
        system_open=domain_counts.get("system", 0),
        admin_open=domain_counts.get("admin", 0),
        technical_open=domain_counts.get("technical", 0),
        oldest_open_item=oldest,
        suggested_next_item=active_items[0] if active_items else None,
        resolved_this_week=resolved_this_week,
        dismissed_this_week=dismissed_this_week,
        stale_open_count=len([item for item in active_items if (normalize_datetime(item.created_at) or now) < stale_cutoff]),
        preset=preset,
    )


def get_grouped_review_items(
    session: Session,
    *,
    group_by: str = "source_module",
    status_filter: str | None = "open",
    source_module: str | None = None,
    severity: str | None = None,
    pinned: bool | None = None,
    snoozed: bool | None = False,
    has_action_url: bool | None = None,
    q: str | None = None,
    sort_by: str = "priority_score",
    preset: str | None = None,
) -> ReviewQueueGrouped:
    items = list_review_items_for_triage(
        session,
        status_filter=status_filter,
        source_module=source_module,
        severity=severity,
        pinned=pinned,
        snoozed=snoozed,
        has_action_url=has_action_url,
        q=q,
        sort_by=sort_by,
        preset=preset,
    )
    groups: dict[str, list[ReviewItem]] = {}
    for item in items:
        key = group_key(item, group_by)
        groups.setdefault(key, []).append(item)
    return ReviewQueueGrouped(group_by=group_by, groups=groups, total=len(items))


def group_key(item: ReviewItem, group_by: str) -> str:
    if group_by == "severity":
        return item.severity
    if group_by == "date":
        created_at = normalize_datetime(item.created_at) or aware_now()
        age_days = (aware_now() - created_at).days
        if age_days <= 0:
            return "Today"
        if age_days <= 7:
            return "This week"
        if age_days <= 30:
            return "This month"
        return "Older"
    if group_by == "none":
        return "All items"
    return item.source_module


def bulk_resolve_review_items(session: Session, payload: ReviewItemBulkRequest) -> list[ReviewItem]:
    return bulk_update_review_items(session, payload, status="resolved", reason_field="resolved_reason", action_type="resolved")


def bulk_dismiss_review_items(session: Session, payload: ReviewItemBulkRequest) -> list[ReviewItem]:
    return bulk_update_review_items(session, payload, status="dismissed", reason_field="dismissed_reason", action_type="dismissed")


def bulk_snooze_review_items(session: Session, payload: ReviewItemBulkRequest) -> list[ReviewItem]:
    if payload.snoozed_until is None:
        raise ValueError("snoozed_until is required for bulk snooze.")
    updated: list[ReviewItem] = []
    missing = 0
    for review_id in payload.review_item_ids:
        item = session.get(ReviewItem, review_id)
        if item is None:
            missing += 1
            continue
        updated.append(update_review_item(session, item, ReviewItemUpdate(status="open", snoozed_until=payload.snoozed_until)))
        log_review_action(session, item, "snoozed", notes=payload.reason)
    record_audit_log(session, actor="user", module="core", action="bulk_snooze_review_items", object_type="review_item", after={"ids": payload.review_item_ids, "snoozed_until": payload.snoozed_until.isoformat()})
    if missing:
        record_system_log(session, level="warning", module="core", message="Review queue bulk snooze skipped missing items", details={"missing": missing})
    return updated


def bulk_resolve_review_items_with_summary(session: Session, payload: ReviewItemBulkActionRequest) -> ReviewItemBulkActionSummary:
    return bulk_review_action_with_summary(session, payload, action="resolve")


def bulk_dismiss_review_items_with_summary(session: Session, payload: ReviewItemBulkActionRequest) -> ReviewItemBulkActionSummary:
    return bulk_review_action_with_summary(session, payload, action="dismiss")


def bulk_snooze_review_items_with_summary(session: Session, payload: ReviewItemBulkActionRequest) -> ReviewItemBulkActionSummary:
    if payload.snooze_until is None:
        raise ValueError("snooze_until is required for bulk snooze.")
    return bulk_review_action_with_summary(session, payload, action="snooze")


def bulk_review_action_with_summary(session: Session, payload: ReviewItemBulkActionRequest, *, action: str) -> ReviewItemBulkActionSummary:
    affected_ids: list[int] = []
    failed: list[ReviewItemBulkActionFailure] = []
    for review_id in payload.item_ids:
        item = session.get(ReviewItem, review_id)
        if item is None:
            failed.append(ReviewItemBulkActionFailure(item_id=review_id, reason="Review item not found"))
            continue
        try:
            if action == "resolve":
                updated = resolve_review_item(session, item, reason=payload.reason)
            elif action == "dismiss":
                updated = dismiss_review_item(session, item, reason=payload.reason)
            elif action == "snooze":
                updated = snooze_review_item(
                    session,
                    item,
                    ReviewItemSnoozeRequest(snoozed_until=payload.snooze_until, reason=payload.reason),
                )
            else:
                failed.append(ReviewItemBulkActionFailure(item_id=review_id, reason=f"Unsupported bulk action: {action}"))
                continue
            if updated.id is not None:
                affected_ids.append(updated.id)
        except Exception as exc:  # pragma: no cover - defensive; item-level partial success matters here.
            failed.append(ReviewItemBulkActionFailure(item_id=review_id, reason=str(exc)))
    summary = ReviewItemBulkActionSummary(affected_ids=affected_ids, failed=failed)
    if action == "resolve":
        summary.resolved = len(affected_ids)
    elif action == "dismiss":
        summary.dismissed = len(affected_ids)
    elif action == "snooze":
        summary.snoozed = len(affected_ids)
    record_audit_log(
        session,
        actor="user",
        module="core",
        action=f"bulk_{action}_review_items",
        object_type="review_item",
        after={
            "requested_ids": payload.item_ids,
            "affected_ids": affected_ids,
            "failed": [failure.model_dump() for failure in failed],
            "reason": payload.reason,
            "snooze_until": payload.snooze_until.isoformat() if payload.snooze_until else None,
        },
    )
    if failed:
        record_system_log(
            session,
            level="warning",
            module="core",
            message="Review queue bulk action had partial failures",
            details={"action": action, "failed": [failure.model_dump() for failure in failed]},
        )
    return summary


def bulk_update_review_items(session: Session, payload: ReviewItemBulkRequest, *, status: str, reason_field: str, action_type: str) -> list[ReviewItem]:
    updated: list[ReviewItem] = []
    missing = 0
    for review_id in payload.review_item_ids:
        item = session.get(ReviewItem, review_id)
        if item is None:
            missing += 1
            continue
        updated_item = update_review_item(session, item, ReviewItemUpdate(status=status, **{reason_field: payload.reason}))
        log_review_action(session, updated_item, action_type, notes=payload.reason)
        updated.append(updated_item)
    record_audit_log(session, actor="user", module="core", action=f"bulk_{action_type}_review_items", object_type="review_item", after={"ids": payload.review_item_ids, "reason": payload.reason})
    if missing:
        record_system_log(session, level="warning", module="core", message="Review queue bulk action skipped missing items", details={"action": action_type, "missing": missing})
    return updated


def create_action_from_review_item(session: Session, item: ReviewItem, payload: ReviewItemCreateActionRequest | None = None) -> ActionItem:
    payload = payload or ReviewItemCreateActionRequest()
    action = create_action_item(
        session,
        ActionItemCreate(
            title=payload.title or f"Handle review: {item.title}",
            description=payload.notes or item.description,
            source_module="review_queue",
            source_object_type="ReviewItem",
            source_object_id=item.id,
            status="suggested",
            priority=priority_for_review(item),
        ),
    )
    item.action_taken_at = utc_now()
    refresh_priority_score(session, item)
    session.add(item)
    session.commit()
    log_review_action(session, item, "created_action", notes=f"ActionItem {action.id}")
    record_audit_log(session, actor="user", module="core", action="create_action_from_review_item", object_type="review_item", object_id=item.id, after={"action_item_id": action.id})
    return action


def create_schedule_request_from_review_item(session: Session, item: ReviewItem, payload: ReviewItemCreateScheduleRequest | None = None) -> ScheduleRequest:
    payload = payload or ReviewItemCreateScheduleRequest()
    request = create_schedule_request(
        session,
        ScheduleRequestCreate(
            title=payload.title or f"Handle review: {item.title}",
            description=item.description,
            source_module="review_queue",
            source_object_type="ReviewItem",
            source_object_id=item.id,
            requested_category=payload.requested_category,
            estimated_minutes=payload.estimated_minutes,
            priority=payload.priority or priority_for_review(item),
            rigidity="flexible",
        ),
        actor="user",
    )
    item.action_taken_at = utc_now()
    refresh_priority_score(session, item)
    session.add(item)
    session.commit()
    log_review_action(session, item, "created_schedule_request", notes=f"ScheduleRequest {request.id}")
    record_audit_log(session, actor="user", module="core", action="create_schedule_request_from_review_item", object_type="review_item", object_id=item.id, after={"schedule_request_id": request.id})
    return request


def priority_for_review(item: ReviewItem) -> str:
    severity = item.severity.lower()
    if severity in CRITICAL_SEVERITIES:
        return "high"
    if severity in IMPORTANT_SEVERITIES:
        return "medium"
    return "low"


def create_finance_import_failure_review(session: Session, run: FinanceImportRun) -> ReviewItem:
    filename = run.original_filename or "finance import"
    return create_review_item(
        session,
        source_module="finance",
        source_object_type="finance_import_run",
        source_object_id=run.id,
        title=f"Finance import failed: {filename}",
        description=run.error_message or "A finance import failed and needs review.",
        severity="important",
        action_url="/finances/imports",
    )
