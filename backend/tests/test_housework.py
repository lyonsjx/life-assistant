from __future__ import annotations

from collections.abc import Generator
from datetime import date
from io import BytesIO
from pathlib import Path

from fastapi.testclient import TestClient
from PIL import Image
import pytest
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from app.database import get_session
from app.housework.seed import seed_default_housework_data
from app.main import app, seed_default_finance_import_data, seed_default_schedule_data
from app.meals.seed import seed_default_meals_data


def tiny_png() -> bytes:
    buffer = BytesIO()
    Image.new("RGB", (2, 2), color=(255, 255, 255)).save(buffer, format="PNG")
    return buffer.getvalue()


@pytest.fixture
def client(tmp_path: Path) -> Generator[TestClient, None, None]:
    test_engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    SQLModel.metadata.create_all(test_engine)
    with Session(test_engine) as session:
        seed_default_schedule_data(session)
        seed_default_finance_import_data(session)
        seed_default_meals_data(session)
        seed_default_housework_data(session)

    def get_test_session() -> Generator[Session, None, None]:
        with Session(test_engine) as session:
            yield session

    app.dependency_overrides[get_session] = get_test_session
    with TestClient(app) as test_client:
        response = test_client.patch(
            "/housework/settings",
            json={"photo_storage_folder": str(tmp_path / "housework" / "photos")},
        )
        assert response.status_code == 200
        yield test_client
    app.dependency_overrides.clear()


def create_room(client: TestClient, name: str = "Test Room") -> dict:
    response = client.post(
        "/housework/rooms",
        json={"name": name, "room_type": "general", "priority": "medium", "active": True},
    )
    assert response.status_code == 201
    return response.json()


def create_job(client: TestClient, title: str, minutes: int = 15, status: str = "approved", room_id: int | None = None) -> dict:
    response = client.post(
        "/housework/jobs",
        json={
            "room_id": room_id,
            "zone_id": None,
            "title": title,
            "description": "Small test job",
            "job_type": "tidy",
            "source": "manual",
            "source_photo_id": None,
            "source_assessment_id": None,
            "priority": "medium",
            "effort_level": "small",
            "estimated_minutes": minutes,
            "minimum_chunk_minutes": 10,
            "maximum_chunk_minutes": 20,
            "recurrence_rule": None,
            "status": status,
            "due_date": None,
            "notes": None,
        },
    )
    assert response.status_code == 201
    return response.json()


def test_creating_rooms_and_zones(client: TestClient) -> None:
    room = create_room(client, "Hall Closet")
    zone = client.post(
        f"/housework/rooms/{room['id']}/zones",
        json={"room_id": room["id"], "name": "Top shelf", "priority": "low", "active": True},
    )

    assert zone.status_code == 201
    assert zone.json()["room_id"] == room["id"]
    assert zone.json()["name"] == "Top shelf"


def test_uploading_photo_metadata(client: TestClient) -> None:
    room = create_room(client, "Photo Room")
    response = client.post(
        "/housework/photos/upload",
        files={"file": ("room.png", tiny_png(), "image/png")},
        data={"room_id": str(room["id"]), "notes": "kitchen counter photo"},
    )

    assert response.status_code == 201
    payload = response.json()
    assert payload["duplicate"] is False
    assert payload["photo"]["room_id"] == room["id"]
    assert payload["photo"]["stored_file_path"].endswith(".png")


def test_duplicate_photo_file_hash_detection(client: TestClient) -> None:
    photo_bytes = tiny_png()
    first = client.post("/housework/photos/upload", files={"file": ("first.png", photo_bytes, "image/png")})
    second = client.post("/housework/photos/upload", files={"file": ("second.png", photo_bytes, "image/png")})

    assert first.status_code == 201
    assert second.status_code == 201
    assert second.json()["duplicate"] is True
    assert second.json()["photo"]["id"] == first.json()["photo"]["id"]


def test_upload_rejects_oversized_photo(client: TestClient) -> None:
    response = client.post(
        "/housework/photos/upload",
        files={"file": ("huge.png", b"x" * (10 * 1024 * 1024 + 1), "image/png")},
    )

    assert response.status_code == 400
    assert "10 MB" in response.json()["detail"]


def test_room_photo_inventory_requires_openai_key(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    room = create_room(client, "Vision Room")
    upload = client.post(
        "/housework/photos/upload",
        files={"file": ("vision.png", tiny_png(), "image/png")},
        data={"room_id": str(room["id"])},
    )

    response = client.post(
        f"/housework/rooms/{room['id']}/generate-job-inventory",
        json={"photo_ids": [upload.json()["photo"]["id"]]},
    )

    assert response.status_code == 503
    assert "OPENAI_API_KEY" in response.json()["detail"]


def test_room_photo_inventory_generates_suggested_jobs(
    client: TestClient,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv("OPENAI_API_KEY", "test-key")
    room = create_room(client, "Kitchen Vision")
    existing = create_job(client, "Wipe down kitchen counters", room_id=room["id"])
    upload = client.post(
        "/housework/photos/upload",
        files={"file": ("kitchen.png", tiny_png(), "image/png")},
        data={"room_id": str(room["id"])},
    )
    photo_id = upload.json()["photo"]["id"]

    def fake_inventory(*, image_paths, room_name, room_type, existing_job_titles, model=None):  # noqa: ANN001
        assert room_name == "Kitchen Vision"
        assert existing["title"] in existing_job_titles
        assert len(image_paths) == 1
        return {
            "summary": "Kitchen recurring job inventory.",
            "suggested_jobs": [
                {
                    "title": "Wipe down kitchen counters",
                    "description": "Duplicate from the existing job list.",
                    "estimated_minutes": 10,
                    "minimum_chunk_minutes": 5,
                    "maximum_chunk_minutes": 15,
                    "recurrence": "weekly",
                    "priority": "medium",
                    "effort_level": "tiny",
                },
                {
                    "title": "Clean inside microwave",
                    "description": "Wipe the tray and interior walls so splatter does not build up.",
                    "zone_hint": "microwave",
                    "estimated_minutes": 12,
                    "minimum_chunk_minutes": 5,
                    "maximum_chunk_minutes": 15,
                    "recurrence": "monthly",
                    "priority": "medium",
                    "effort_level": "small",
                },
            ],
        }

    monkeypatch.setattr("app.housework.routes.generate_cleaning_job_inventory", fake_inventory)

    response = client.post(
        f"/housework/rooms/{room['id']}/generate-job-inventory",
        json={"photo_ids": [photo_id]},
    )

    assert response.status_code == 200
    jobs = response.json()
    assert len(jobs) == 1
    assert jobs[0]["title"] == "Clean inside microwave"
    assert jobs[0]["status"] == "suggested"
    assert jobs[0]["source"] == "vision_inventory"
    assert jobs[0]["recurrence_rule"] == "FREQ=MONTHLY"
    assert jobs[0]["source_photo_id"] == photo_id
    assessments = client.get("/housework/assessments").json()
    inventory_assessments = [item for item in assessments if item["assessment_source"] == "vision_inventory"]
    assert len(inventory_assessments) == 1
    assert inventory_assessments[0]["clutter_score"] is None
    assert inventory_assessments[0]["cleanliness_score"] is None
    chunks = client.get("/housework/chunks").json()
    assert any(chunk["cleaning_job_id"] == jobs[0]["id"] and chunk["status"] == "suggested" for chunk in chunks)


def test_manual_cleaning_job_creation(client: TestClient) -> None:
    job = create_job(client, "Reset desk", minutes=15)
    chunks = client.get("/housework/chunks").json()

    assert job["title"] == "Reset desk"
    assert any(chunk["cleaning_job_id"] == job["id"] for chunk in chunks)


def test_splitting_large_job_into_chunks(client: TestClient) -> None:
    job = create_job(client, "Clean kitchen", minutes=60)
    response = client.post(f"/housework/jobs/{job['id']}/split", json={"chunk_minutes": 15})

    assert response.status_code == 200
    chunks = response.json()
    assert len(chunks) >= 4
    assert all(chunk["estimated_minutes"] <= 20 for chunk in chunks)


def test_approving_suggested_job(client: TestClient) -> None:
    job = create_job(client, "Photo-based bedroom reset", minutes=20, status="suggested")
    response = client.post(f"/housework/jobs/{job['id']}/approve")

    assert response.status_code == 200
    assert response.json()["status"] == "approved"
    chunks = client.get("/housework/chunks").json()
    approved = [chunk for chunk in chunks if chunk["cleaning_job_id"] == job["id"]]
    assert approved
    assert all(chunk["status"] == "approved" for chunk in approved)


def test_scheduling_chunks_respects_max_daily_minutes(client: TestClient) -> None:
    client.patch("/housework/settings", json={"max_housework_minutes_per_day": 30, "max_housework_days_per_week": 5})
    create_job(client, "Vacuum living room", minutes=20)
    create_job(client, "Wipe kitchen", minutes=20)

    response = client.post("/housework/schedule/generate-week", json={"week_start": date.today().isoformat()})

    assert response.status_code == 200
    minutes_by_date = response.json()["minutes_by_date"]
    assert minutes_by_date
    assert all(minutes <= 30 for minutes in minutes_by_date.values())
    assert response.json()["schedule_requests"]


def test_scheduling_chunk_creates_schedule_request(client: TestClient) -> None:
    create_job(client, "Request a kitchen reset", minutes=15)
    chunk = client.get("/housework/chunks").json()[0]

    response = client.post(f"/housework/chunks/{chunk['id']}/request-schedule", json={"date": date.today().isoformat()})

    assert response.status_code == 200
    payload = response.json()
    assert payload["source_module"] == "housework"
    assert payload["source_object_type"] == "CleaningJobChunk"
    assert payload["source_object_id"] == chunk["id"]
    assert payload["requested_category"] == "housework"


def test_avoiding_over_scheduling(client: TestClient) -> None:
    client.patch(
        "/housework/settings",
        json={"max_housework_minutes_per_day": 30, "max_housework_days_per_week": 1, "preferred_housework_days": "[0]"},
    )
    create_job(client, "One focused reset", minutes=20)
    create_job(client, "Second focused reset", minutes=20)

    response = client.post("/housework/schedule/generate-week", json={"week_start": date.today().isoformat()})

    assert response.status_code == 200
    payload = response.json()
    assert len(payload["scheduled_chunks"]) == 1
    assert payload["unscheduled_jobs"]
    assert payload["warnings"]


def test_marking_chunk_complete_updates_planner_block(client: TestClient) -> None:
    create_job(client, "Complete scheduled chunk", minutes=15)
    generated = client.post("/housework/schedule/generate-day", json={"date": date.today().isoformat()}).json()
    chunk_id = generated["scheduled_chunks"][0]["id"]

    response = client.post(f"/housework/chunks/{chunk_id}/complete")

    assert response.status_code == 200
    assert response.json()["status"] == "completed"
    week = client.get(f"/schedule/week?week_start={date.today().isoformat()}").json()
    housework_blocks = [
        block for day in week["days"] for block in day["time_blocks"] if block["category"] == "housework"
    ]
    assert all(block["source_id"] != chunk_id for block in housework_blocks)


def test_completing_all_chunks_completes_parent_job(client: TestClient) -> None:
    job = create_job(client, "Complete every bedroom chunk", minutes=30)
    chunks = [chunk for chunk in client.get("/housework/chunks").json() if chunk["cleaning_job_id"] == job["id"]]

    for chunk in chunks:
        response = client.post(f"/housework/chunks/{chunk['id']}/complete")
        assert response.status_code == 200

    job_response = client.get(f"/housework/jobs/{job['id']}")
    assert job_response.status_code == 200
    assert job_response.json()["status"] == "completed"


def test_skipping_chunk_creates_review_item(client: TestClient) -> None:
    job = create_job(client, "Skip and review this chunk", minutes=10)
    chunk = [item for item in client.get("/housework/chunks").json() if item["cleaning_job_id"] == job["id"]][0]

    response = client.post(f"/housework/chunks/{chunk['id']}/skip")

    assert response.status_code == 200
    review_items = client.get("/core/review?source_module=housework").json()
    assert any(item["source_object_id"] == chunk["id"] and "Reschedule skipped housework" in item["title"] for item in review_items)


def test_low_stock_supplies(client: TestClient) -> None:
    response = client.post(
        "/housework/supplies",
        json={
            "name": "All-purpose cleaner",
            "category": "cleaner",
            "room_id": None,
            "quantity": 1,
            "unit": "bottle",
            "low_stock_threshold": 2,
            "staple": True,
            "active": True,
        },
    )
    assert response.status_code == 201

    low_stock = client.get("/housework/supplies/low-stock")
    assert low_stock.status_code == 200
    assert low_stock.json()[0]["name"] == "All-purpose cleaner"


def test_dashboard_summary(client: TestClient) -> None:
    create_job(client, "Dashboard quick reset", minutes=10, status="approved")
    create_job(client, "Dashboard suggestion", minutes=15, status="suggested")

    response = client.get("/housework/dashboard")

    assert response.status_code == 200
    payload = response.json()
    assert payload["quick_jobs"]
    assert payload["suggested_jobs_needing_review"]
    assert "review_items" in payload
    assert "schedule_requests" in payload
    assert "schedule_conflicts" in payload


def test_weekly_review_housework_summary(client: TestClient) -> None:
    create_job(client, "Weekly review housework", minutes=15)
    generated = client.post("/housework/schedule/generate-day", json={"date": date.today().isoformat()}).json()
    client.post(f"/housework/chunks/{generated['scheduled_chunks'][0]['id']}/complete")

    response = client.get(f"/dashboard/weekly-review?week_start={date.today().isoformat()}")

    assert response.status_code == 200
    summary = response.json()["housework_summary"]
    assert summary["completed"] >= 1
    assert summary["completed_minutes"] >= 15


def test_conflict_detection_for_overloaded_housework_day(client: TestClient) -> None:
    client.patch("/housework/settings", json={"max_housework_minutes_per_day": 10})
    client.post(
        "/scheduling/requests",
        json={
            "title": "Manual housework overload",
            "source_module": "housework",
            "source_object_type": "test",
            "source_object_id": 999,
            "requested_category": "housework",
            "estimated_minutes": 15,
            "priority": "high",
            "rigidity": "flexible",
            "earliest_date": date.today().isoformat(),
            "latest_date": date.today().isoformat(),
        },
    )
    client.post("/scheduling/requests/process-pending")

    response = client.post(f"/scheduling/conflicts/detect?start_date={date.today().isoformat()}&end_date={date.today().isoformat()}")

    assert response.status_code == 200
    conflicts = response.json()
    assert any(conflict["source_module"] == "housework" and conflict["conflict_type"] == "category_limit_exceeded" for conflict in conflicts)


def test_photo_assessment_failure_creates_review_item(client: TestClient) -> None:
    client.patch("/housework/settings", json={"analysis_enabled": True, "analysis_provider": "vision_model"})
    upload = client.post("/housework/photos/upload", files={"file": ("analysis.png", tiny_png(), "image/png")})
    photo_id = upload.json()["photo"]["id"]

    response = client.post(f"/housework/photos/{photo_id}/analyze", json={})

    assert response.status_code == 200
    assert response.json()["status"] == "failed"
    review_items = client.get("/core/review?source_module=housework").json()
    assert any(item["source_object_id"] == response.json()["id"] and "Photo analysis" in item["title"] for item in review_items)


def test_planner_time_block_creation_hook(client: TestClient) -> None:
    create_job(client, "Calendar-ready housework", minutes=15)
    response = client.post("/housework/schedule/generate-day", json={"date": date.today().isoformat()})

    assert response.status_code == 200
    block = response.json()["time_blocks"][0]
    assert block["category"] == "housework"
    assert block["source_type"] == "CleaningJobChunk"
    assert block["source_schedule_request_id"] is not None
    assert block["sync_to_google_calendar"] is True
