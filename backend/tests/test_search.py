from __future__ import annotations

from collections.abc import Generator
from datetime import date, time

from fastapi.testclient import TestClient
import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.core.feature_flags import seed_default_feature_flags
from app.database import get_session
from app.main import app
from app.models import (
    ActionItem,
    CleaningJob,
    FeatureFlag,
    GarminActivityImport,
    ModuleSetting,
    ReviewItem,
    SystemLog,
    TimeBlock,
    Transaction,
)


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


def add(session: Session, item):
    session.add(item)
    session.commit()
    session.refresh(item)
    return item


def search(client: TestClient, query: str) -> dict:
    response = client.get("/search", params={"q": query})
    assert response.status_code == 200
    return response.json()


def test_search_action_items(client: TestClient, session: Session) -> None:
    add(session, ActionItem(title="Review insurance paperwork", description="Check the updated policy", source_module="core"))

    payload = search(client, "insurance")

    assert any(result["source_object_type"] == "ActionItem" and result["title"] == "Review insurance paperwork" for result in payload["results"])


def test_search_review_items(client: TestClient, session: Session) -> None:
    add(session, ReviewItem(source_module="finance", title="Import needs account mapping", description="TD file needs review", severity="warning"))

    payload = search(client, "account mapping")

    assert any(result["source_object_type"] == "ReviewItem" for result in payload["results"])


def test_search_time_blocks(client: TestClient, session: Session) -> None:
    add(
        session,
        TimeBlock(
            title="Long run",
            category="fitness",
            date=date.today(),
            start_time=time(8, 0),
            end_time=time(9, 30),
            estimated_minutes=90,
        ),
    )

    payload = search(client, "long run")

    assert any(result["source_object_type"] == "TimeBlock" and result["source_module"] == "planner" for result in payload["results"])


@pytest.mark.skip(reason="Finance search is disabled in the focused app.")
def test_search_finance_transactions_by_merchant(client: TestClient, session: Session) -> None:
    add(
        session,
        Transaction(
            date=date.today(),
            description="Coffee shop purchase",
            merchant="Starbucks",
            amount=-6.42,
            currency="CAD",
            reviewed=False,
        ),
    )

    payload = search(client, "starbucks")

    result = next(result for result in payload["results"] if result["source_object_type"] == "Transaction")
    assert result["source_module"] == "finance"
    assert result["status"] == "needs_review"


@pytest.mark.skip(reason="Housework search is disabled in the focused app.")
def test_search_housework_jobs(client: TestClient, session: Session) -> None:
    add(session, CleaningJob(title="Kitchen reset", description="Counters and sink", job_type="room_reset"))

    payload = search(client, "kitchen")

    assert any(result["source_object_type"] == "CleaningJob" for result in payload["results"])


def test_search_garmin_activities(client: TestClient, session: Session) -> None:
    add(session, GarminActivityImport(garmin_activity_id="abc123", activity_name="Waterfront run", activity_type="running"))

    payload = search(client, "waterfront")

    assert any(result["source_module"] == "garmin" and result["source_object_type"] == "GarminActivityImport" for result in payload["results"])


def test_search_settings_shortcuts(client: TestClient) -> None:
    payload = search(client, "security settings")

    assert any(result["source_object_type"] == "SettingsShortcut" and result["title"] == "Security Settings" for result in payload["results"])


def test_search_does_not_return_secret_details(client: TestClient, session: Session) -> None:
    add(session, SystemLog(level="warning", module="auth", message="Session warning", details_json='{"token": "secret-refresh-token"}'))

    payload = search(client, "secret-refresh-token")

    assert payload["results"] == []


def test_disabled_module_results_are_hidden(client: TestClient, session: Session) -> None:
    add(session, Transaction(date=date.today(), description="Hidden merchant purchase", merchant="HiddenMerchant", amount=-12, currency="CAD"))
    flag = session.exec(select(FeatureFlag).where(FeatureFlag.key == "finance_enabled")).first()
    assert flag is not None
    flag.enabled = False
    session.add(flag)
    session.commit()

    payload = search(client, "HiddenMerchant")

    assert payload["results"] == []


def test_disabled_module_setting_hides_results(client: TestClient, session: Session) -> None:
    add(session, CleaningJob(title="Bedroom reset", description="Clear surfaces", job_type="room_reset"))
    add(session, ModuleSetting(module_key="housework", enabled=False, setup_status="disabled"))

    payload = search(client, "bedroom reset")

    assert payload["results"] == []


def test_empty_query_returns_empty_list(client: TestClient) -> None:
    payload = search(client, "")

    assert payload["results"] == []
    assert payload["grouped_counts"] == {}
