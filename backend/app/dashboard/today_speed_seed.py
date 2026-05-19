from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone

from sqlmodel import Session, select

from ..models import (
    Habit,
    HabitLog,
    InboxItem,
    Reminder,
    ReviewItem,
    ScheduleConflict,
    ScheduleRequest,
    Task,
    TimeBlock,
    WeeklyReview,
)
from ..scheduling.time_utils import week_start_for


SPEED_PREFIX = "[Speed]"


def seed_today_speed_audit_data(session: Session, *, anchor: date | None = None) -> dict[str, int]:
    """Seed a realistic local dataset for Today first-load timing audits."""
    today = anchor or date.today()
    created: dict[str, int] = {}

    if session.exec(select(Task).where(Task.title.like(f"{SPEED_PREFIX}%"))).first() is None:
        for index in range(20):
            session.add(
                Task(
                    title=f"{SPEED_PREFIX} Task {index + 1}",
                    description="Synthetic task for Today load timing.",
                    status="completed" if index % 5 == 0 else "todo",
                    priority="high" if index % 6 == 0 else "medium",
                    due_date=today + timedelta(days=(index % 9) - 2),
                    area="speed-audit",
                )
            )
        created["tasks"] = 20

    if session.exec(select(InboxItem).where(InboxItem.content.like(f"{SPEED_PREFIX}%"))).first() is None:
        for index in range(18):
            session.add(
                InboxItem(
                    content=f"{SPEED_PREFIX} Captured thought {index + 1}",
                    item_type="note" if index % 3 else "action",
                    status="processed" if index % 4 == 0 else "unprocessed",
                    processed_at=datetime.now(timezone.utc) if index % 4 == 0 else None,
                )
            )
        created["inbox_items"] = 18

    habits: list[Habit] = []
    if session.exec(select(Habit).where(Habit.name.like(f"{SPEED_PREFIX}%"))).first() is None:
        for index in range(8):
            habit = Habit(
                name=f"{SPEED_PREFIX} Habit {index + 1}",
                description="Synthetic habit for Today load timing.",
                frequency="daily",
                area="speed-audit",
                is_active=True,
            )
            session.add(habit)
            habits.append(habit)
        session.flush()
        for day_offset in range(7):
            log_date = week_start_for(today) + timedelta(days=day_offset)
            for habit_index, habit in enumerate(habits):
                if habit.id is not None and (day_offset + habit_index) % 3 != 0:
                    session.add(HabitLog(habit_id=habit.id, log_date=log_date, completed=True))
        created["habits"] = 8
    else:
        habits = list(session.exec(select(Habit).where(Habit.name.like(f"{SPEED_PREFIX}%"))).all())

    if session.exec(select(ReviewItem).where(ReviewItem.title.like(f"{SPEED_PREFIX}%"))).first() is None:
        for index in range(50):
            severity = "critical" if index % 17 == 0 else "important" if index % 5 == 0 else "info"
            session.add(
                ReviewItem(
                    title=f"{SPEED_PREFIX} Review item {index + 1}",
                    description="Synthetic review item for Today load timing.",
                    source_module="planner" if index % 2 else "system",
                    severity=severity,
                    status="open",
                    priority_score=100 - index,
                    action_url="/review",
                )
            )
        created["review_items"] = 50

    if session.exec(select(Reminder).where(Reminder.title.like(f"{SPEED_PREFIX}%"))).first() is None:
        now = datetime.now(timezone.utc)
        for index in range(30):
            session.add(
                Reminder(
                    title=f"{SPEED_PREFIX} Reminder {index + 1}",
                    description="Synthetic reminder for Today load timing.",
                    source_module="demo" if index % 4 else "system",
                    reminder_type="time_based",
                    trigger_at=now + timedelta(hours=index - 10),
                    due_at=now + timedelta(hours=index - 5),
                    priority="high" if index % 8 == 0 else "medium",
                    status="pending",
                    category="speed-audit",
                    action_url="/reminders",
                )
            )
        created["reminders"] = 30

    if session.exec(select(TimeBlock).where(TimeBlock.title.like(f"{SPEED_PREFIX}%"))).first() is None:
        start = week_start_for(today) - timedelta(days=14)
        for day_offset in range(28):
            block_date = start + timedelta(days=day_offset)
            for index, hour in enumerate((9, 13, 18)):
                session.add(
                    TimeBlock(
                        title=f"{SPEED_PREFIX} Block {day_offset + 1}.{index + 1}",
                        category=["admin", "meals", "fitness"][index],
                        date=block_date,
                        day_of_week=block_date.weekday(),
                        start_time=time(hour, 0),
                        end_time=time(hour, 45 if index == 0 else 30),
                        estimated_minutes=45 if index == 0 else 30,
                        priority="medium",
                        rigidity="flexible",
                        source_type="speed_audit",
                        status="scheduled",
                    )
                )
        created["time_blocks"] = 84

    if session.exec(select(ScheduleRequest).where(ScheduleRequest.title.like(f"{SPEED_PREFIX}%"))).first() is None:
        for index in range(12):
            session.add(
                ScheduleRequest(
                    title=f"{SPEED_PREFIX} Request {index + 1}",
                    description="Synthetic schedule request for Today load timing.",
                    source_module="planner",
                    requested_category="admin",
                    estimated_minutes=30 + (index % 3) * 15,
                    priority="medium",
                    rigidity="flexible",
                    earliest_date=today,
                    latest_date=today + timedelta(days=7),
                    status="pending" if index % 3 else "scheduled",
                )
            )
        created["schedule_requests"] = 12

    if session.exec(select(ScheduleConflict).where(ScheduleConflict.title.like(f"{SPEED_PREFIX}%"))).first() is None:
        for index in range(6):
            session.add(
                ScheduleConflict(
                    date=today + timedelta(days=index % 3),
                    conflict_type="overlap",
                    severity="warning",
                    title=f"{SPEED_PREFIX} Conflict {index + 1}",
                    description="Synthetic conflict for Today load timing.",
                    source_module="planner",
                    status="open",
                )
            )
        created["schedule_conflicts"] = 6

    if session.exec(select(WeeklyReview).where(WeeklyReview.summary.like(f"{SPEED_PREFIX}%"))).first() is None:
        start = week_start_for(today)
        session.add(
            WeeklyReview(
                week_start=start,
                week_start_date=start,
                week_end_date=start + timedelta(days=6),
                status="draft",
                summary=f"{SPEED_PREFIX} Synthetic weekly review summary.",
                reflection="Synthetic reflection for Today load timing.",
                priorities_next_week="Synthetic priority list.",
            )
        )
        created["weekly_reviews"] = 1

    session.commit()
    return created
