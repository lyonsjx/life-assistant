from __future__ import annotations

from collections.abc import Generator
from pathlib import Path

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app import config
from app.core.production import build_production_health, validate_production_configuration
from app.database import get_session
from app.finance_imports.file_utils import ensure_import_folders
from app.finance_imports.import_service import get_import_settings
from app.finance_imports.watcher import start_finance_watcher, stop_finance_watcher, watcher_running
from app.main import app, seed_default_finance_import_data
from app.models import FinanceImportRun, FinanceImportSettings, FinancialAccount, ReviewItem, UserAuth
from app.security.local_network import origin_is_allowed
from app.security.settings import seed_default_security_settings


FIXTURES = Path(__file__).parent / "fixtures"


@pytest.fixture
def session(tmp_path: Path) -> Generator[Session, None, None]:
    test_engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(test_engine)
    with Session(test_engine) as db_session:
        seed_default_security_settings(db_session)
        seed_default_finance_import_data(db_session)
        settings = get_import_settings(db_session)
        settings.default_watch_folder = str(tmp_path / "finance-imports")
        db_session.add(settings)
        db_session.commit()
        yield db_session
    stop_finance_watcher()


@pytest.fixture
def client(session: Session) -> Generator[TestClient, None, None]:
    def get_test_session() -> Generator[Session, None, None]:
        yield session

    app.dependency_overrides[get_session] = get_test_session
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def test_database_url_config_selection(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("DATABASE_URL", "postgres://user:pass@example.railway.internal:5432/railway")

    assert config.database_url().startswith("postgresql+psycopg://")
    assert config.database_type() == "postgres"


def test_local_sqlite_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("APP_ENV", "local")

    assert config.database_url() == "sqlite:///./life_assistant.db"
    assert config.database_type() == "sqlite"


def test_production_requires_database_url(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("DATABASE_URL", raising=False)
    monkeypatch.setenv("APP_ENV", "production")

    with pytest.raises(RuntimeError, match="DATABASE_URL is required"):
        config.database_url()


def test_production_requires_auth_for_protected_routes(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "production")

    response = client.get("/tasks")

    assert response.status_code == 401
    assert response.json()["detail"] == "Authentication setup required"


def test_production_rejects_wildcard_cors(session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", "*")

    assert origin_is_allowed(session, "*", auth_enabled=False) is False
    validate_production_configuration(session)
    review = session.exec(select(ReviewItem).where(ReviewItem.source_object_type == "wildcard_cors")).first()
    assert review is not None


def test_local_dev_allows_loopback_frontend_ports(session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "local")

    assert origin_is_allowed(session, "http://127.0.0.1:5174", auth_enabled=True) is True
    assert origin_is_allowed(session, "http://localhost:5179", auth_enabled=True) is True


def test_production_rejects_unconfigured_loopback_origin(session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("CORS_ALLOWED_ORIGINS", raising=False)

    assert origin_is_allowed(session, "http://127.0.0.1:5174", auth_enabled=True) is False


def test_storage_path_creation_and_writable_health(tmp_path: Path, session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    data_dir = tmp_path / "life-assistant"
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("DATABASE_URL", "postgres://user:pass@example.railway.internal:5432/railway")
    monkeypatch.setenv("FRONTEND_PUBLIC_URL", "https://frontend.example")
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", "https://frontend.example")
    monkeypatch.setenv("LIFE_ASSISTANT_DATA_DIR", str(data_dir))
    paths = config.ensure_storage_dirs()

    assert paths.finance_inbox.exists()
    assert paths.housework_photos.exists()
    assert paths.backups.exists()
    health = build_production_health(session)
    assert health.storage_writable is True
    assert health.backup_folder_writable is True
    assert health.storage_base_path == str(data_dir)
    assert health.cors_configured is True


def test_finance_upload_stores_file_in_configured_directory(client: TestClient, session: Session) -> None:
    settings = get_import_settings(session)
    folders = ensure_import_folders(settings.default_watch_folder)
    account = session.exec(select(FinancialAccount).where(FinancialAccount.name == "TD Chequing")).first()
    assert account is not None

    response = client.post(
        "/finance/imports/upload",
        files={"file": ("td_chequing_sample.csv", (FIXTURES / "td_chequing_sample.csv").read_bytes(), "text/csv")},
        data={"account_mode": "selected", "account_id": str(account.id)},
    )

    assert response.status_code == 200
    run = session.get(FinanceImportRun, response.json()["id"])
    assert run is not None
    assert run.archived_file_path is not None
    assert str(folders.archive) in run.archived_file_path
    assert run.selected_account_id == account.id
    assert run.final_account_id == account.id
    assert run.account_resolution_status == "selected"


def test_production_disables_local_watcher(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    test_engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(test_engine)
    monkeypatch.setenv("APP_ENV", "production")
    with Session(test_engine) as db_session:
        seed_default_security_settings(db_session)
        db_session.add(FinanceImportSettings(default_watch_folder=str(tmp_path / "imports"), watcher_enabled=True))
        db_session.commit()

    start_finance_watcher(test_engine)

    assert watcher_running() is False
    with Session(test_engine) as db_session:
        review = db_session.exec(select(ReviewItem).where(ReviewItem.source_object_type == "finance_file_watcher")).first()
        assert review is not None


def test_finance_watcher_env_flag_defaults_off_in_production(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("LOCAL_FILE_WATCHER_ENABLED", raising=False)
    monkeypatch.delenv("FINANCE_FILE_WATCHER_ENABLED", raising=False)

    assert config.finance_file_watcher_enabled() is False


def test_production_health_excludes_secrets(session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("DATABASE_URL", "postgres://user:secret-password@example:5432/app")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "google-secret")

    health = build_production_health(session).model_dump()
    serialized = str(health)

    assert "secret-password" not in serialized
    assert "google-secret" not in serialized
    assert "database_status" in health


def test_production_uses_encryption_key_for_calendar_tokens_without_extra_warning(session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("DATABASE_URL", "postgres://user:pass@example:5432/app")
    monkeypatch.setenv("FRONTEND_PUBLIC_URL", "https://frontend.up.railway.app")
    monkeypatch.setenv("CORS_ALLOWED_ORIGINS", "https://frontend.up.railway.app")
    monkeypatch.setenv("AUTH_TOKEN_SECRET", "auth-token-secret")
    monkeypatch.setenv("ENCRYPTION_KEY", "stable-encryption-key")
    monkeypatch.delenv("CALENDAR_TOKEN_ENCRYPTION_KEY", raising=False)

    warnings = validate_production_configuration(session)

    assert "CALENDAR_TOKEN_ENCRYPTION_KEY is missing." not in warnings
    assert "Google Calendar token encryption key is missing." not in warnings


def test_google_redirect_mismatch_creates_warning(session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("DATABASE_URL", "postgres://user:pass@example:5432/app")
    monkeypatch.setenv("GOOGLE_CLIENT_ID", "client")
    monkeypatch.setenv("GOOGLE_CLIENT_SECRET", "secret")
    monkeypatch.setenv("BACKEND_PUBLIC_URL", "https://backend.up.railway.app")
    monkeypatch.setenv("GOOGLE_REDIRECT_URI", "https://wrong.example/calendar/google/callback")

    warnings = validate_production_configuration(session)

    assert any("GOOGLE_REDIRECT_URI" in warning for warning in warnings)
    assert session.exec(select(ReviewItem).where(ReviewItem.source_object_type == "google_redirect_uri_mismatch")).first() is not None


def test_review_item_created_for_production_misconfiguration(session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    session.add(UserAuth(username="james", password_hash="", auth_enabled=False))
    session.commit()

    warnings = validate_production_configuration(session)

    assert any("DATABASE_URL" in warning for warning in warnings)
    assert session.exec(select(ReviewItem).where(ReviewItem.source_module == "deployment")).first() is not None
