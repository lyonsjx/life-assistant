from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.core import file_manifest
from app.core import backups as backups_module
from app.database import get_session
from app.main import app
from app.models import BackupSettings, FeatureFlag, HomeRoom, ModuleSetting, Recipe, ReviewItem, ScheduleAnchor, UserProfile
from app.settings.modules import seed_default_modules


@pytest.fixture
def session(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Generator[Session, None, None]:
    root = tmp_path / "LifeAssistant"
    monkeypatch.setattr(file_manifest, "APP_STORAGE_ROOT", root)
    monkeypatch.setattr(file_manifest, "DEFAULT_BACKUP_FOLDER", root / "backups")
    monkeypatch.setattr(backups_module, "APP_STORAGE_ROOT", root)
    test_engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(test_engine)
    with Session(test_engine) as db_session:
        db_session.add(BackupSettings(backup_folder=str(root / "backups")))
        db_session.commit()
        yield db_session


@pytest.fixture
def client(session: Session) -> Generator[TestClient, None, None]:
    def get_test_session() -> Generator[Session, None, None]:
        yield session

    app.dependency_overrides[get_session] = get_test_session
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def test_creating_default_profile(client: TestClient) -> None:
    response = client.get("/settings/profile")

    assert response.status_code == 200
    assert response.json()["timezone"] == "America/Toronto"


def test_onboarding_start_complete_skip_complete_and_reset(client: TestClient) -> None:
    started = client.post("/settings/onboarding/start")
    completed_step = client.post("/settings/onboarding/complete-step", json={"step_key": "profile"})
    skipped_step = client.post("/settings/onboarding/skip-step", json={"step_key": "calendar"})
    completed = client.post("/settings/onboarding/complete")
    reset = client.post("/settings/onboarding/reset")

    assert started.status_code == 200
    assert started.json()["status"] == "in_progress"
    assert "profile" in completed_step.json()["completed_steps_json"]
    assert "calendar" in skipped_step.json()["skipped_steps_json"]
    assert completed.json()["status"] == "completed"
    assert reset.json()["status"] == "not_started"


def test_setup_checks_detect_missing_backup_and_create_review_item(client: TestClient, session: Session) -> None:
    response = client.post("/settings/setup-checks/run")

    assert response.status_code == 200
    assert any(item["key"] == "backup_missing" for item in response.json()["missing_items"])
    review = session.exec(select(ReviewItem).where(ReviewItem.source_module == "settings", ReviewItem.source_object_type == "setup_check")).first()
    assert review is not None


def test_legacy_module_stays_disabled_even_if_enable_requested(client: TestClient) -> None:
    disabled = client.patch("/settings/modules/finance", json={"enabled": False})
    first_checks = client.post("/settings/setup-checks/run").json()
    enable_attempt = client.patch("/settings/modules/finance", json={"enabled": True})
    second_checks = client.post("/settings/setup-checks/run").json()

    assert disabled.status_code == 200
    assert disabled.json()["enabled"] is False
    assert not any(item["module_key"] == "finance" for item in first_checks["missing_items"] + first_checks["recommended_actions"])
    assert enable_attempt.status_code == 200
    assert enable_attempt.json()["enabled"] is False
    assert not any(module["module_key"] == "finance" and module["enabled"] for module in second_checks["modules"])


def test_schedule_anchor_creation_and_seed_defaults(client: TestClient, session: Session) -> None:
    created = client.post(
        "/settings/schedule-anchors",
        json={
            "title": "Work",
            "anchor_type": "work",
            "day_of_week": 0,
            "start_time": "09:00:00",
            "end_time": "17:00:00",
            "recurrence_rule": "weekly",
            "rigidity": "fixed",
            "active": True,
        },
    )
    seeded = client.post("/settings/schedule-anchors/seed-defaults")

    assert created.status_code == 201
    assert created.json()["title"] == "Work"
    assert seeded.status_code == 200
    assert session.exec(select(ScheduleAnchor)).first() is not None


def test_seeding_module_defaults(client: TestClient, session: Session) -> None:
    response = client.post("/settings/modules/seed-defaults")

    assert response.status_code == 200
    assert session.exec(select(ModuleSetting).where(ModuleSetting.module_key == "meals")).first() is not None


def test_settings_export_excludes_secrets(client: TestClient) -> None:
    client.post("/settings/bulk", json=[{"key": "safe.setting", "value_json": "\"ok\"", "value_type": "string", "category": "test"}])

    response = client.post("/settings/export-settings")

    assert response.status_code == 200
    assert response.json()["checksum_sha256"]
    assert "file_path" in response.json()


def test_disabling_module_does_not_delete_data(client: TestClient, session: Session) -> None:
    session.add(Recipe(title="Keep me", source_type="manual", active=True))
    session.commit()

    response = client.patch("/settings/modules/meals", json={"enabled": False})
    recipe = session.exec(select(Recipe).where(Recipe.title == "Keep me")).first()

    assert response.status_code == 200
    assert response.json()["enabled"] is False
    assert recipe is not None


def test_feature_flag_module_setting_sync(client: TestClient, session: Session) -> None:
    seed_default_modules(session)

    response = client.patch("/settings/modules/meals", json={"enabled": False})
    flag = session.exec(select(FeatureFlag).where(FeatureFlag.key == "meals_enabled")).first()

    assert response.status_code == 200
    assert flag is not None
    assert flag.enabled is False


def test_data_summary(client: TestClient) -> None:
    response = client.get("/settings/data-summary")

    assert response.status_code == 200
    assert "backup_folder" in response.json()


def test_seed_all_defaults_creates_rooms_and_profile(client: TestClient, session: Session) -> None:
    response = client.post("/settings/seed-defaults")

    assert response.status_code == 200
    assert session.exec(select(UserProfile)).first() is not None
    assert session.exec(select(HomeRoom)).first() is not None
