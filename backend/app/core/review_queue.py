from __future__ import annotations

from sqlmodel import Session, select

from ..models import FinanceImportRun, ReviewItem, ReviewItemCreate, ReviewItemUpdate, utc_now
from .audit_log import record_audit_log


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


def resolve_review_item(session: Session, item: ReviewItem) -> ReviewItem:
    return update_review_item(session, item, ReviewItemUpdate(status="resolved"))


def dismiss_review_item(session: Session, item: ReviewItem) -> ReviewItem:
    return update_review_item(session, item, ReviewItemUpdate(status="dismissed"))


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
