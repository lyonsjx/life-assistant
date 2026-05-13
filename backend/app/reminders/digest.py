from __future__ import annotations

from datetime import date, timedelta

from sqlmodel import Session, select

from ..models import Reminder, ReminderDigest, ReviewItem, ScheduleConflict, TimeBlock
from .service import get_overdue_reminders, get_today_reminders


def build_daily_digest(session: Session, target_date: date) -> ReminderDigest:
    schedule = list(session.exec(select(TimeBlock).where(TimeBlock.date == target_date).order_by(TimeBlock.start_time)).all())
    top_reminders = get_today_reminders(session, target_date)
    overdue = get_overdue_reminders(session)
    reviews = list(session.exec(select(ReviewItem).where(ReviewItem.status == "open").order_by(ReviewItem.created_at.desc()).limit(8)).all())
    conflicts = list(session.exec(select(ScheduleConflict).where(ScheduleConflict.status == "open", ScheduleConflict.date == target_date)).all())
    return ReminderDigest(
        date=target_date,
        schedule=schedule,
        top_reminders=top_reminders,
        overdue_reminders=overdue,
        review_items=reviews,
        conflicts=conflicts,
        module_counts={
            "schedule_blocks": len(schedule),
            "reminders": len(top_reminders),
            "overdue": len(overdue),
            "review_items": len(reviews),
            "conflicts": len(conflicts),
        },
    )


def build_weekly_digest(session: Session, week_start: date) -> ReminderDigest:
    week_end = week_start + timedelta(days=6)
    schedule = list(session.exec(select(TimeBlock).where(TimeBlock.date >= week_start, TimeBlock.date <= week_end).order_by(TimeBlock.date, TimeBlock.start_time)).all())
    top_reminders = [
        reminder
        for reminder in session.exec(select(Reminder).order_by(Reminder.trigger_at)).all()
        if reminder.trigger_at is not None and week_start <= reminder.trigger_at.date() <= week_end
    ][:50]
    overdue = get_overdue_reminders(session)
    reviews = list(session.exec(select(ReviewItem).where(ReviewItem.status == "open").order_by(ReviewItem.created_at.desc()).limit(20)).all())
    conflicts = list(session.exec(select(ScheduleConflict).where(ScheduleConflict.status == "open", ScheduleConflict.date >= week_start, ScheduleConflict.date <= week_end)).all())
    return ReminderDigest(
        week_start=week_start,
        schedule=schedule,
        top_reminders=top_reminders,
        overdue_reminders=overdue,
        review_items=reviews,
        conflicts=conflicts,
        module_counts={
            "schedule_blocks": len(schedule),
            "reminders": len(top_reminders),
            "overdue": len(overdue),
            "review_items": len(reviews),
            "conflicts": len(conflicts),
        },
    )
