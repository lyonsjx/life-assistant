from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.core.backups import run_backup
from app.core.feature_flags import is_feature_enabled, seed_default_feature_flags
from app.core.review_queue import create_finance_import_failure_review
from app.core.system_log import record_system_log
from app.database import get_session
from app.main import app
from app.models import (
    ActionItem,
    AuditLog,
    BackupRunRequest,
    CleaningJob,
    FinanceImportRun,
    GroceryList,
    Habit,
    HabitLog,
    ImportedTransactionRaw,
    Insight,
    MealPlan,
    MealPlanEntry,
    Reminder,
    ReviewItem,
    RunningWorkout,
    SystemLog,
    TimeBlock,
    utc_now,
)


@pytest.fixture
def session() -> Generator[Session, None, None]:
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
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


def test_creating_action_item(client: TestClient) -> None:
    response = client.post(
        "/core/actions",
        json={
            "title": "Review schedule",
            "description": "Check generated blocks",
            "source_module": "planner",
            "status": "suggested",
            "priority": "medium",
        },
    )

    assert response.status_code == 201
    payload = response.json()
    assert payload["title"] == "Review schedule"
    assert payload["source_module"] == "planner"


def test_resolving_review_item(client: TestClient) -> None:
    created = client.post(
        "/core/review",
        json={
            "source_module": "finance",
            "title": "Import needs review",
            "severity": "warning",
            "status": "open",
        },
    )
    assert created.status_code == 201

    resolved = client.post(f"/core/review/{created.json()['id']}/resolve")

    assert resolved.status_code == 200
    assert resolved.json()["status"] == "resolved"
    assert resolved.json()["resolved_at"] is not None


def test_audit_log_records_before_after(client: TestClient, session: Session) -> None:
    created = client.post(
        "/core/actions",
        json={
            "title": "Original",
            "source_module": "core",
            "status": "suggested",
            "priority": "low",
        },
    )
    action_id = created.json()["id"]

    response = client.patch(f"/core/actions/{action_id}", json={"title": "Updated", "priority": "high"})

    assert response.status_code == 200
    audit = session.exec(select(AuditLog).where(AuditLog.action == "update_action_item")).first()
    assert audit is not None
    assert audit.before_json is not None and "Original" in audit.before_json
    assert audit.after_json is not None and "Updated" in audit.after_json


def test_system_log_records_error(session: Session) -> None:
    entry = record_system_log(
        session,
        level="error",
        module="calendar",
        message="Sync failed",
        details={"reason": "test"},
    )

    saved = session.get(SystemLog, entry.id)
    assert saved is not None
    assert saved.level == "error"
    assert "test" in (saved.details_json or "")


def test_feature_flag_can_disable_module_feature(client: TestClient, session: Session) -> None:
    flags = client.get("/core/feature-flags").json()
    finance_flag = next(flag for flag in flags if flag["key"] == "finance.imports")

    response = client.patch(f"/core/feature-flags/{finance_flag['id']}", json={"enabled": False})

    assert response.status_code == 200
    assert response.json()["enabled"] is False
    assert is_feature_enabled(session, "finance.imports") is False


def test_backup_run_creates_backup_file(session: Session, tmp_path: Path) -> None:
    backup = run_backup(session, BackupRunRequest(backup_type="database", backup_folder=str(tmp_path)))

    assert backup.status == "completed"
    assert backup.file_path is not None
    assert Path(backup.file_path).exists()


def test_backup_endpoint_creates_backup_file(client: TestClient, tmp_path: Path) -> None:
    response = client.post("/core/backups/run", json={"backup_type": "database", "backup_folder": str(tmp_path)})

    assert response.status_code == 201
    assert Path(response.json()["file_path"]).exists()


def test_finance_style_failure_creates_review_item(session: Session) -> None:
    run = FinanceImportRun(
        original_filename="bad.csv",
        file_extension=".csv",
        status="failed",
        error_message="Could not parse file",
    )
    session.add(run)
    session.commit()
    session.refresh(run)

    review = create_finance_import_failure_review(session, run)

    saved = session.get(ReviewItem, review.id)
    assert saved is not None
    assert saved.source_module == "finance"
    assert saved.source_object_id == run.id
    assert saved.status == "open"


def test_mobile_health_summary_returns_compact_status(client: TestClient, session: Session) -> None:
    session.add(ReviewItem(source_module="core", title="Check setup", severity="important", status="open"))
    session.add(
        Reminder(
            title="Do thing",
            source_module="core",
            source_object_type="manual",
            reminder_type="time_based",
            trigger_at=utc_now(),
            status="pending",
        )
    )
    session.commit()

    response = client.get("/core/health/mobile-summary")

    assert response.status_code == 200
    payload = response.json()
    assert payload["backend_status"] == "ok"
    assert payload["open_review_count"] >= 1
    assert payload["critical_review_count"] >= 1
    assert payload["today_reminder_count"] >= 1


def test_demo_day_of_life_seed_is_coherent_and_idempotent(client: TestClient, session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "local")

    response = client.post("/core/demo-data/seed", headers={"X-Demo-Confirm": "yes"})

    assert response.status_code == 200
    created = response.json()["created"]
    assert created["time_blocks"] == 17
    assert created["habits"] == 4
    assert created["habit_logs"] == 56
    assert created["action_items"] == 6
    assert created["reminders"] == 8
    assert created["meal_plans"] == 1
    assert created["meal_plan_entries"] == 5
    assert created["grocery_lists"] == 1
    assert created["grocery_list_items"] > 0
    assert created["finance_import_runs"] == 1
    assert created["finance_review_rows"] == 4
    assert created["running_workouts"] == 1
    assert created["insights"] == 2
    assert created["cleaning_jobs"] == 3

    second = client.post("/core/demo-data/seed", headers={"X-Demo-Confirm": "yes"})

    assert second.status_code == 200
    assert second.json()["created"] == created
    assert len(session.exec(select(TimeBlock).where(TimeBlock.title.like("[Demo]%"))).all()) == 17
    assert len(session.exec(select(Habit).where(Habit.name.like("[Demo]%"))).all()) == 4
    assert session.exec(select(AuditLog).where(AuditLog.action == "seed_demo_day_of_life")).first() is not None


def test_demo_day_of_life_clear_removes_seeded_records(client: TestClient, session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "local")
    seeded = client.post("/core/demo-data/seed", headers={"X-Demo-Confirm": "yes"}).json()["created"]

    response = client.post("/core/demo-data/clear", headers={"X-Demo-Confirm": "yes"})

    assert response.status_code == 200
    deleted = response.json()["deleted"]
    for key, value in seeded.items():
        assert deleted[key] == value
    assert session.exec(select(TimeBlock).where(TimeBlock.title.like("[Demo]%"))).first() is None
    assert session.exec(select(ActionItem).where(ActionItem.title.like("[Demo]%"))).first() is None
    assert session.exec(select(Reminder).where(Reminder.title.like("[Demo]%"))).first() is None
    assert session.exec(select(Habit).where(Habit.name.like("[Demo]%"))).first() is None
    assert session.exec(select(HabitLog)).first() is None
    assert session.exec(select(MealPlan).where(MealPlan.name.like("[Demo]%"))).first() is None
    assert session.exec(select(MealPlanEntry)).first() is None
    assert session.exec(select(GroceryList).where(GroceryList.name.like("[Demo]%"))).first() is None
    assert session.exec(select(FinanceImportRun).where(FinanceImportRun.original_filename.like("[Demo]%"))).first() is None
    assert session.exec(select(ImportedTransactionRaw)).first() is None
    assert session.exec(select(RunningWorkout).where(RunningWorkout.title.like("[Demo]%"))).first() is None
    assert session.exec(select(Insight).where(Insight.title.like("[Demo]%"))).first() is None
    assert session.exec(select(CleaningJob).where(CleaningJob.title.like("[Demo]%"))).first() is None
    assert session.exec(select(AuditLog).where(AuditLog.action == "clear_demo_day_of_life")).first() is not None


def test_demo_day_of_life_clear_without_seed_is_idempotent(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "local")

    first = client.post("/core/demo-data/clear", headers={"X-Demo-Confirm": "yes"})
    second = client.post("/core/demo-data/clear", headers={"X-Demo-Confirm": "yes"})

    assert first.status_code == 200
    assert second.status_code == 200
    assert all(value == 0 for value in first.json()["deleted"].values())
    assert all(value == 0 for value in second.json()["deleted"].values())


def test_demo_day_of_life_requires_local_confirmation(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "local")

    missing_header = client.post("/core/demo-data/seed")

    assert missing_header.status_code == 403


def test_demo_day_of_life_rejects_production(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("AUTH_REQUIRED", "false")

    response = client.post("/core/demo-data/seed", headers={"X-Demo-Confirm": "yes"})

    assert response.status_code == 403
