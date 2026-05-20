from __future__ import annotations

from collections.abc import Generator
from datetime import timedelta

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.auth.password import verify_password
from app.auth.tokens import now_utc
from app.database import get_session
from app.main import app
from app.models import AuthSession, AuditLog, LoginAttempt, ReviewItem, SystemLog, UserAuth
from app.security.settings import seed_default_security_settings


@pytest.fixture
def session() -> Generator[Session, None, None]:
    test_engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(test_engine)
    with Session(test_engine) as db_session:
        seed_default_security_settings(db_session)
        yield db_session


@pytest.fixture
def client(session: Session) -> Generator[TestClient, None, None]:
    def get_test_session() -> Generator[Session, None, None]:
        yield session

    app.dependency_overrides[get_session] = get_test_session
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def setup_login(client: TestClient) -> dict:
    response = client.post("/auth/setup", json={"username": "james", "password": "correct horse battery", "display_name": "James"})
    assert response.status_code == 201
    return response.json()


def auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def test_first_auth_setup_hashes_password(client: TestClient, session: Session) -> None:
    payload = setup_login(client)

    user = session.exec(select(UserAuth)).first()
    assert user is not None
    assert user.password_hash != "correct horse battery"
    assert verify_password("correct horse battery", user.password_hash)
    assert payload["access_token"]


def test_login_success_and_failure_records_attempt(client: TestClient, session: Session) -> None:
    setup_login(client)

    failed = client.post("/auth/login", json={"username": "james", "password": "wrong"})
    assert failed.status_code == 401
    success = client.post("/auth/login", json={"username": "james", "password": "correct horse battery"})
    assert success.status_code == 200

    attempts = session.exec(select(LoginAttempt).order_by(LoginAttempt.created_at)).all()
    assert [attempt.success for attempt in attempts][-2:] == [False, True]


def test_login_page_password_reset_requires_code_in_production(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    setup_login(client)
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.delenv("LOGIN_PASSWORD_RESET_CODE", raising=False)
    monkeypatch.delenv("LIFE_ASSISTANT_PASSWORD_RESET_CODE", raising=False)

    response = client.post("/auth/reset-password", json={"username": "james", "new_password": "new horse battery"})

    assert response.status_code == 503
    assert "LOGIN_PASSWORD_RESET_CODE" in response.json()["detail"]


def test_login_page_password_reset_with_code_changes_password_and_logs_in(client: TestClient, session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    original = setup_login(client)
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("LOGIN_PASSWORD_RESET_CODE", "owner-reset-code")

    response = client.post(
        "/auth/reset-password",
        json={
            "username": "james",
            "reset_code": "owner-reset-code",
            "new_password": "new horse battery",
            "trusted_device": True,
        },
    )

    assert response.status_code == 200
    payload = response.json()
    assert payload["access_token"]
    assert payload["user"]["username"] == "james"
    user = session.exec(select(UserAuth)).first()
    assert user is not None
    assert verify_password("new horse battery", user.password_hash)
    assert not verify_password("correct horse battery", user.password_hash)
    old_session = session.get(AuthSession, original["session"]["id"])
    assert old_session is not None and old_session.revoked_at is not None
    assert session.exec(select(AuditLog).where(AuditLog.action == "password_reset_from_login")).first() is not None

    old_password = client.post("/auth/login", json={"username": "james", "password": "correct horse battery"})
    new_password = client.post("/auth/login", json={"username": "james", "password": "new horse battery"})
    assert old_password.status_code == 401
    assert new_password.status_code == 200


def test_login_page_password_reset_rejects_wrong_code(client: TestClient, session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    setup_login(client)
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("LOGIN_PASSWORD_RESET_CODE", "owner-reset-code")

    response = client.post(
        "/auth/reset-password",
        json={"username": "james", "reset_code": "wrong", "new_password": "new horse battery"},
    )

    assert response.status_code == 401
    user = session.exec(select(UserAuth)).first()
    assert user is not None
    assert verify_password("correct horse battery", user.password_hash)


def test_rate_limiting_creates_system_log_and_review_item(client: TestClient, session: Session) -> None:
    setup_login(client)

    for _ in range(6):
        client.post("/auth/login", json={"username": "james", "password": "wrong"})

    assert session.exec(select(SystemLog).where(SystemLog.module == "auth")).first() is not None
    assert session.exec(select(ReviewItem).where(ReviewItem.source_module == "auth")).first() is not None


def test_protected_endpoint_requires_auth_after_setup(client: TestClient) -> None:
    payload = setup_login(client)

    unauthorized = client.get("/tasks")
    assert unauthorized.status_code == 401

    authorized = client.get("/tasks", headers=auth_headers(payload["access_token"]))
    assert authorized.status_code == 200


def test_authenticated_requests_do_not_write_session_last_seen(client: TestClient, session: Session) -> None:
    payload = setup_login(client)
    row = session.get(AuthSession, payload["session"]["id"])
    assert row is not None
    original_last_seen = now_utc() - timedelta(days=1)
    row.last_seen_at = original_last_seen
    session.add(row)
    session.commit()

    response = client.get("/tasks", headers=auth_headers(payload["access_token"]))

    assert response.status_code == 200
    session.refresh(row)
    assert row.last_seen_at == original_last_seen.replace(tzinfo=None)


def test_logout_revokes_session(client: TestClient, session: Session) -> None:
    payload = setup_login(client)

    response = client.post("/auth/logout", headers=auth_headers(payload["access_token"]))
    assert response.status_code == 200
    row = session.get(AuthSession, payload["session"]["id"])
    assert row is not None and row.revoked_at is not None


def test_refresh_renews_access_token(client: TestClient) -> None:
    payload = setup_login(client)

    response = client.post("/auth/refresh", json={"refresh_token": payload["refresh_token"]})
    assert response.status_code == 200
    assert response.json()["access_token"] != payload["access_token"]


def test_reauth_required_for_sensitive_route(client: TestClient, session: Session) -> None:
    payload = setup_login(client)
    row = session.get(AuthSession, payload["session"]["id"])
    assert row is not None
    row.reauthenticated_at = now_utc() - timedelta(hours=1)
    session.add(row)
    session.commit()

    response = client.patch("/security/local-network", headers=auth_headers(payload["access_token"]), json={"local_network_access_enabled": False})
    assert response.status_code == 403

    reauthed = client.post("/auth/reauth", headers=auth_headers(payload["access_token"]), json={"password": "correct horse battery"})
    assert reauthed.status_code == 200


def test_security_settings_update_writes_audit_log(client: TestClient, session: Session, monkeypatch: pytest.MonkeyPatch) -> None:
    import app.security.routes as security_routes

    monkeypatch.setattr(security_routes, "create_database_backup", lambda *args, **kwargs: None)
    payload = setup_login(client)

    response = client.patch(
        "/security/local-network",
        headers=auth_headers(payload["access_token"]),
        json={"local_network_access_enabled": False},
    )

    assert response.status_code == 200
    assert session.exec(select(AuditLog).where(AuditLog.module == "security")).first() is not None


def test_wildcard_cors_rejected_when_auth_enabled(client: TestClient) -> None:
    payload = setup_login(client)

    response = client.post(
        "/security/allowed-origins",
        headers=auth_headers(payload["access_token"]),
        json={"origin": "*"},
    )

    assert response.status_code == 400


def test_trusted_session_gets_longer_lifetime(client: TestClient) -> None:
    setup_login(client)

    response = client.post(
        "/auth/login",
        json={"username": "james", "password": "correct horse battery", "trusted_device": True},
    )

    assert response.status_code == 200
    assert response.json()["session"]["trusted_device"] is True
    assert response.json()["refresh_expires_at"] > response.json()["expires_at"]
