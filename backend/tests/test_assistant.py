from __future__ import annotations

from collections.abc import Generator
from datetime import date, time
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
from app.assistant.name_resolver import resolve_named_reference
from app.models import (
    ActionItem,
    AssistantConversation,
    AssistantProposal,
    AuditLog,
    FeatureFlag,
    FinancialAccount,
    MealPlan,
    Recipe,
    ScheduleRequest,
    SystemLog,
    ReviewItem,
    TimeBlock,
    TransactionCategory,
)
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


def test_name_resolver_handles_supported_reference_kinds(session: Session) -> None:
    account = FinancialAccount(name="Resolver Infinite Visa", account_type="credit", institution="TD", currency="CAD")
    category = TransactionCategory(name="Resolver Groceries", category_type="expense")
    recipe = Recipe(title="Resolver Black Bean Chili", servings=4)
    meal_plan = MealPlan(week_start_date=date(2026, 5, 18), name="Resolver Protein Week", status="active")
    request = ScheduleRequest(title="Resolver deep work block", requested_category="work", estimated_minutes=60)
    block = TimeBlock(title="Resolver morning gym", category="fitness", date=date(2026, 5, 20), start_time=time(8, 0), end_time=time(9, 0), estimated_minutes=60)
    action = ActionItem(title="Resolver renew library card", source_module="core")
    session.add(account)
    session.add(category)
    session.add(recipe)
    session.add(meal_plan)
    session.add(request)
    session.add(block)
    session.add(action)
    session.commit()

    assert resolve_named_reference(session, "financial_account", "resolver infinite").id == account.id
    assert resolve_named_reference(session, "transaction_category", "resolver grocery").id == category.id
    assert resolve_named_reference(session, "recipe", "resolver black bean").id == recipe.id
    assert resolve_named_reference(session, "meal_plan", "resolver protein").id == meal_plan.id
    assert resolve_named_reference(session, "schedule_request", "resolver deep work").id == request.id
    assert resolve_named_reference(session, "time_block", "resolver morning gym").id == block.id
    assert resolve_named_reference(session, "action_item", "resolver library").id == action.id


def test_ai_intent_creates_schedule_proposal_with_human_preview(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")

    def fake_intent(**kwargs):
        return {
            "summary": "I can turn that into a planner request.",
            "intent": {
                "command_key": "planner.find_slot_for",
                "parameters": {
                    "title": "Call",
                    "estimated_minutes": 30,
                    "earliest_date": "2026-05-20",
                    "latest_date": "2026-05-27",
                    "preferred_window": "morning",
                },
                "confidence": 0.9,
            },
            "proposals": [],
        }

    monkeypatch.setattr("app.assistant.assistant_console.generate_ai_intent_response", fake_intent)
    created = client.post("/assistant/conversations", json={"title": "Planner"})

    response = client.post(f"/assistant/conversations/{created.json()['id']}/messages", json={"content": "Find me 30 minutes for a call this week", "mode": "ai"})

    assert response.status_code == 200
    proposal = response.json()["proposals"][0]
    assert proposal["human_preview"]
    assert proposal["proposal_type"] == "create_schedule_request"
    assert "Call" in proposal["human_preview"]


def test_assistant_proposal_parameter_patch_updates_payload(client: TestClient, session: Session) -> None:
    proposal = create_proposal(
        session,
        [
            {
                "action_type": "create_schedule_request",
                "input": {"title": "Call", "estimated_minutes": 30, "requested_category": "work"},
            }
        ],
    )

    response = client.patch(f"/assistant/proposals/{proposal.id}/parameters", json={"parameters": {"estimated_minutes": 45, "requested_category": "admin"}})

    assert response.status_code == 200
    actions = json.loads(response.json()["proposed_actions_json"])
    assert actions[0]["input"]["estimated_minutes"] == 45
    assert actions[0]["input"]["requested_category"] == "admin"
    assert "45" in response.json()["human_preview"]


def test_new_conversational_commands_happy_and_missing_paths(client: TestClient, session: Session) -> None:
    account = FinancialAccount(name="Amex Cobalt", account_type="credit", institution="American Express")
    meal_plan = MealPlan(week_start_date=date(2026, 5, 18), name="Favorites Week", status="active")
    block = TimeBlock(title="Gym workout", category="fitness", date=date(2026, 5, 20), start_time=time(15, 0), end_time=time(16, 0), estimated_minutes=60)
    session.add(account)
    session.add(meal_plan)
    session.add(block)
    session.commit()

    missing = client.post("/assistant/commands/planner.find_slot_for/run", json={"parameters": {}})
    assert missing.status_code == 200
    assert missing.json()["status"] == "failed"

    slot = client.post(
        "/assistant/commands/planner.find_slot_for/run",
        json={"parameters": {"title": "Call", "estimated_minutes": 30, "earliest_date": "2026-05-20", "latest_date": "2026-05-21", "preferred_window": "morning"}},
    )
    assert slot.status_code == 200
    assert slot.json()["status"] == "completed"
    assert "found" in slot.json()["result_json"]

    move = client.post(
        "/assistant/commands/planner.move_blocks_to_window/run",
        json={"confirmed": True, "parameters": {"time_block_ids": [block.id], "target_window": "morning"}},
    )
    assert move.status_code == 200
    assert move.json()["status"] == "completed"

    meals = client.post("/assistant/commands/meals.plan_by_name/run", json={"confirmed": True, "parameters": {"meal_plan": "favorites"}})
    assert meals.status_code == 200
    assert meals.json()["result_json"]["meal_plan_id"] == meal_plan.id

    finance = client.post("/assistant/commands/finance.review_summary_for_account/run", json={"parameters": {"account": "cobalt"}})
    assert finance.status_code == 200
    assert finance.json()["result_json"]["account_id"] == account.id
