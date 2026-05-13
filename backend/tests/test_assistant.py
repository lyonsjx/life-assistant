from __future__ import annotations

from collections.abc import Generator
import json

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.assistant.command_registry import seed_command_registry
from app.core.feature_flags import seed_default_feature_flags
from app.database import get_session
from app.housework.seed import seed_default_housework_data
from app.insights.rules import seed_default_insight_rules
from app.main import app, seed_default_finance_import_data, seed_default_schedule_data
from app.meals.seed import seed_default_meals_data
from app.models import ActionItem, AssistantConversation, AssistantProposal, AuditLog, FeatureFlag, ReviewItem, SystemLog
from app.scheduling.seed import seed_default_scheduling_data


@pytest.fixture
def session() -> Generator[Session, None, None]:
    test_engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(test_engine)
    with Session(test_engine) as db_session:
        seed_default_schedule_data(db_session)
        seed_default_scheduling_data(db_session)
        seed_default_finance_import_data(db_session)
        seed_default_meals_data(db_session)
        seed_default_housework_data(db_session)
        seed_default_feature_flags(db_session)
        seed_default_insight_rules(db_session)
        seed_command_registry(db_session)
        yield db_session


@pytest.fixture
def client(session: Session) -> Generator[TestClient, None, None]:
    def get_test_session() -> Generator[Session, None, None]:
        yield session

    app.dependency_overrides[get_session] = get_test_session
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


def set_flag(session: Session, key: str, enabled: bool) -> None:
    flag = session.exec(select(FeatureFlag).where(FeatureFlag.key == key)).first()
    if flag is None:
        flag = FeatureFlag(key=key, enabled=enabled)
    else:
        flag.enabled = enabled
    session.add(flag)
    session.commit()


def create_proposal(session: Session, actions: list[dict], *, title: str = "Test proposal") -> AssistantProposal:
    proposal = AssistantProposal(
        title=title,
        description="Test",
        proposal_type="create_action",
        risk_level="low",
        proposed_actions_json=json.dumps(actions),
    )
    session.add(proposal)
    session.commit()
    session.refresh(proposal)
    return proposal


def test_command_registry_lists_and_searches(client: TestClient) -> None:
    listed = client.get("/assistant/commands")
    searched = client.get("/assistant/commands/search?q=garmin")

    assert listed.status_code == 200
    assert any(command["command_key"] == "open.today" for command in listed.json())
    assert searched.status_code == 200
    assert any("Garmin" in command["title"] for command in searched.json())


def test_command_execution_creates_action_item(client: TestClient, session: Session) -> None:
    response = client.post(
        "/assistant/commands/action.add/run",
        json={"confirmed": True, "parameters": {"title": "Review command palette"}},
    )

    assert response.status_code == 200
    assert response.json()["status"] == "completed"
    saved = session.exec(select(ActionItem).where(ActionItem.title == "Review command palette")).first()
    assert saved is not None


def test_disabled_feature_disables_command(client: TestClient, session: Session) -> None:
    set_flag(session, "insights_enabled", False)

    response = client.get("/assistant/commands")

    insight_command = next(command for command in response.json() if command["command_key"] == "open.insights")
    assert insight_command["available"] is False
    assert "insights_enabled" in insight_command["disabled_reason"]


def test_assistant_conversation_and_message_flow(client: TestClient, session: Session) -> None:
    created = client.post("/assistant/conversations", json={"title": "Today"})
    assert created.status_code == 201

    message = client.post(f"/assistant/conversations/{created.json()['id']}/messages", json={"content": "What do I need to deal with today?"})

    assert message.status_code == 200
    payload = message.json()
    assert "review item" in payload["assistant_message"]["content"].lower()
    conversation = session.get(AssistantConversation, created.json()["id"])
    assert conversation is not None
    assert conversation.title == "Today"


def test_context_builder_excludes_secrets(client: TestClient, session: Session) -> None:
    response = client.post("/assistant/context/preview")

    assert response.status_code == 200
    dumped = json.dumps(response.json()).lower()
    assert "access_token" not in dumped
    assert "client_secret" not in dumped
    assert "password" not in dumped


def test_proposal_validation_accepts_allowed_action(client: TestClient, session: Session) -> None:
    proposal = create_proposal(
        session,
        [{"action_type": "create_action_item", "input": {"title": "Allowed action", "source_module": "assistant"}}],
    )

    response = client.post(f"/assistant/proposals/{proposal.id}/validate")

    assert response.status_code == 200
    assert response.json()["validation_errors_json"] in {None, "[]"}


def test_proposal_validation_rejects_disallowed_action(client: TestClient, session: Session) -> None:
    proposal = create_proposal(session, [{"action_type": "delete_database", "input": {}}])

    response = client.post(f"/assistant/proposals/{proposal.id}/validate")

    assert response.status_code == 200
    assert "not allowed" in response.json()["validation_errors_json"]


def test_proposal_approval_executes_and_writes_audit_log(client: TestClient, session: Session) -> None:
    set_flag(session, "assistant_write_actions_enabled", True)
    proposal = create_proposal(
        session,
        [{"action_type": "create_action_item", "input": {"title": "Approved action", "source_module": "assistant"}}],
    )

    response = client.post(f"/assistant/proposals/{proposal.id}/approve")

    assert response.status_code == 200
    assert response.json()["status"] == "applied"
    assert session.exec(select(ActionItem).where(ActionItem.title == "Approved action")).first() is not None
    assert session.exec(select(AuditLog).where(AuditLog.action == "apply_assistant_action")).first() is not None


def test_failed_proposal_execution_writes_system_log_and_review_item(client: TestClient, session: Session) -> None:
    set_flag(session, "assistant_write_actions_enabled", True)
    proposal = create_proposal(
        session,
        [{"action_type": "create_action_item", "input": {"title": "Bad action", "source_module": "assistant", "estimated_minutes": -1}}],
    )

    response = client.post(f"/assistant/proposals/{proposal.id}/approve")

    assert response.status_code == 200
    assert response.json()["status"] == "failed"
    assert session.exec(select(SystemLog).where(SystemLog.module == "assistant", SystemLog.level == "error")).first() is not None
    assert session.exec(select(ReviewItem).where(ReviewItem.source_module == "assistant", ReviewItem.status == "open")).first() is not None


def test_ai_disabled_does_not_break_deterministic_assistant(client: TestClient) -> None:
    created = client.post("/assistant/conversations", json={})

    response = client.post(f"/assistant/conversations/{created.json()['id']}/messages", json={"content": "Summarize today", "mode": "ai"})

    assert response.status_code == 200
    assert response.json()["assistant_message"]["content"]


def test_history_delete_works(client: TestClient) -> None:
    created = client.post("/assistant/conversations", json={"title": "Delete me"})

    deleted = client.delete(f"/assistant/conversations/{created.json()['id']}")

    assert deleted.status_code == 204
    assert client.get(f"/assistant/conversations/{created.json()['id']}").status_code == 404
