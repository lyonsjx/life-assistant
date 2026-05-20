from __future__ import annotations

from collections.abc import Generator
from datetime import date, datetime, time, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.database import get_session
from app.main import app, seed_default_finance_import_data, seed_default_schedule_data
from app.models import Reminder, ReviewItem
from app.reminders.hygiene import archive_stale_generated, complete_resolved_source_reminders, dedupe_reminders, get_hygiene_summary
from app.reminders.rules import seed_default_reminder_rules
from app.reminders.service import get_reminder_settings, get_today_reminders
from app.scheduling.seed import seed_default_scheduling_data


@pytest.fixture
def client() -> Generator[TestClient, None, None]:
    test_engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(test_engine)
    with Session(test_engine) as session:
        seed_default_schedule_data(session)
        seed_default_scheduling_data(session)
        seed_default_finance_import_data(session)
        get_reminder_settings(session)
        seed_default_reminder_rules(session)

    def get_test_session() -> Generator[Session, None, None]:
        with Session(test_engine) as session:
            yield session

    app.dependency_overrides[get_session] = get_test_session
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def future_time(minutes: int = 60) -> str:
    return (datetime.now(timezone.utc) + timedelta(minutes=minutes)).isoformat()


def past_time(minutes: int = 60) -> str:
    return (datetime.now(timezone.utc) - timedelta(minutes=minutes)).isoformat()


def test_creating_reminder(client: TestClient) -> None:
    response = client.post(
        "/reminders",
        json={
            "title": "Manual reminder",
            "source_module": "core",
            "source_object_type": "manual",
            "source_object_id": 1,
            "reminder_type": "time_based",
            "trigger_at": future_time(),
            "priority": "medium",
            "status": "pending",
        },
    )

    assert response.status_code == 201
    assert response.json()["title"] == "Manual reminder"


def test_triggering_due_reminder_and_no_duplicate_events(client: TestClient) -> None:
    reminder = client.post(
        "/reminders",
        json={
            "title": "Due reminder",
            "source_module": "core",
            "source_object_type": "manual",
            "source_object_id": 2,
            "reminder_type": "time_based",
            "trigger_at": past_time(),
            "priority": "high",
            "status": "pending",
        },
    ).json()

    first = client.post("/reminders/trigger-due")
    second = client.post("/reminders/trigger-due")
    events = client.get("/reminders/events").json()

    assert first.status_code == 200
    assert second.status_code == 200
    assert any(item["id"] == reminder["id"] and item["status"] == "triggered" for item in first.json())
    assert len([event for event in events if event["reminder_id"] == reminder["id"] and event["event_type"] == "triggered"]) == 1


def test_today_reminders_does_not_include_old_triggered_reminders() -> None:
    test_engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(test_engine)
    target = date(2026, 5, 14)
    with Session(test_engine) as session:
        session.add_all(
            [
                Reminder(
                    title="Old triggered reminder",
                    source_module="core",
                    source_object_type="manual",
                    source_object_id=1,
                    trigger_at=datetime(2026, 5, 12, 10, 0, tzinfo=timezone.utc),
                    due_at=datetime(2026, 5, 12, 12, 0, tzinfo=timezone.utc),
                    status="triggered",
                    triggered_at=datetime(2026, 5, 12, 10, 0, tzinfo=timezone.utc),
                ),
                Reminder(
                    title="Today triggered reminder",
                    source_module="core",
                    source_object_type="manual",
                    source_object_id=2,
                    trigger_at=datetime(2026, 5, 14, 9, 0, tzinfo=timezone.utc),
                    due_at=datetime(2026, 5, 14, 12, 0, tzinfo=timezone.utc),
                    status="triggered",
                    triggered_at=datetime(2026, 5, 14, 9, 0, tzinfo=timezone.utc),
                ),
            ]
        )
        session.commit()

        reminders = get_today_reminders(session, target)

        assert [reminder.title for reminder in reminders] == ["Today triggered reminder"]


def test_today_reminders_suppress_technical_reminders() -> None:
    test_engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(test_engine)
    target = date(2026, 5, 14)
    with Session(test_engine) as session:
        session.add_all(
            [
                Reminder(
                    title="Take vitamins",
                    source_module="core",
                    source_object_type="manual",
                    trigger_at=datetime(2026, 5, 14, 9, 0, tzinfo=timezone.utc),
                    status="pending",
                ),
                Reminder(
                    title="Backend sync failed",
                    source_module="system",
                    source_object_type="system_check",
                    trigger_at=datetime(2026, 5, 14, 9, 0, tzinfo=timezone.utc),
                    status="pending",
                ),
            ]
        )
        session.commit()

        reminders = get_today_reminders(session, target)
        summary = get_hygiene_summary(session)

        assert [reminder.title for reminder in reminders] == ["Take vitamins"]
        assert summary.technical_suppressed_from_today_count == 1


def test_hygiene_archives_stale_generated_reminders() -> None:
    test_engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(test_engine)
    with Session(test_engine) as session:
        old = Reminder(
            title="Old generated sync reminder",
            source_module="calendar",
            source_object_type="GoogleSync",
            trigger_at=datetime.now(timezone.utc) - timedelta(days=20),
            status="pending",
        )
        old.created_at = datetime.now(timezone.utc) - timedelta(days=20)
        session.add(old)
        session.commit()

        result = archive_stale_generated(session)

        session.refresh(old)
        assert result.archived == 1
        assert old.status == "archived"


def test_hygiene_completes_resolved_source_reminders_and_dedupes() -> None:
    test_engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(test_engine)
    with Session(test_engine) as session:
        review = ReviewItem(source_module="fitness", title="Workout review", status="resolved", severity="warning")
        session.add(review)
        session.commit()
        session.refresh(review)
        session.add(
            Reminder(
                title="Review workout",
                source_module="fitness",
                source_object_type="ReviewItem",
                source_object_id=review.id,
                status="pending",
            )
        )
        session.add_all(
            [
                Reminder(title="Duplicate nudge", source_module="core", source_object_type="manual", source_object_id=10, status="pending"),
                Reminder(title="Duplicate nudge", source_module="core", source_object_type="manual", source_object_id=10, status="pending"),
            ]
        )
        session.commit()

        completed = complete_resolved_source_reminders(session)
        deduped = dedupe_reminders(session)

        assert completed.completed == 1
        assert deduped.deduped == 1
        rows = session.exec(select(Reminder).where(Reminder.title == "Duplicate nudge")).all()
        assert len([row for row in rows if row.status == "archived"]) == 1


def test_snoozing_dismissing_and_completing_reminder(client: TestClient) -> None:
    reminder = client.post(
        "/reminders",
        json={
            "title": "Action reminder",
            "source_module": "core",
            "source_object_type": "manual",
            "source_object_id": 3,
            "reminder_type": "time_based",
            "trigger_at": future_time(),
            "priority": "medium",
            "status": "pending",
        },
    ).json()
    completed_reminder = client.post(
        "/reminders",
        json={
            "title": "Complete me",
            "source_module": "core",
            "source_object_type": "manual",
            "source_object_id": 4,
            "reminder_type": "time_based",
            "trigger_at": future_time(),
            "priority": "medium",
            "status": "pending",
        },
    ).json()

    snoozed = client.post(f"/reminders/{reminder['id']}/snooze", json={"minutes": 45})
    dismissed = client.post(f"/reminders/{reminder['id']}/dismiss")
    completed = client.post(f"/reminders/{completed_reminder['id']}/complete")

    assert snoozed.json()["status"] == "snoozed"
    assert dismissed.json()["status"] == "dismissed"
    assert completed.json()["status"] == "completed"


def test_bulk_complete_reminders_happy_path_and_audit_log(client: TestClient) -> None:
    reminders = [
        client.post(
            "/reminders",
            json={
                "title": f"Bulk complete {index}",
                "source_module": "core",
                "source_object_type": "manual",
                "source_object_id": 50 + index,
                "reminder_type": "time_based",
                "trigger_at": future_time(),
                "priority": "medium",
                "status": "pending",
            },
        ).json()
        for index in range(3)
    ]

    response = client.post("/reminders/bulk/complete", json={"item_ids": [reminder["id"] for reminder in reminders]})
    audit_rows = client.get("/core/audit-log", params={"module": "reminders", "limit": 10}).json()

    assert response.status_code == 200
    assert response.json()["resolved"] == 3
    assert response.json()["failed"] == []
    assert all(client.get(f"/reminders/{reminder['id']}").json()["status"] == "completed" for reminder in reminders)
    assert any(row["action"] == "bulk_complete_reminders" and row["object_type"] == "reminder" for row in audit_rows)


def test_bulk_snooze_reminders_partial_failure(client: TestClient) -> None:
    reminder = client.post(
        "/reminders",
        json={
            "title": "Bulk snooze me",
            "source_module": "core",
            "source_object_type": "manual",
            "source_object_id": 60,
            "reminder_type": "time_based",
            "trigger_at": future_time(),
            "priority": "medium",
            "status": "pending",
        },
    ).json()
    snooze_until = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()

    response = client.post("/reminders/bulk/snooze", json={"item_ids": [reminder["id"], 999999], "snooze_until": snooze_until})

    assert response.status_code == 200
    assert response.json()["resolved"] == 1
    assert response.json()["failed"] == [{"item_id": 999999, "reason": "Reminder not found"}]
    updated = client.get(f"/reminders/{reminder['id']}").json()
    assert updated["status"] == "snoozed"
    assert updated["snoozed_until"] is not None


def test_bulk_archive_reminders_and_complete_idempotent(client: TestClient) -> None:
    reminder = client.post(
        "/reminders",
        json={
            "title": "Bulk archive me",
            "source_module": "core",
            "source_object_type": "manual",
            "source_object_id": 70,
            "reminder_type": "time_based",
            "trigger_at": future_time(),
            "priority": "medium",
            "status": "pending",
        },
    ).json()
    completed = client.post(
        "/reminders",
        json={
            "title": "Already complete",
            "source_module": "core",
            "source_object_type": "manual",
            "source_object_id": 71,
            "reminder_type": "time_based",
            "trigger_at": future_time(),
            "priority": "medium",
            "status": "completed",
        },
    ).json()

    archived_once = client.post("/reminders/bulk/archive", json={"item_ids": [reminder["id"]]})
    archived_twice = client.post("/reminders/bulk/archive", json={"item_ids": [reminder["id"]]})
    completed_again = client.post("/reminders/bulk/complete", json={"item_ids": [completed["id"]]})

    assert archived_once.json()["resolved"] == 1
    assert archived_twice.json()["resolved"] == 1
    assert client.get(f"/reminders/{reminder['id']}").json()["status"] == "archived"
    assert completed_again.json()["resolved"] == 1
    assert completed_again.json()["failed"] == []


def test_overdue_reminder_detection(client: TestClient) -> None:
    client.post(
        "/reminders",
        json={
            "title": "Overdue reminder",
            "source_module": "core",
            "source_object_type": "manual",
            "source_object_id": 5,
            "reminder_type": "due_date",
            "trigger_at": past_time(120),
            "due_at": past_time(60),
            "priority": "high",
            "status": "pending",
        },
    )

    overdue = client.get("/reminders/overdue")

    assert overdue.status_code == 200
    assert any(item["title"] == "Overdue reminder" for item in overdue.json())


def test_time_block_creates_and_completes_reminder(client: TestClient) -> None:
    request = client.post(
        "/scheduling/requests",
        json={
            "title": "Reminder block",
            "source_module": "test",
            "source_object_type": "manual",
            "source_object_id": 10,
            "requested_category": "admin",
            "estimated_minutes": 30,
            "priority": "medium",
            "rigidity": "anchored",
            "earliest_date": date.today().isoformat(),
            "latest_date": date.today().isoformat(),
        },
    ).json()
    client.post(f"/scheduling/requests/{request['id']}/schedule")
    blocks = client.get(f"/schedule/day?date={date.today().isoformat()}").json()["time_blocks"]
    block = next(item for item in blocks if item["source_schedule_request_id"] == request["id"])
    reminders = client.get("/reminders").json()

    assert any(item["source_object_type"] == "TimeBlock" and item["source_object_id"] == block["id"] for item in reminders)

    client.patch(f"/time-blocks/{block['id']}", json={"status": "completed"})
    updated = client.get("/reminders").json()
    assert any(item["source_object_type"] == "TimeBlock" and item["source_object_id"] == block["id"] and item["status"] == "completed" for item in updated)


def test_bill_creates_due_reminders(client: TestClient) -> None:
    response = client.post(
        "/finance/bills",
        json={
            "name": "Pay Amex",
            "amount": 100,
            "due_day": 20,
            "due_date": (date.today() + timedelta(days=10)).isoformat(),
            "frequency": "monthly",
            "autopay": False,
            "reminder_days_before": 3,
            "active": True,
        },
    )
    reminders = client.get("/reminders").json()

    assert response.status_code == 201
    assert len([item for item in reminders if item["source_object_type"] == "Bill" and item["source_object_id"] == response.json()["id"]]) >= 2


def test_review_item_creates_reminder(client: TestClient) -> None:
    review = client.post(
        "/core/review",
        json={"source_module": "finance", "source_object_type": "import", "source_object_id": 1, "title": "Import failed", "severity": "important", "status": "open"},
    )
    reminders = client.get("/reminders").json()

    assert review.status_code == 201
    assert any(item["source_object_type"] == "ReviewItem" and item["source_object_id"] == review.json()["id"] for item in reminders)


def test_reminder_rules_apply_category_offsets(client: TestClient) -> None:
    rule = client.post(
        "/reminders/rules",
        json={
            "name": "Admin 30 before",
            "source_module": "planner",
            "source_object_type": "TimeBlock",
            "category": "admin",
            "offset_minutes": 30,
            "offset_direction": "before",
            "default_priority": "high",
            "enabled": True,
        },
    )
    request = client.post(
        "/scheduling/requests",
        json={
            "title": "Admin rule block",
            "source_module": "planner",
            "source_object_type": "manual",
            "source_object_id": 11,
            "requested_category": "admin",
            "estimated_minutes": 30,
            "priority": "medium",
            "rigidity": "anchored",
            "earliest_date": date.today().isoformat(),
            "latest_date": date.today().isoformat(),
        },
    ).json()
    client.post(f"/scheduling/requests/{request['id']}/schedule")
    reminders = client.get("/reminders").json()

    assert rule.status_code == 201
    assert any("30 min before" in item["title"] and item["priority"] == "high" for item in reminders)


def test_daily_digest_includes_due_reminders(client: TestClient) -> None:
    client.post(
        "/reminders",
        json={
            "title": "Digest reminder",
            "source_module": "core",
            "source_object_type": "manual",
            "source_object_id": 12,
            "reminder_type": "time_based",
            "trigger_at": datetime.combine(date.today(), time(9, 0), tzinfo=timezone.utc).isoformat(),
            "priority": "medium",
            "status": "pending",
        },
    )
    digest = client.get(f"/reminders/daily-digest?date={date.today().isoformat()}")

    assert digest.status_code == 200
    assert any(item["title"] == "Digest reminder" for item in digest.json()["top_reminders"])


def test_trigger_check_records_system_log(client: TestClient) -> None:
    client.post("/reminders/trigger-due")
    logs = client.get("/core/system-log?module=reminders").json()

    assert any("Reminder trigger check completed" in log["message"] for log in logs)
