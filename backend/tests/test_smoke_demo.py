from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.core.feature_flags import seed_default_feature_flags
from app.core.smoke_tests import DemoSeedRequest, clear_demo_data, seed_demo_data
from app.database import get_session
from app.main import app
from app.models import ActionItem, Recipe, ReviewItem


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
def client(session: Session, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Generator[TestClient, None, None]:
    monkeypatch.setenv("LIFE_ASSISTANT_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("FINANCE_IMPORT_DIR", str(tmp_path / "data" / "finance-imports"))
    monkeypatch.setenv("HOUSEWORK_PHOTO_DIR", str(tmp_path / "data" / "housework" / "photos"))
    monkeypatch.setenv("HOUSEWORK_THUMBNAIL_DIR", str(tmp_path / "data" / "housework" / "thumbnails"))
    monkeypatch.setenv("BACKUP_DIR", str(tmp_path / "data" / "backups"))
    monkeypatch.setenv("RECIPE_IMPORT_DIR", str(tmp_path / "data" / "recipe-imports"))
    monkeypatch.setenv("LOCAL_FILE_WATCHER_ENABLED", "false")
    monkeypatch.setenv("FINANCE_FILE_WATCHER_ENABLED", "false")
    monkeypatch.setenv("SCHEDULER_ENABLED", "false")

    def get_test_session() -> Generator[Session, None, None]:
        yield session

    app.dependency_overrides[get_session] = get_test_session
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def test_smoke_endpoint_returns_checks(client: TestClient) -> None:
    response = client.get("/core/smoke")

    assert response.status_code == 200
    payload = response.json()
    assert payload["status"] in {"ok", "warning", "error"}
    assert payload["checks"]
    assert {check["key"] for check in payload["checks"]} >= {"database", "core_tables", "today_dashboard", "planner_week"}


def test_smoke_endpoint_excludes_secrets(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("SECRET_KEY", "super-secret-test-value")

    response = client.post("/core/smoke/run")

    assert response.status_code == 200
    assert "super-secret-test-value" not in response.text


def test_demo_seed_creates_demo_records(session: Session) -> None:
    result = seed_demo_data(session, DemoSeedRequest(confirm=True))

    assert result.status == "ok"
    assert result.created["action_items"] == 1
    assert session.exec(select(ActionItem).where(ActionItem.source_module == "demo")).first() is not None
    assert session.exec(select(ReviewItem).where(ReviewItem.source_module == "demo")).first() is not None
    assert session.exec(select(Recipe).where(Recipe.source_type == "demo")).first() is not None


def test_clear_demo_deletes_only_demo_records(session: Session, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("BACKUP_DIR", str(tmp_path / "backups"))
    real_action = ActionItem(title="Real task", source_module="core", status="suggested", priority="medium")
    session.add(real_action)
    session.commit()

    seed_demo_data(session, DemoSeedRequest(confirm=True))
    result = clear_demo_data(session, DemoSeedRequest(confirm=True))

    assert result.status == "ok"
    assert result.backup_path is not None
    assert session.exec(select(ActionItem).where(ActionItem.title == "Real task")).first() is not None
    assert session.exec(select(ActionItem).where(ActionItem.source_module == "demo")).first() is None
    assert session.exec(select(Recipe).where(Recipe.source_type == "demo")).first() is None


def test_production_demo_seed_requires_confirmation(session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "production")

    with pytest.raises(ValueError, match="requires explicit confirmation"):
        seed_demo_data(session, DemoSeedRequest(confirm=False))
