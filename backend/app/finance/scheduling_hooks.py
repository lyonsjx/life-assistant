from __future__ import annotations

from datetime import date, timedelta

from sqlmodel import Session, select

from ..models import Bill, ScheduleRequest, ScheduleRequestCreate
from ..scheduling.schedule_requests import create_schedule_request


def _existing_request(
    session: Session,
    *,
    source_object_type: str,
    source_object_id: int | None,
    title: str,
) -> ScheduleRequest | None:
    statement = select(ScheduleRequest).where(
        ScheduleRequest.source_module == "finance",
        ScheduleRequest.source_object_type == source_object_type,
        ScheduleRequest.status.in_(["pending", "scheduled"]),
    )
    if source_object_id is not None:
        statement = statement.where(ScheduleRequest.source_object_id == source_object_id)
    else:
        statement = statement.where(ScheduleRequest.title == title)
    return session.exec(statement.order_by(ScheduleRequest.created_at.desc())).first()


def create_weekly_finance_review_request(session: Session, *, latest_date: date | None = None) -> ScheduleRequest:
    existing = _existing_request(
        session,
        source_object_type="finance_review",
        source_object_id=None,
        title="Weekly Finance Review",
    )
    if existing is not None:
        return existing
    return create_schedule_request(
        session,
        ScheduleRequestCreate(
            title="Weekly Finance Review",
            description="Review imports, uncategorized transactions, bills, budgets, and upcoming payments.",
            source_module="finance",
            source_object_type="finance_review",
            requested_category="finance",
            estimated_minutes=30,
            priority="high",
            rigidity="anchored",
            latest_date=latest_date,
            preferred_days="6",
            preferred_time_of_day="evening",
        ),
        actor="system",
    )


def create_uncategorized_transactions_review_request(session: Session, *, count: int, latest_date: date | None = None) -> ScheduleRequest:
    title = "Review Uncategorized Transactions"
    existing = _existing_request(
        session,
        source_object_type="uncategorized_transactions",
        source_object_id=None,
        title=title,
    )
    if existing is not None:
        return existing
    return create_schedule_request(
        session,
        ScheduleRequestCreate(
            title=title,
            description=f"Review and categorize {count} imported transaction{'s' if count != 1 else ''}.",
            source_module="finance",
            source_object_type="uncategorized_transactions",
            requested_category="finance",
            estimated_minutes=15 if count <= 10 else 30,
            priority="medium",
            rigidity="flexible",
            latest_date=latest_date,
            preferred_time_of_day="evening",
        ),
        actor="system",
    )


def create_amex_payment_request(session: Session, bill: Bill, payment_due_date: date) -> ScheduleRequest:
    if bill.id is None:
        raise ValueError("Bill must be saved before creating a payment schedule request.")
    reminder_date = payment_due_date - timedelta(days=bill.reminder_days_before or 3)
    existing = _existing_request(
        session,
        source_object_type="bill",
        source_object_id=bill.id,
        title="Pay Amex",
    )
    if existing is not None:
        return existing
    return create_schedule_request(
        session,
        ScheduleRequestCreate(
            title="Pay Amex",
            description=f"Pay American Express before the {payment_due_date.isoformat()} due date.",
            source_module="finance",
            source_object_type="bill",
            source_object_id=bill.id,
            requested_category="finance",
            estimated_minutes=10,
            priority="high",
            rigidity="anchored",
            earliest_date=reminder_date,
            latest_date=reminder_date,
            preferred_time_of_day="evening",
        ),
        actor="system",
    )

