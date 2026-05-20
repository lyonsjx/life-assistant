from __future__ import annotations

import json
from collections.abc import Generator
from datetime import date, datetime, timedelta, timezone

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.core.feature_flags import seed_default_feature_flags
from app.core.review_queue import calculate_priority_score
from app.database import get_session
from app.main import app
from app.models import ActionItem, AuditLog, ReviewItem, ScheduleRequest


@pytest.fixture
def session() -> Generator[Session, None, None]:
    test_engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(test_engine)
    with Session(test_engine) as db_session:
        seed_default_feature_flags(db_session)
        yield db_session


@pytest.fixture
def client(session: Session) -> Generator[TestClient, None, None]:
    def get_test_session() -> Generator[Session, None, None]:
        yield session

    app.dependency_overrides[get_session] = get_test_session
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def add_review(session: Session, title: str, *, source_module: str = "system", severity: str = "info") -> ReviewItem:
    item = ReviewItem(source_module=source_module, title=title, severity=severity, description=f"{title} description")
    session.add(item)
    session.commit()
    session.refresh(item)
    return item


def test_review_summary_counts_open_items(client: TestClient, session: Session) -> None:
    add_review(session, "Critical backup failure", severity="critical")
    add_review(session, "Finance mapping needed", source_module="finance", severity="important")
    add_review(session, "Dismissed item", severity="info").status = "dismissed"
    session.commit()

    response = client.get("/core/review/summary")

    assert response.status_code == 200
    payload = response.json()
    assert payload["total_open"] == 2
    assert payload["critical_open"] == 1
    assert payload["important_open"] == 1
    assert payload["by_source_module"]["finance"] == 1


def test_grouped_review_returns_by_module(client: TestClient, session: Session) -> None:
    add_review(session, "Garmin auth problem", source_module="garmin", severity="warning")
    add_review(session, "Finance import failed", source_module="finance", severity="warning")

    response = client.get("/core/review/grouped", params={"group_by": "source_module"})

    assert response.status_code == 200
    payload = response.json()
    assert "garmin" in payload["groups"]
    assert "finance" in payload["groups"]


def test_review_presets_separate_personal_and_system_items(client: TestClient, session: Session) -> None:
    add_review(session, "Uncategorized transaction needs review", source_module="finance", severity="warning")
    add_review(session, "Production authentication is not configured", source_module="deployment", severity="critical")

    personal = client.get("/core/review/summary", params={"preset": "personal_today"})
    system = client.get("/core/review/grouped", params={"preset": "system_maintenance", "group_by": "source_module"})

    assert personal.status_code == 200
    assert personal.json()["total_open"] == 1
    assert personal.json()["personal_open"] == 1
    assert system.status_code == 200
    assert "deployment" in system.json()["groups"]
    assert system.json()["groups"]["deployment"][0]["title"] == "Production authentication is not configured"


def test_priority_score_ranks_critical_above_info(session: Session) -> None:
    critical = ReviewItem(source_module="system", title="Critical", severity="critical")
    info = ReviewItem(source_module="system", title="Info", severity="info")

    assert calculate_priority_score(critical) > calculate_priority_score(info)


def test_snoozed_items_hidden_from_active_until_date(client: TestClient, session: Session) -> None:
    item = add_review(session, "Later item", severity="warning")
    snoozed_until = (datetime.now(timezone.utc) + timedelta(days=1)).isoformat()

    snooze = client.post(f"/core/review/{item.id}/snooze", json={"snoozed_until": snoozed_until, "reason": "Later"})
    grouped = client.get("/core/review/grouped")
    summary = client.get("/core/review/summary")

    assert snooze.status_code == 200
    assert grouped.json()["total"] == 0
    assert summary.json()["snoozed_count"] == 1


def test_bulk_resolve_updates_selected_items(client: TestClient, session: Session) -> None:
    first = add_review(session, "First")
    second = add_review(session, "Second")

    response = client.post("/core/review/bulk-resolve", json={"review_item_ids": [first.id, second.id], "reason": "Handled"})

    assert response.status_code == 200
    assert {item["status"] for item in response.json()} == {"resolved"}
    assert session.get(ReviewItem, first.id).resolved_reason == "Handled"


def test_bulk_dismiss_updates_selected_items(client: TestClient, session: Session) -> None:
    first = add_review(session, "First")
    second = add_review(session, "Second")

    response = client.post("/core/review/bulk-dismiss", json={"review_item_ids": [first.id, second.id], "reason": "Duplicate"})

    assert response.status_code == 200
    assert {item["status"] for item in response.json()} == {"dismissed"}
    assert session.get(ReviewItem, second.id).dismissed_reason == "Duplicate"


def test_bulk_snooze_updates_selected_items(client: TestClient, session: Session) -> None:
    first = add_review(session, "First")
    second = add_review(session, "Second")
    snoozed_until = (datetime.now(timezone.utc) + timedelta(days=2)).isoformat()

    response = client.post("/core/review/bulk-snooze", json={"review_item_ids": [first.id, second.id], "snoozed_until": snoozed_until})

    assert response.status_code == 200
    assert all(item["snoozed_until"] is not None for item in response.json())


def test_bulk_resolve_summary_endpoint_all_succeed(client: TestClient, session: Session) -> None:
    first = add_review(session, "First")
    second = add_review(session, "Second")

    response = client.post("/core/review/bulk/resolve", json={"item_ids": [first.id, second.id], "reason": "Handled"})

    assert response.status_code == 200
    payload = response.json()
    assert payload["resolved"] == 2
    assert payload["failed"] == []
    assert set(payload["affected_ids"]) == {first.id, second.id}
    assert session.get(ReviewItem, first.id).status == "resolved"


def test_bulk_dismiss_summary_endpoint_all_succeed(client: TestClient, session: Session) -> None:
    first = add_review(session, "First")
    second = add_review(session, "Second")

    response = client.post("/core/review/bulk/dismiss", json={"item_ids": [first.id, second.id], "reason": "No longer needed"})

    assert response.status_code == 200
    payload = response.json()
    assert payload["dismissed"] == 2
    assert payload["failed"] == []
    assert session.get(ReviewItem, second.id).dismissed_reason == "No longer needed"


def test_bulk_snooze_summary_endpoint_all_succeed(client: TestClient, session: Session) -> None:
    first = add_review(session, "First")
    second = add_review(session, "Second")
    snooze_until = (datetime.now(timezone.utc) + timedelta(days=7)).isoformat()

    response = client.post("/core/review/bulk/snooze", json={"item_ids": [first.id, second.id], "snooze_until": snooze_until})

    assert response.status_code == 200
    payload = response.json()
    assert payload["snoozed"] == 2
    assert payload["failed"] == []
    assert session.get(ReviewItem, first.id).snoozed_until is not None


def test_bulk_summary_endpoint_reports_partial_failures(client: TestClient, session: Session) -> None:
    item = add_review(session, "Valid")

    response = client.post("/core/review/bulk/resolve", json={"item_ids": [item.id, 999_999], "reason": "Handled"})

    assert response.status_code == 200
    payload = response.json()
    assert payload["resolved"] == 1
    assert payload["affected_ids"] == [item.id]
    assert payload["failed"] == [{"item_id": 999999, "reason": "Review item not found"}]
    assert session.get(ReviewItem, item.id).status == "resolved"


def test_bulk_summary_endpoint_is_idempotent_for_resolved_items(client: TestClient, session: Session) -> None:
    item = add_review(session, "Already handled")
    item.status = "resolved"
    session.add(item)
    session.commit()

    response = client.post("/core/review/bulk/resolve", json={"item_ids": [item.id], "reason": "Still handled"})

    assert response.status_code == 200
    assert response.json()["resolved"] == 1
    assert response.json()["failed"] == []
    assert session.get(ReviewItem, item.id).resolved_reason == "Still handled"


def test_bulk_summary_endpoint_writes_single_audit_log_with_ids(client: TestClient, session: Session) -> None:
    first = add_review(session, "First")
    second = add_review(session, "Second")

    response = client.post("/core/review/bulk/dismiss", json={"item_ids": [first.id, second.id, 987_654], "reason": "Bulk cleanup"})

    assert response.status_code == 200
    audit = session.exec(select(AuditLog).where(AuditLog.action == "bulk_dismiss_review_items")).first()
    assert audit is not None
    assert audit.object_type == "review_item"
    after = json.loads(audit.after_json or "{}")
    assert after["requested_ids"] == [first.id, second.id, 987654]
    assert after["affected_ids"] == [first.id, second.id]
    assert after["failed"] == [{"item_id": 987654, "reason": "Review item not found"}]


def test_pin_and_unpin_review_item(client: TestClient, session: Session) -> None:
    item = add_review(session, "Pin me")

    pinned = client.post(f"/core/review/{item.id}/pin")
    unpinned = client.post(f"/core/review/{item.id}/unpin")

    assert pinned.status_code == 200
    assert pinned.json()["pinned"] is True
    assert unpinned.status_code == 200
    assert unpinned.json()["pinned"] is False


def test_create_action_item_from_review_item(client: TestClient, session: Session) -> None:
    item = add_review(session, "Create action", severity="important")

    response = client.post(f"/core/review/{item.id}/create-action-item")

    assert response.status_code == 201
    saved = session.exec(select(ActionItem).where(ActionItem.source_object_id == item.id)).first()
    assert saved is not None
    assert saved.source_module == "review_queue"


def test_completing_recurring_action_creates_next_instance(client: TestClient, session: Session) -> None:
    action = ActionItem(
        title="Water plants",
        source_module="today",
        status="suggested",
        priority="medium",
        due_date=date(2026, 5, 13),
        recurrence_rule="weekly",
    )
    session.add(action)
    session.commit()
    session.refresh(action)

    response = client.post(f"/core/actions/{action.id}/complete")

    assert response.status_code == 200
    session.refresh(action)
    assert action.status == "completed"
    next_action = session.exec(
        select(ActionItem).where(
            ActionItem.title == "Water plants",
            ActionItem.due_date == date(2026, 5, 20),
            ActionItem.status == "suggested",
        )
    ).first()
    assert next_action is not None
    assert next_action.recurrence_rule == "weekly"


def test_create_schedule_request_from_review_item(client: TestClient, session: Session) -> None:
    item = add_review(session, "Create schedule request", severity="critical")

    response = client.post(f"/core/review/{item.id}/create-schedule-request", json={"estimated_minutes": 20})

    assert response.status_code == 201
    saved = session.exec(select(ScheduleRequest).where(ScheduleRequest.source_object_id == item.id)).first()
    assert saved is not None
    assert saved.priority == "high"


def test_bulk_action_writes_audit_log(client: TestClient, session: Session) -> None:
    item = add_review(session, "Audited")

    response = client.post("/core/review/bulk-resolve", json={"review_item_ids": [item.id]})

    assert response.status_code == 200
    audit = session.exec(select(AuditLog).where(AuditLog.action == "bulk_resolved_review_items")).first()
    assert audit is not None
