from __future__ import annotations

from collections.abc import Generator
from datetime import date, time, timedelta

import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.models import AuditLog, ReviewItem, ScheduleConflict, ScheduleRequestCreate, TimeBlock, utc_now
from app.main import generate_week_schedule
from app.scheduling.conflict_detection import detect_schedule_conflicts, resolve_conflict
from app.scheduling import planner_engine
from app.scheduling.planner_engine import process_pending_requests
from app.scheduling.schedule_requests import cancel_schedule_request, convert_request_to_time_block, create_finance_review_request, create_schedule_request
from app.scheduling.seed import seed_default_scheduling_data


@pytest.fixture
def session() -> Generator[Session, None, None]:
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(test_engine)
    with Session(test_engine) as db_session:
        seed_default_scheduling_data(db_session)
        yield db_session


def add_block(
    session: Session,
    *,
    title: str,
    target_date: date = date(2026, 5, 11),
    start_time: time = time(13, 0),
    end_time: time = time(14, 0),
    category: str = "admin",
    rigidity: str = "fixed",
    status: str = "scheduled",
) -> TimeBlock:
    block = TimeBlock(
        title=title,
        category=category,
        date=target_date,
        day_of_week=target_date.weekday(),
        start_time=start_time,
        end_time=end_time,
        estimated_minutes=(end_time.hour * 60 + end_time.minute) - (start_time.hour * 60 + start_time.minute),
        priority="medium",
        rigidity=rigidity,
        recurrence="none",
        status=status,
    )
    session.add(block)
    session.commit()
    session.refresh(block)
    return block


def test_creating_schedule_request(session: Session) -> None:
    request = create_schedule_request(
        session,
        ScheduleRequestCreate(
            title="Plan coding block",
            source_module="planner",
            requested_category="coding",
            estimated_minutes=60,
            priority="high",
        ),
    )

    assert request.id is not None
    assert request.status == "pending"
    audit = session.exec(select(AuditLog).where(AuditLog.action == "create_schedule_request")).first()
    assert audit is not None


def test_converting_schedule_request_to_time_block(session: Session) -> None:
    request = create_schedule_request(
        session,
        ScheduleRequestCreate(title="Finance review", source_module="finance", requested_category="finance", estimated_minutes=30),
    )

    block = convert_request_to_time_block(session, request, target_date=date(2026, 5, 11), start_time=time(19, 0), end_time=time(19, 30))

    session.refresh(request)
    assert block.source_schedule_request_id == request.id
    assert request.status == "scheduled"
    assert request.generated_time_block_id == block.id


def test_planner_engine_avoids_overlap(session: Session) -> None:
    target = date(2026, 5, 11)
    add_block(session, title="Fixed meeting", target_date=target, start_time=time(13, 0), end_time=time(14, 0), category="work")
    request = create_schedule_request(
        session,
        ScheduleRequestCreate(
            title="Study algorithms",
            source_module="planner",
            requested_category="coding",
            estimated_minutes=60,
            priority="high",
            earliest_date=target,
            latest_date=target,
        ),
    )

    process_pending_requests(session, start_date=target, end_date=target)

    session.refresh(request)
    block = session.get(TimeBlock, request.generated_time_block_id)
    assert block is not None
    assert block.start_time >= time(14, 0)


def test_generate_week_preserves_google_synced_blocks_without_request_link(session: Session) -> None:
    target = date(2026, 5, 12)
    block = TimeBlock(
        title="Upper A",
        category="fitness",
        source_type="RunningWorkout",
        source_id=123,
        date=target,
        day_of_week=target.weekday(),
        start_time=time(18, 0),
        end_time=time(19, 0),
        estimated_minutes=60,
        priority="high",
        rigidity="anchored",
        recurrence="none",
        status="scheduled",
        sync_to_google_calendar=True,
        google_sync_status="synced",
        google_calendar_event_id="google-event-123",
    )
    session.add(block)
    session.commit()
    session.refresh(block)

    week = generate_week_schedule(session, target)
    preserved = session.get(TimeBlock, block.id)
    week_blocks = [time_block for day in week.days for time_block in day.time_blocks]

    assert preserved is not None
    assert any(time_block.id == block.id for time_block in week_blocks)


def test_planner_engine_ignores_inactive_time_blocks_when_scheduling(session: Session) -> None:
    target = date(2026, 5, 11)
    add_block(session, title="Skipped private calendar block", target_date=target, start_time=time(13, 0), end_time=time(14, 0), category="calendar", status="skipped")
    request = create_schedule_request(
        session,
        ScheduleRequestCreate(
            title="Study algorithms",
            source_module="planner",
            requested_category="coding",
            estimated_minutes=60,
            priority="high",
            earliest_date=target,
            latest_date=target,
        ),
    )

    process_pending_requests(session, start_date=target, end_date=target)

    session.refresh(request)
    block = session.get(TimeBlock, request.generated_time_block_id)
    assert block is not None
    assert block.start_time == time(13, 0)


def test_detecting_overlapping_time_blocks(session: Session) -> None:
    target = date(2026, 5, 11)
    add_block(session, title="Block one", target_date=target, start_time=time(10, 0), end_time=time(11, 0))
    add_block(session, title="Block two", target_date=target, start_time=time(10, 30), end_time=time(11, 30))

    conflicts = detect_schedule_conflicts(session, start_date=target, end_date=target)

    assert any(conflict.conflict_type == "overlap" for conflict in conflicts)


def test_conflict_detection_ignores_inactive_time_blocks(session: Session) -> None:
    target = date(2026, 5, 11)
    add_block(session, title="Hidden private calendar block", target_date=target, start_time=time(10, 0), end_time=time(11, 0), status="skipped")
    add_block(session, title="Actual work block", target_date=target, start_time=time(10, 30), end_time=time(11, 30))

    conflicts = detect_schedule_conflicts(session, start_date=target, end_date=target)

    assert not any(conflict.conflict_type == "overlap" for conflict in conflicts)


def test_detecting_overbooked_day(session: Session) -> None:
    target = date(2026, 5, 11)
    for index in range(7):
        start_hour = 6 + index * 2
        add_block(
            session,
            title=f"Admin block {index}",
            target_date=target,
            start_time=time(start_hour, 0),
            end_time=time(start_hour + 1, 30),
            category="project",
            rigidity="anchored",
        )

    conflicts = detect_schedule_conflicts(session, start_date=target, end_date=target)

    assert any(conflict.conflict_type == "overbooked_day" for conflict in conflicts)


def test_respecting_category_load_limits(session: Session) -> None:
    target = date(2026, 5, 11)
    request = create_schedule_request(
        session,
        ScheduleRequestCreate(
            title="Long admin session",
            source_module="planner",
            requested_category="admin",
            estimated_minutes=90,
            earliest_date=target,
            latest_date=target,
            priority="high",
        ),
    )

    result = process_pending_requests(session, start_date=target, end_date=target)

    session.refresh(request)
    assert request.status == "pending"
    assert result.conflicts


def test_process_pending_turns_overlap_write_failure_into_conflict(session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    target = date(2026, 5, 11)
    request = create_schedule_request(
        session,
        ScheduleRequestCreate(
            title="Moveable task",
            source_module="planner",
            requested_category="admin",
            estimated_minutes=30,
            earliest_date=target,
            latest_date=target,
            priority="high",
        ),
    )

    def fail_conversion(*args, **kwargs):  # type: ignore[no-untyped-def]
        raise ValueError("Requested time overlaps with Work shift (09:00-10:00)")

    monkeypatch.setattr(planner_engine, "convert_request_to_time_block", fail_conversion)

    result = process_pending_requests(session, start_date=target, end_date=target)

    session.refresh(request)
    assert request.status == "pending"
    assert result.scheduled_requests == []
    assert any("Work shift" in conflict.description for conflict in result.conflicts)
    review = session.exec(
        select(ReviewItem).where(
            ReviewItem.source_module == "scheduling",
            ReviewItem.source_object_type == "schedule_request",
            ReviewItem.source_object_id == request.id,
            ReviewItem.status == "open",
        )
    ).first()
    assert review is not None


def test_creating_review_item_for_critical_conflict(session: Session) -> None:
    target = date(2026, 5, 11)
    add_block(session, title="Fixed one", target_date=target, start_time=time(10, 0), end_time=time(11, 0), rigidity="fixed")
    add_block(session, title="Fixed two", target_date=target, start_time=time(10, 30), end_time=time(11, 30), rigidity="fixed")

    conflicts = detect_schedule_conflicts(session, start_date=target, end_date=target)

    critical = next(conflict for conflict in conflicts if conflict.conflict_type == "overlap")
    review = session.exec(
        select(ReviewItem).where(
            ReviewItem.source_module == "scheduling",
            ReviewItem.source_object_type == "schedule_conflict",
            ReviewItem.source_object_id == critical.id,
            ReviewItem.status == "open",
        )
    ).first()
    assert critical.severity == "critical"
    assert review is not None


def test_resolving_conflict(session: Session) -> None:
    target = date(2026, 5, 11)
    add_block(session, title="Fixed one", target_date=target, start_time=time(10, 0), end_time=time(11, 0), rigidity="fixed")
    add_block(session, title="Fixed two", target_date=target, start_time=time(10, 30), end_time=time(11, 30), rigidity="fixed")
    conflict = next(conflict for conflict in detect_schedule_conflicts(session, start_date=target, end_date=target) if conflict.conflict_type == "overlap")

    resolved = resolve_conflict(session, conflict)

    assert resolved.status == "resolved"
    assert resolved.resolved_at is not None


def test_stale_request_detection(session: Session) -> None:
    request = create_schedule_request(
        session,
        ScheduleRequestCreate(title="Old request", source_module="planner", requested_category="admin", estimated_minutes=30),
    )
    request.created_at = utc_now() - timedelta(days=20)
    session.add(request)
    session.commit()

    conflicts = detect_schedule_conflicts(session, stale_days=14)

    assert any(conflict.conflict_type == "stale_schedule_request" for conflict in conflicts)


def test_energy_profile_preference(session: Session) -> None:
    target = date(2026, 5, 11)
    request = create_schedule_request(
        session,
        ScheduleRequestCreate(
            title="Deep coding",
            source_module="planner",
            requested_category="coding",
            estimated_minutes=60,
            priority="high",
            earliest_date=target,
            latest_date=target,
        ),
    )

    process_pending_requests(session, start_date=target, end_date=target)

    session.refresh(request)
    block = session.get(TimeBlock, request.generated_time_block_id)
    assert block is not None
    assert block.start_time == time(13, 0)


def test_module_hook_creates_valid_schedule_request(session: Session) -> None:
    request = create_finance_review_request(session, latest_date=date(2026, 5, 17))

    assert request.source_module == "finance"
    assert request.requested_category == "finance"
    assert request.status == "pending"


def test_weekly_recurring_request_generates_two_planning_weeks(session: Session) -> None:
    request = create_schedule_request(
        session,
        ScheduleRequestCreate(
            title="Gym session",
            source_module="fitness",
            requested_category="coding",
            estimated_minutes=45,
            earliest_date=date(2026, 5, 11),
            latest_date=None,
            preferred_time_of_day="morning",
            recurrence_rule="FREQ=WEEKLY;BYDAY=MO,WE,FR",
        ),
    )

    process_pending_requests(session, start_date=date(2026, 5, 11), end_date=date(2026, 5, 17))

    session.refresh(request)
    blocks = list(session.exec(select(TimeBlock).where(TimeBlock.source_schedule_request_id == request.id).order_by(TimeBlock.date)).all())
    assert request.status == "pending"
    assert [block.date for block in blocks] == [
        date(2026, 5, 11),
        date(2026, 5, 13),
        date(2026, 5, 15),
        date(2026, 5, 18),
        date(2026, 5, 20),
        date(2026, 5, 22),
    ]
    assert all(block.recurrence == "FREQ=WEEKLY;BYDAY=MO,WE,FR" for block in blocks)


def test_skipping_one_recurring_instance_does_not_break_future_recurrence(session: Session) -> None:
    request = create_schedule_request(
        session,
        ScheduleRequestCreate(
            title="Mobility work",
            source_module="fitness",
            requested_category="coding",
            estimated_minutes=30,
            earliest_date=date(2026, 5, 11),
            recurrence_rule="FREQ=WEEKLY;BYDAY=MO,WE,FR",
        ),
    )
    process_pending_requests(session, start_date=date(2026, 5, 11), end_date=date(2026, 5, 17))
    skipped = session.exec(select(TimeBlock).where(TimeBlock.source_schedule_request_id == request.id, TimeBlock.date == date(2026, 5, 13))).one()
    skipped.status = "skipped"
    session.add(skipped)
    session.commit()

    process_pending_requests(session, start_date=date(2026, 5, 18), end_date=date(2026, 5, 24))

    session.refresh(skipped)
    blocks = list(session.exec(select(TimeBlock).where(TimeBlock.source_schedule_request_id == request.id).order_by(TimeBlock.date)).all())
    assert skipped.status == "skipped"
    assert [block.date for block in blocks].count(date(2026, 5, 13)) == 1
    assert date(2026, 5, 25) in {block.date for block in blocks}
    assert date(2026, 5, 27) in {block.date for block in blocks}
    assert date(2026, 5, 29) in {block.date for block in blocks}


def test_cancelling_recurring_parent_stops_future_placements(session: Session) -> None:
    request = create_schedule_request(
        session,
        ScheduleRequestCreate(
            title="Standing planning block",
            source_module="planner",
            requested_category="coding",
            estimated_minutes=30,
            earliest_date=date(2026, 5, 11),
            recurrence_rule="FREQ=WEEKLY;BYDAY=MO",
        ),
    )
    process_pending_requests(session, start_date=date(2026, 5, 11), end_date=date(2026, 5, 17))
    before_count = len(session.exec(select(TimeBlock).where(TimeBlock.source_schedule_request_id == request.id)).all())

    cancel_schedule_request(session, request)
    process_pending_requests(session, start_date=date(2026, 5, 18), end_date=date(2026, 5, 24))

    after_count = len(session.exec(select(TimeBlock).where(TimeBlock.source_schedule_request_id == request.id)).all())
    assert after_count == before_count


def test_completed_recurring_instances_stay_in_history(session: Session) -> None:
    request = create_schedule_request(
        session,
        ScheduleRequestCreate(
            title="Review notes",
            source_module="planner",
            requested_category="coding",
            estimated_minutes=30,
            earliest_date=date(2026, 5, 11),
            recurrence_rule="FREQ=DAILY",
        ),
    )
    process_pending_requests(session, start_date=date(2026, 5, 11), end_date=date(2026, 5, 11))
    completed = session.exec(select(TimeBlock).where(TimeBlock.source_schedule_request_id == request.id, TimeBlock.date == date(2026, 5, 11))).one()
    completed.status = "completed"
    session.add(completed)
    session.commit()

    process_pending_requests(session, start_date=date(2026, 5, 11), end_date=date(2026, 5, 17))

    session.refresh(completed)
    blocks = list(session.exec(select(TimeBlock).where(TimeBlock.source_schedule_request_id == request.id).order_by(TimeBlock.date)).all())
    assert completed.status == "completed"
    assert [block.date for block in blocks].count(date(2026, 5, 11)) == 1
