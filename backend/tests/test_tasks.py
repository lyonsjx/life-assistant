from collections.abc import Generator
from datetime import date, time, timedelta

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.database import get_session
from app.fitness.scheduling_hooks import create_lifting_schedule_request
from app.main import app, build_schedule_week, generate_week_schedule, seed_default_schedule_data, update_time_block
from app.models import LiftingWorkout, ReviewItem, ScheduleConflict, ScheduleRequest, ScheduleTemplate, TimeBlock, TimeBlockUpdate
from app.scheduling.schedule_requests import convert_request_to_time_block


@pytest.fixture
def client() -> Generator[TestClient, None, None]:
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(test_engine)
    with Session(test_engine) as session:
        seed_default_schedule_data(session)

    def get_test_session() -> Generator[Session, None, None]:
        with Session(test_engine) as session:
            yield session

    app.dependency_overrides[get_session] = get_test_session
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def test_health_check(client: TestClient) -> None:
    response = client.get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_convert_one_off_request_reuses_its_existing_time_block(client: TestClient) -> None:
    target_date = date.today() + timedelta(days=120)
    with Session(client.app.state.test_engine) as session:
        request = ScheduleRequest(
            title="One-off planning task",
            source_module="planner",
            source_object_type="action_item",
            source_object_id=9876,
            requested_category="planning",
            estimated_minutes=30,
            earliest_date=target_date,
            latest_date=target_date,
            status="pending",
        )
        session.add(request)
        session.commit()
        session.refresh(request)

        first = convert_request_to_time_block(
            session,
            request,
            target_date=target_date,
            start_time=time(13, 0),
            end_time=time(13, 30),
        )
        second = convert_request_to_time_block(
            session,
            request,
            target_date=target_date,
            start_time=time(13, 0),
            end_time=time(13, 30),
        )

        blocks = session.exec(
            select(TimeBlock).where(TimeBlock.source_schedule_request_id == request.id)
        ).all()
        assert first.id == second.id
        assert len(blocks) == 1


def test_task_crud_flow(client: TestClient) -> None:
    created = client.post(
        "/tasks",
        json={
            "title": "Plan the week",
            "description": "Choose the first three useful tasks.",
            "priority": "high",
            "area": "planning",
        },
    )
    assert created.status_code == 201
    task = created.json()
    assert task["id"]
    assert task["title"] == "Plan the week"

    listed = client.get("/tasks")
    assert listed.status_code == 200
    assert any(item["id"] == task["id"] for item in listed.json())

    patched = client.patch(f"/tasks/{task['id']}", json={"status": "completed"})
    assert patched.status_code == 200
    assert patched.json()["completed_at"] is not None

    deleted = client.delete(f"/tasks/{task['id']}")
    assert deleted.status_code == 204


def test_inbox_crud_flow(client: TestClient) -> None:
    created = client.post(
        "/inbox",
        json={
            "content": "Remember to sort the utility bill email",
            "item_type": "note",
        },
    )
    assert created.status_code == 201
    item = created.json()
    assert item["id"]
    assert item["content"] == "Remember to sort the utility bill email"
    assert item["status"] == "unprocessed"
    assert item["processed_at"] is None

    listed = client.get("/inbox")
    assert listed.status_code == 200
    assert any(inbox_item["id"] == item["id"] for inbox_item in listed.json())

    patched = client.patch(f"/inbox/{item['id']}", json={"status": "processed"})
    assert patched.status_code == 200
    assert patched.json()["processed_at"] is not None

    deleted = client.delete(f"/inbox/{item['id']}")
    assert deleted.status_code == 204


def test_habit_creation_and_weekly_logging_flow(client: TestClient) -> None:
    created = client.post(
        "/habits",
        json={
            "name": "Walk outside",
            "description": "Short daily walk",
            "area": "health",
        },
    )
    assert created.status_code == 201
    habit = created.json()
    assert habit["id"]
    assert habit["name"] == "Walk outside"
    assert habit["frequency"] == "daily"

    listed = client.get("/habits")
    assert listed.status_code == 200
    assert any(item["id"] == habit["id"] for item in listed.json())

    today = date.today().isoformat()
    logged = client.post(f"/habits/{habit['id']}/logs", json={"log_date": today, "completed": True})
    assert logged.status_code == 201
    habit_log = logged.json()
    assert habit_log["habit_id"] == habit["id"]
    assert habit_log["log_date"] == today
    assert habit_log["completed"] is True

    week_logs = client.get("/habit-logs/week")
    assert week_logs.status_code == 200
    assert any(item["habit_id"] == habit["id"] and item["log_date"] == today for item in week_logs.json())


def test_weekly_review_summary_and_reflection_flow(client: TestClient) -> None:
    completed_task = client.post("/tasks", json={"title": "Finish budget", "status": "completed"})
    overdue_task = client.post(
        "/tasks",
        json={
            "title": "Renew library card",
            "due_date": (date.today() - timedelta(days=1)).isoformat(),
        },
    )
    inbox_item = client.post("/inbox", json={"content": "Capture renewal link", "item_type": "link"})
    habit = client.post("/habits", json={"name": "Read"})

    assert completed_task.status_code == 201
    assert overdue_task.status_code == 201
    assert inbox_item.status_code == 201
    assert habit.status_code == 201

    habit_id = habit.json()["id"]
    habit_log = client.post(
        f"/habits/{habit_id}/logs",
        json={"log_date": date.today().isoformat(), "completed": True},
    )
    assert habit_log.status_code == 201

    summary_response = client.get("/weekly-review")
    assert summary_response.status_code == 200
    summary = summary_response.json()
    assert any(task["title"] == "Finish budget" for task in summary["tasks_completed"])
    assert any(task["title"] == "Renew library card" for task in summary["tasks_overdue"])
    assert any(item["content"] == "Capture renewal link" for item in summary["inbox_items_captured"])
    assert any(item["habit_name"] == "Read" and item["completed_count"] == 1 for item in summary["habit_completion_counts"])

    saved_review = client.post(
        "/weekly-reviews",
        json={
            "reflection": "A steady week with useful cleanup.",
            "priorities_next_week": "Keep the morning routine small.",
        },
    )
    assert saved_review.status_code == 201
    assert saved_review.json()["reflection"] == "A steady week with useful cleanup."


def test_schedule_generation_and_block_edit_flow(client: TestClient) -> None:
    routines = client.get("/routines")
    templates = client.get("/schedule-templates")
    assert routines.status_code == 200
    assert templates.status_code == 200
    assert len(routines.json()) >= 7
    assert any(template["title"] == "Sleep" for template in templates.json())

    routine = client.post(
        "/routines",
        json={
            "title": "Mobility",
            "category": "training",
            "day_of_week": date.today().weekday(),
            "start_time": "15:00",
            "end_time": "15:20",
            "estimated_minutes": 20,
            "priority": "medium",
            "rigidity": "anchored",
            "recurrence": "weekly",
            "status": "active",
        },
    )
    assert routine.status_code == 201
    routine_id = routine.json()["id"]

    patched_routine = client.patch(f"/routines/{routine_id}", json={"title": "Mobility work"})
    assert patched_routine.status_code == 200
    assert patched_routine.json()["title"] == "Mobility work"

    created_task = client.post("/tasks", json={"title": "Draft agenda", "priority": "high"})
    assert created_task.status_code == 201
    bill = client.post(
        "/finance/bills",
        json={
            "name": "Internet",
            "amount": 75,
            "due_day": date.today().day,
            "frequency": "monthly",
            "reminder_days_before": 0,
        },
    )
    assert bill.status_code == 201

    generated = client.post("/schedule/generate-week", json={"week_start": date.today().isoformat()})
    assert generated.status_code == 201
    schedule = generated.json()
    blocks = [block for day in schedule["days"] for block in day["time_blocks"]]
    assert any(block["source_type"] == "task" and block["title"] == "Draft agenda" for block in blocks)
    assert any(block["source_type"] == "routine" and block["title"] == "Mobility work" for block in blocks)
    assert any(block["source_type"] == "bill" and block["title"] == "Bill reminder: Internet" for block in blocks)

    for day in schedule["days"]:
        day_blocks = sorted(day["time_blocks"], key=lambda block: block["start_time"])
        for first, second in zip(day_blocks, day_blocks[1:]):
            assert first["end_time"] <= second["start_time"]

    first_block = blocks[0]
    updated_block = client.patch(f"/time-blocks/{first_block['id']}", json={"status": "skipped"})
    assert updated_block.status_code == 200
    assert updated_block.json()["status"] == "skipped"

    generated_day = client.post("/schedule/generate-day", json={"date": date.today().isoformat()})
    assert generated_day.status_code == 201
    assert generated_day.json()["date"] == date.today().isoformat()

    template = client.post(
        "/schedule-templates",
        json={
            "title": "Focus anchor",
            "category": "deep work",
            "day_of_week": date.today().weekday(),
            "start_time": "13:00",
            "end_time": "14:00",
            "estimated_minutes": 60,
            "priority": "high",
            "rigidity": "fixed",
            "recurrence": "weekly",
            "status": "active",
        },
    )
    assert template.status_code == 201

    deleted_routine = client.delete(f"/routines/{routine_id}")
    assert deleted_routine.status_code == 204


def test_default_sleep_templates_follow_work_nights(client: TestClient) -> None:
    response = client.get("/schedule-templates")

    assert response.status_code == 200
    sleep_by_day = {
        template["day_of_week"]: template
        for template in response.json()
        if template["title"] == "Sleep" and template["category"] == "rest"
    }
    assert sleep_by_day[3]["start_time"].startswith("00:00")
    assert sleep_by_day[3]["end_time"].startswith("09:30")
    assert sleep_by_day[4]["start_time"].startswith("04:00")
    assert sleep_by_day[4]["end_time"].startswith("11:30")
    assert sleep_by_day[6]["start_time"].startswith("04:00")
    assert sleep_by_day[6]["end_time"].startswith("11:30")


def test_schedule_week_materializes_default_sleep_blocks(client: TestClient) -> None:
    response = client.get("/schedule/week", params={"week_start": "2026-05-11"})

    assert response.status_code == 200
    blocks = [block for day in response.json()["days"] for block in day["time_blocks"]]
    sleep_by_date = {block["date"]: block for block in blocks if block["title"] == "Sleep" and block["category"] == "rest"}
    assert len(sleep_by_date) == 7
    assert sleep_by_date["2026-05-11"]["start_time"].startswith("00:00")
    assert sleep_by_date["2026-05-11"]["end_time"].startswith("09:30")
    assert sleep_by_date["2026-05-15"]["start_time"].startswith("04:00")
    assert sleep_by_date["2026-05-17"]["end_time"].startswith("11:30")


def test_schedule_week_read_reconciles_stale_sleep_blocks() -> None:
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(test_engine)
    with Session(test_engine) as session:
        seed_default_schedule_data(session)
        build_schedule_week(session, date(2026, 5, 4))
        sunday_sleep = session.exec(
            select(TimeBlock).where(TimeBlock.title == "Sleep", TimeBlock.category == "rest", TimeBlock.date == date(2026, 5, 10))
        ).one()
        sunday_sleep.start_time = time(0, 0)
        sunday_sleep.end_time = time(9, 30)
        sunday_sleep.estimated_minutes = 570
        session.add(sunday_sleep)
        session.commit()

        build_schedule_week(session, date(2026, 5, 4))

        session.refresh(sunday_sleep)
        assert sunday_sleep.start_time == time(4, 0)
        assert sunday_sleep.end_time == time(11, 30)
        assert sunday_sleep.estimated_minutes == 450


def test_schedule_week_read_reconciles_anchor_generated_sleep_blocks() -> None:
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(test_engine)
    with Session(test_engine) as session:
        session.add(
            TimeBlock(
                title="Sleep",
                category="sleep",
                day_of_week=6,
                date=date(2026, 5, 10),
                start_time=time(0, 0),
                end_time=time(9, 30),
                estimated_minutes=570,
                priority="high",
                rigidity="fixed",
                recurrence="weekly",
                status="scheduled",
                source_type="schedule_template",
            )
        )
        session.commit()

        build_schedule_week(session, date(2026, 5, 4))

        sunday_sleep = session.exec(select(TimeBlock).where(TimeBlock.title == "Sleep", TimeBlock.category == "sleep")).one()
        assert sunday_sleep.start_time == time(4, 0)
        assert sunday_sleep.end_time == time(11, 30)
        assert sunday_sleep.estimated_minutes == 450


def test_seed_reconciles_old_default_sleep_templates() -> None:
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(test_engine)
    with Session(test_engine) as session:
        session.add_all(
            [
                ScheduleTemplate(
                    title="Sleep",
                    category="rest",
                    day_of_week=3,
                    start_time=time(4, 0),
                    end_time=time(11, 30),
                    estimated_minutes=450,
                    priority="high",
                    rigidity="fixed",
                    recurrence="weekly",
                ),
                ScheduleTemplate(
                    title="AM routine",
                    category="routine",
                    day_of_week=3,
                    start_time=time(11, 30),
                    end_time=time(12, 0),
                    estimated_minutes=30,
                    priority="high",
                    rigidity="fixed",
                    recurrence="weekly",
                ),
                ScheduleTemplate(
                    title="Sleep",
                    category="rest",
                    day_of_week=6,
                    start_time=time(0, 0),
                    end_time=time(9, 30),
                    estimated_minutes=570,
                    priority="high",
                    rigidity="fixed",
                    recurrence="weekly",
                ),
            ]
        )
        session.commit()

        seed_default_schedule_data(session)

        thursday_sleep = session.exec(
            select(ScheduleTemplate).where(ScheduleTemplate.title == "Sleep", ScheduleTemplate.category == "rest", ScheduleTemplate.day_of_week == 3)
        ).one()
        thursday_routine = session.exec(
            select(ScheduleTemplate).where(ScheduleTemplate.title == "AM routine", ScheduleTemplate.category == "routine", ScheduleTemplate.day_of_week == 3)
        ).one()
        sunday_sleep = session.exec(
            select(ScheduleTemplate).where(ScheduleTemplate.title == "Sleep", ScheduleTemplate.category == "rest", ScheduleTemplate.day_of_week == 6)
        ).one()

        assert thursday_sleep.start_time == time(0, 0)
        assert thursday_sleep.end_time == time(9, 30)
        assert thursday_routine.start_time == time(9, 30)
        assert thursday_routine.end_time == time(10, 0)
        assert sunday_sleep.start_time == time(4, 0)
        assert sunday_sleep.end_time == time(11, 30)


def test_generate_week_preserves_imported_google_calendar_blocks() -> None:
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(test_engine)
    with Session(test_engine) as session:
        seed_default_schedule_data(session)
        google_block = TimeBlock(
            title="Lumps",
            category="calendar",
            day_of_week=4,
            date=date(2026, 5, 15),
            start_time=time(22, 0),
            end_time=time(23, 59),
            estimated_minutes=119,
            priority="medium",
            rigidity="fixed",
            recurrence="none",
            status="scheduled",
            source_type="google_calendar",
            google_calendar_event_id="lumps-1",
        )
        session.add(google_block)
        session.commit()
        session.refresh(google_block)

        generate_week_schedule(session, date(2026, 5, 11))

        preserved = session.get(TimeBlock, google_block.id)
        assert preserved is not None
        assert preserved.title == "Lumps"
        assert preserved.source_type == "google_calendar"


def test_schedule_read_hides_orphaned_private_google_placeholder_blocks_without_rewriting_calendar_data() -> None:
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(test_engine)
    with Session(test_engine) as session:
        seed_default_schedule_data(session)
        private_block = TimeBlock(
            title="Private event: james.lyons@torontomu.ca",
            category="calendar",
            day_of_week=0,
            date=date(2026, 5, 11),
            start_time=time(9, 0),
            end_time=time(10, 0),
            estimated_minutes=60,
            priority="medium",
            rigidity="fixed",
            recurrence="none",
            status="scheduled",
            source_type="google_calendar",
            google_sync_status="imported",
            google_calendar_event_id="private-old-1",
        )
        session.add(private_block)
        session.commit()
        session.refresh(private_block)

        week = build_schedule_week(session, date(2026, 5, 11))

        session.refresh(private_block)
        # Planner reads stay fast and side-effect free; the explicit calendar
        # cleanup route performs archival when the user changes import filters.
        assert private_block.status == "scheduled"
        assert all(block.title != "Private event: james.lyons@torontomu.ca" for day in week.days for block in day.time_blocks)


def test_schedule_week_only_runs_week_wide_template_maintenance_once(monkeypatch: pytest.MonkeyPatch) -> None:
    import app.main as main_module

    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(test_engine)
    with Session(test_engine) as session:
        seed_default_schedule_data(session)
        original = main_module.ensure_schedule_template_blocks_for_week
        calls = 0

        def counted_ensure(current_session: Session, requested_week_start: date) -> None:
            nonlocal calls
            calls += 1
            original(current_session, requested_week_start)

        monkeypatch.setattr(main_module, "ensure_schedule_template_blocks_for_week", counted_ensure)
        main_module.build_schedule_week(session, date(2026, 5, 11))

        assert calls == 1


def test_status_only_skip_allows_existing_overlapping_time_block() -> None:
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(test_engine)
    with Session(test_engine) as session:
        block = TimeBlock(
            title="Private event: james.lyons@torontomu.ca",
            category="calendar",
            day_of_week=0,
            date=date(2026, 5, 11),
            start_time=time(9, 0),
            end_time=time(10, 0),
            estimated_minutes=60,
            priority="medium",
            rigidity="fixed",
            recurrence="none",
            status="scheduled",
            source_type="google_calendar",
            google_sync_status="imported",
            google_calendar_event_id="private-old-2",
        )
        overlap = TimeBlock(
            title="Work shift",
            category="work",
            day_of_week=0,
            date=date(2026, 5, 11),
            start_time=time(9, 30),
            end_time=time(10, 30),
            estimated_minutes=60,
            priority="medium",
            rigidity="fixed",
            recurrence="none",
            status="scheduled",
        )
        session.add(block)
        session.add(overlap)
        session.commit()
        session.refresh(block)

        updated = update_time_block(block.id or 0, TimeBlockUpdate(status="skipped"), session)

        assert updated.status == "skipped"
        assert updated.google_sync_status == "hidden"
        assert updated.google_sync_error == "Hidden by user in Life Assistant"


def test_status_only_skip_allows_old_overnight_block_shape() -> None:
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(test_engine)
    with Session(test_engine) as session:
        block = TimeBlock(
            title="Late work carryover",
            category="calendar",
            day_of_week=4,
            date=date(2026, 5, 15),
            start_time=time(22, 0),
            end_time=time(3, 30),
            estimated_minutes=330,
            priority="medium",
            rigidity="fixed",
            recurrence="none",
            status="scheduled",
            source_type="google_calendar",
            google_sync_status="imported",
            google_calendar_event_id="overnight-old-shape",
        )
        session.add(block)
        session.commit()
        session.refresh(block)

        updated = update_time_block(block.id or 0, TimeBlockUpdate(status="skipped"), session)

        assert updated.status == "skipped"
        assert updated.google_sync_status == "hidden"


def test_hiding_time_block_resolves_related_conflict_and_review_item() -> None:
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(test_engine)
    with Session(test_engine) as session:
        block = TimeBlock(
            title="Private event: james.lyons@torontomu.ca",
            category="calendar",
            day_of_week=0,
            date=date(2026, 5, 11),
            start_time=time(9, 0),
            end_time=time(10, 0),
            estimated_minutes=60,
            priority="medium",
            rigidity="fixed",
            recurrence="none",
            status="scheduled",
            source_type="google_calendar",
            google_sync_status="imported",
            google_calendar_event_id="private-old-3",
        )
        session.add(block)
        session.commit()
        session.refresh(block)

        conflict = ScheduleConflict(
            date=block.date,
            conflict_type="overlap",
            severity="warning",
            title="Private event overlaps with work",
            description="Imported calendar placeholder overlaps with a planned block.",
            source_module="scheduling",
            source_object_type="time_block",
            source_object_id=block.id,
            related_time_block_id=block.id,
            status="open",
        )
        session.add(conflict)
        session.commit()
        session.refresh(conflict)
        review = ReviewItem(
            source_module="scheduling",
            source_object_type="schedule_conflict",
            source_object_id=conflict.id,
            title=conflict.title,
            description=conflict.description,
            severity="warning",
            status="open",
        )
        session.add(review)
        session.commit()
        session.refresh(review)

        updated = update_time_block(block.id or 0, TimeBlockUpdate(status="skipped"), session)

        session.refresh(conflict)
        session.refresh(review)
        assert updated.status == "skipped"
        assert conflict.status == "resolved"
        assert conflict.resolved_at is not None
        assert review.status == "resolved"


def test_schedule_week_hides_inactive_time_blocks() -> None:
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(test_engine)
    with Session(test_engine) as session:
        session.add(
            TimeBlock(
                title="Private Event",
                category="calendar",
                day_of_week=0,
                date=date(2026, 5, 11),
                start_time=time(9, 0),
                end_time=time(10, 0),
                estimated_minutes=60,
                priority="medium",
                rigidity="fixed",
                recurrence="none",
                status="skipped",
                source_type="google_calendar",
                google_sync_status="hidden",
                google_calendar_event_id="private-old-4",
            )
        )
        session.add(
            TimeBlock(
                title="Visible block",
                category="admin",
                day_of_week=0,
                date=date(2026, 5, 11),
                start_time=time(10, 0),
                end_time=time(10, 30),
                estimated_minutes=30,
                priority="medium",
                rigidity="fixed",
                recurrence="none",
                status="scheduled",
            )
        )
        session.commit()

        week = build_schedule_week(session, date(2026, 5, 11))

        titles = [block.title for day in week.days for block in day.time_blocks]
        assert "Visible block" in titles
        assert "Private Event" not in titles


def test_generate_week_ignores_hidden_google_blocks_when_placing_templates() -> None:
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(test_engine)
    with Session(test_engine) as session:
        session.add(
            TimeBlock(
                title="Private Event",
                category="calendar",
                day_of_week=0,
                date=date(2026, 5, 11),
                start_time=time(9, 0),
                end_time=time(10, 0),
                estimated_minutes=60,
                priority="medium",
                rigidity="fixed",
                recurrence="none",
                status="skipped",
                source_type="google_calendar",
                google_sync_status="hidden",
                google_calendar_event_id="private-old-5",
            )
        )
        session.add(
            ScheduleTemplate(
                title="Real 9 AM plan",
                category="admin",
                day_of_week=0,
                start_time=time(9, 0),
                end_time=time(10, 0),
                estimated_minutes=60,
                priority="medium",
                rigidity="fixed",
                recurrence="weekly",
                status="active",
            )
        )
        session.commit()

        week = generate_week_schedule(session, date(2026, 5, 11))

        monday_titles = [block.title for block in week.days[0].time_blocks]
        assert "Real 9 AM plan" in monday_titles
        assert "Private Event" not in monday_titles


def test_seed_reconciles_existing_default_sleep_time_blocks() -> None:
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(test_engine)
    with Session(test_engine) as session:
        session.add_all(
            [
                TimeBlock(
                    title="Sleep",
                    category="rest",
                    day_of_week=3,
                    date=date(2026, 5, 7),
                    start_time=time(4, 0),
                    end_time=time(11, 30),
                    estimated_minutes=450,
                    priority="high",
                    rigidity="fixed",
                    recurrence="weekly",
                    status="scheduled",
                    source_type="schedule_template",
                ),
                TimeBlock(
                    title="Sleep",
                    category="rest",
                    day_of_week=6,
                    date=date(2026, 5, 10),
                    start_time=time(0, 0),
                    end_time=time(9, 30),
                    estimated_minutes=570,
                    priority="high",
                    rigidity="fixed",
                    recurrence="weekly",
                    status="scheduled",
                    source_type="schedule_template",
                ),
            ]
        )
        session.commit()

        seed_default_schedule_data(session)

        thursday_sleep = session.exec(select(TimeBlock).where(TimeBlock.date == date(2026, 5, 7))).one()
        sunday_sleep = session.exec(select(TimeBlock).where(TimeBlock.date == date(2026, 5, 10))).one()
        assert thursday_sleep.start_time == time(0, 0)
        assert thursday_sleep.end_time == time(9, 30)
        assert sunday_sleep.start_time == time(4, 0)
        assert sunday_sleep.end_time == time(11, 30)


def test_seed_reconciles_legacy_sleep_blocks_without_template_source() -> None:
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(test_engine)
    with Session(test_engine) as session:
        session.add(
            TimeBlock(
                title="Sleep",
                category="rest",
                day_of_week=6,
                date=date(2026, 5, 10),
                start_time=time(0, 0),
                end_time=time(9, 30),
                estimated_minutes=570,
                priority="high",
                rigidity="fixed",
                recurrence="weekly",
                status="scheduled",
                source_type=None,
            )
        )
        session.commit()

        seed_default_schedule_data(session)

        sunday_sleep = session.exec(select(TimeBlock).where(TimeBlock.date == date(2026, 5, 10))).one()
        assert sunday_sleep.start_time == time(4, 0)
        assert sunday_sleep.end_time == time(11, 30)
        assert sunday_sleep.estimated_minutes == 450


def test_generate_week_preserves_and_schedules_fitness_workouts() -> None:
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(test_engine)
    with Session(test_engine) as session:
        seed_default_schedule_data(session)
        session.add(
            LiftingWorkout(
                title="Upper B",
                planned_date=date(2026, 5, 15),
                planned_duration_minutes=60,
                focus="upper",
                status="planned",
            )
        )
        session.commit()

        generate_week_schedule(session, date(2026, 5, 11))

        request = session.exec(select(ScheduleRequest).where(ScheduleRequest.source_module == "fitness", ScheduleRequest.title == "Upper B")).one()
        assert request.status == "scheduled"
        assert request.generated_time_block_id is not None
        block = session.get(TimeBlock, request.generated_time_block_id)
        assert block is not None
        assert block.category == "fitness"
        assert block.date == date(2026, 5, 15)

        generate_week_schedule(session, date(2026, 5, 11))

        preserved = session.get(TimeBlock, request.generated_time_block_id)
        assert preserved is not None
        assert preserved.status == "scheduled"


def test_generate_week_places_existing_fitness_schedule_request() -> None:
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(test_engine)
    with Session(test_engine) as session:
        seed_default_schedule_data(session)
        workout = LiftingWorkout(
            title="Upper A",
            planned_date=date(2026, 5, 13),
            planned_duration_minutes=60,
            focus="upper",
            status="planned",
        )
        session.add(workout)
        session.commit()
        session.refresh(workout)
        request = create_lifting_schedule_request(session, workout)

        assert request.status == "pending"
        assert workout.status == "scheduled"
        assert workout.planner_time_block_id is None

        generate_week_schedule(session, date(2026, 5, 11))

        session.refresh(request)
        session.refresh(workout)
        assert request.status == "scheduled"
        assert request.generated_time_block_id is not None
        assert workout.planner_time_block_id == request.generated_time_block_id


def test_finance_crud_and_dashboard_flow(client: TestClient) -> None:
    account = client.post(
        "/finance/accounts",
        json={
            "name": "Checking",
            "account_type": "checking",
            "institution": "Local",
            "balance": 1200,
            "currency": "USD",
            "include_in_net_worth": True,
            "active": True,
        },
    )
    assert account.status_code == 201
    account_id = account.json()["id"]

    category = client.post(
        "/finance/categories",
        json={
            "name": "Groceries",
            "category_type": "expense",
            "monthly_budget_default": 500,
            "active": True,
        },
    )
    assert category.status_code == 201
    category_id = category.json()["id"]

    income = client.post(
        "/finance/transactions",
        json={
            "account_id": account_id,
            "date": date.today().isoformat(),
            "description": "Paycheck",
            "amount": 1000,
            "transaction_type": "income",
        },
    )
    expense = client.post(
        "/finance/transactions",
        json={
            "account_id": account_id,
            "date": date.today().isoformat(),
            "description": "Market",
            "merchant": "Market",
            "amount": 42,
            "transaction_type": "expense",
            "category_id": category_id,
        },
    )
    assert income.status_code == 201
    assert expense.status_code == 201

    budget = client.post(
        "/finance/budgets",
        json={
            "month": date.today().month,
            "year": date.today().year,
            "category_id": category_id,
            "budgeted_amount": 500,
            "actual_amount": 0,
        },
    )
    bill = client.post(
        "/finance/bills",
        json={
            "name": "Hydro",
            "amount": 90,
            "due_day": 20,
            "frequency": "monthly",
            "account_id": account_id,
            "category_id": category_id,
            "autopay": True,
            "reminder_days_before": 3,
            "active": True,
        },
    )
    debt = client.post(
        "/finance/debts",
        json={
            "name": "Student loan",
            "debt_type": "loan",
            "original_balance": 1000,
            "current_balance": 300,
            "interest_rate": 5.5,
            "minimum_payment": 50,
            "priority": "medium",
            "active": True,
        },
    )
    goal = client.post(
        "/finance/goals",
        json={
            "name": "Emergency fund",
            "target_amount": 1000,
            "current_amount": 250,
            "monthly_contribution": 100,
            "priority": "high",
            "active": True,
        },
    )
    assert budget.status_code == 201
    assert bill.status_code == 201
    assert debt.status_code == 201
    assert goal.status_code == 201

    patched_account = client.patch(f"/finance/accounts/{account_id}", json={"balance": 1300})
    patched_category = client.patch(f"/finance/categories/{category_id}", json={"monthly_budget_default": 550})
    patched_bill = client.patch(f"/finance/bills/{bill.json()['id']}", json={"amount": 95})
    patched_debt = client.patch(f"/finance/debts/{debt.json()['id']}", json={"current_balance": 275})
    patched_goal = client.patch(f"/finance/goals/{goal.json()['id']}", json={"current_amount": 300})
    assert patched_account.status_code == 200
    assert patched_category.status_code == 200
    assert patched_bill.status_code == 200
    assert patched_debt.status_code == 200
    assert patched_goal.status_code == 200

    month = date.today().strftime("%Y-%m")
    dashboard = client.get(f"/finance/dashboard?month={month}")
    assert dashboard.status_code == 200
    summary = dashboard.json()
    assert summary["total_cash_balance"] == 1300
    assert summary["total_debt_balance"] == 275
    assert summary["net_worth"] == 1025
    assert summary["monthly_income"] == 1000
    assert summary["monthly_expenses"] == 42
    assert any(row["category_name"] == "Groceries" and row["actual_amount"] == 42 for row in summary["budget_vs_actual"])
    assert any(item["name"] == "Hydro" for item in summary["upcoming_bills"])
    assert any(item["name"] == "Emergency fund" and item["progress_percent"] == 30 for item in summary["savings_goal_progress"])
