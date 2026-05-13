from __future__ import annotations

import os
from pathlib import Path
import subprocess
from collections.abc import Generator

from fastapi.testclient import TestClient
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from app.database import get_session
from app.main import app
from app.security.settings import seed_default_security_settings


REPO_ROOT = Path(__file__).resolve().parents[2]


def test_dev_health_endpoint_returns_expected_fields() -> None:
    test_engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(test_engine)
    with Session(test_engine) as session:
        seed_default_security_settings(session)

    def get_test_session() -> Generator[Session, None, None]:
        with Session(test_engine) as session:
            yield session

    app.dependency_overrides[get_session] = get_test_session
    with TestClient(app) as client:
        response = client.get("/core/health/dev")
    app.dependency_overrides.clear()

    assert response.status_code == 200
    payload = response.json()
    assert payload["app_status"] == "ok"
    assert "database_status" in payload
    assert "auth_enabled" in payload
    assert "local_network_access_enabled" in payload
    assert "google_calendar_status" in payload
    assert "garmin_integration_status" in payload


def test_dev_scripts_exist_and_are_executable() -> None:
    expected = [
        "dev-start.sh",
        "dev-stop.sh",
        "dev-status.sh",
        "dev-health.sh",
        "setup-env.sh",
        "mobile-url.sh",
        "check-ports.sh",
        "check-deps.sh",
        "doctor.sh",
    ]
    for name in expected:
        path = REPO_ROOT / "scripts" / name
        assert path.exists(), f"{name} is missing"
        assert os.access(path, os.X_OK), f"{name} is not executable"


def test_mobile_url_handles_missing_qrencode() -> None:
    env = os.environ.copy()
    env["PATH"] = "/usr/bin:/bin"
    result = subprocess.run(
        [str(REPO_ROOT / "scripts" / "mobile-url.sh")],
        cwd=REPO_ROOT,
        env=env,
        text=True,
        capture_output=True,
        check=False,
    )

    assert result.returncode == 0
    assert "Frontend:" in result.stdout
    assert "qrencode is not installed" in result.stdout or "QR code for frontend URL" in result.stdout


def test_gitignore_excludes_dev_and_env_files() -> None:
    content = (REPO_ROOT / ".gitignore").read_text()
    assert ".dev/" in content
    assert "*.log" in content
    assert ".env" in content
    assert "backend/.env" in content
    assert "frontend/.env.local" in content
