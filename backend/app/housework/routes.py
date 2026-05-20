from __future__ import annotations

import json
import re
from datetime import date, timedelta
from pathlib import Path

from fastapi import APIRouter, Depends, File, Form, HTTPException, Response, UploadFile, status
from sqlmodel import SQLModel, Session, select

from ..assistant.openai_client import generate_cleaning_job_inventory
from ..assistant.safety import openai_configured
from ..core.audit_log import record_audit_log
from ..core.system_log import record_system_log
from ..database import get_session
from ..models import (
    CleaningJob,
    CleaningJobChunk,
    CleaningJobChunkRead,
    CleaningJobChunkUpdate,
    CleaningJobCreate,
    CleaningJobRead,
    CleaningJobSplitRequest,
    CleaningJobUpdate,
    CleaningTemplate,
    CleaningTemplateCreate,
    CleaningTemplateRead,
    CleaningTemplateUpdate,
    HomePhoto,
    HomePhotoAnalyzeRequest,
    HomePhotoAssessment,
    HomePhotoAssessmentRead,
    HomePhotoAssessmentUpdate,
    HomePhotoRead,
    HomePhotoUpdate,
    HomePhotoUploadResult,
    HomeRoom,
    HomeRoomCreate,
    HomeRoomRead,
    HomeRoomUpdate,
    HomeZone,
    HomeZoneCreate,
    HomeZoneRead,
    HomeZoneUpdate,
    HouseworkDashboardSummary,
    HouseworkScheduleGenerateRequest,
    HouseworkScheduleResult,
    HouseworkSettings,
    HouseworkSettingsRead,
    HouseworkSettingsUpdate,
    HouseworkSupply,
    HouseworkSupplyCreate,
    HouseworkSupplyRead,
    HouseworkSupplyUpdate,
    ReviewItem,
    ScheduleConflict,
    ScheduleRequest,
    ScheduleRequestRead,
    TimeBlock,
    utc_now,
)
from .job_generation import create_chunks_for_job, effort_for_minutes, suggest_jobs_from_assessment
from .photo_analysis import get_photo_analysis_provider
from .photo_storage import compute_file_hash, ensure_photo_storage, privacy_warning_for, store_photo, supported_photo_filename
from .scheduling import (
    add_minutes,
    complete_chunk,
    get_housework_settings,
    schedule_chunks,
    skip_chunk,
    week_start_for,
)
from .scheduling_hooks import create_housework_chunk_schedule_request
from .seed import seed_default_housework_data
from .supplies import list_low_stock_supplies


router = APIRouter(prefix="/housework", tags=["housework"])

MAX_PHOTO_UPLOAD_BYTES = 10 * 1024 * 1024


class GenerateJobInventoryRequest(SQLModel):
    photo_ids: list[int] | None = None


RECURRENCE_TO_RRULE = {
    "daily": "FREQ=DAILY",
    "weekly": "FREQ=WEEKLY",
    "biweekly": "FREQ=WEEKLY;INTERVAL=2",
    "monthly": "FREQ=MONTHLY",
    "quarterly": "FREQ=MONTHLY;INTERVAL=3",
}


def normalize_job_title(title: str) -> str:
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9]+", " ", title.lower())).strip()


def cleaning_recurrence_to_rrule(recurrence: str | None) -> str | None:
    if not recurrence:
        return None
    return RECURRENCE_TO_RRULE.get(recurrence)


def apply_update(instance, update_model) -> None:
    for field, value in update_model.model_dump(exclude_unset=True).items():
        setattr(instance, field, value)
    instance.updated_at = utc_now()


def get_room_or_404(session: Session, room_id: int) -> HomeRoom:
    room = session.get(HomeRoom, room_id)
    if room is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Room not found")
    return room


def get_zone_or_404(session: Session, zone_id: int) -> HomeZone:
    zone = session.get(HomeZone, zone_id)
    if zone is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Zone not found")
    return zone


def get_photo_or_404(session: Session, photo_id: int) -> HomePhoto:
    photo = session.get(HomePhoto, photo_id)
    if photo is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Photo not found")
    return photo


def get_assessment_or_404(session: Session, assessment_id: int) -> HomePhotoAssessment:
    assessment = session.get(HomePhotoAssessment, assessment_id)
    if assessment is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assessment not found")
    return assessment


def get_job_or_404(session: Session, job_id: int) -> CleaningJob:
    job = session.get(CleaningJob, job_id)
    if job is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cleaning job not found")
    return job


def get_chunk_or_404(session: Session, chunk_id: int) -> CleaningJobChunk:
    chunk = session.get(CleaningJobChunk, chunk_id)
    if chunk is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cleaning job chunk not found")
    return chunk


def get_template_or_404(session: Session, template_id: int) -> CleaningTemplate:
    template = session.get(CleaningTemplate, template_id)
    if template is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Cleaning template not found")
    return template


def get_supply_or_404(session: Session, supply_id: int) -> HouseworkSupply:
    supply = session.get(HouseworkSupply, supply_id)
    if supply is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Supply not found")
    return supply


def active_job_chunks(session: Session, job_id: int) -> list[CleaningJobChunk]:
    return list(
        session.exec(
            select(CleaningJobChunk)
            .where(CleaningJobChunk.cleaning_job_id == job_id, CleaningJobChunk.status != "archived")
            .order_by(CleaningJobChunk.sequence_order)
        ).all()
    )


@router.get("/rooms", response_model=list[HomeRoomRead])
def list_rooms(session: Session = Depends(get_session)) -> list[HomeRoom]:
    return list(session.exec(select(HomeRoom).where(HomeRoom.active == True).order_by(HomeRoom.priority, HomeRoom.name)).all())  # noqa: E712


@router.post("/rooms", response_model=HomeRoomRead, status_code=status.HTTP_201_CREATED)
def create_room(room: HomeRoomCreate, session: Session = Depends(get_session)) -> HomeRoom:
    db_room = HomeRoom.model_validate(room)
    session.add(db_room)
    session.commit()
    session.refresh(db_room)
    record_audit_log(session, actor="user", module="housework", action="create_room", object_type="home_room", object_id=db_room.id, after=db_room.model_dump())
    return db_room


@router.get("/rooms/{room_id}", response_model=HomeRoomRead)
def get_room(room_id: int, session: Session = Depends(get_session)) -> HomeRoom:
    return get_room_or_404(session, room_id)


@router.patch("/rooms/{room_id}", response_model=HomeRoomRead)
def update_room(room_id: int, room_update: HomeRoomUpdate, session: Session = Depends(get_session)) -> HomeRoom:
    room = get_room_or_404(session, room_id)
    before = room.model_dump()
    apply_update(room, room_update)
    session.add(room)
    session.commit()
    session.refresh(room)
    record_audit_log(session, actor="user", module="housework", action="update_room", object_type="home_room", object_id=room.id, before=before, after=room.model_dump())
    return room


@router.delete("/rooms/{room_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_room(room_id: int, session: Session = Depends(get_session)) -> Response:
    room = get_room_or_404(session, room_id)
    room.active = False
    room.updated_at = utc_now()
    session.add(room)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/zones", response_model=list[HomeZoneRead])
def list_zones(room_id: int | None = None, session: Session = Depends(get_session)) -> list[HomeZone]:
    statement = select(HomeZone).where(HomeZone.active == True).order_by(HomeZone.name)  # noqa: E712
    if room_id is not None:
        statement = statement.where(HomeZone.room_id == room_id)
    return list(session.exec(statement).all())


@router.post("/rooms/{room_id}/zones", response_model=HomeZoneRead, status_code=status.HTTP_201_CREATED)
def create_zone(room_id: int, zone: HomeZoneCreate, session: Session = Depends(get_session)) -> HomeZone:
    get_room_or_404(session, room_id)
    payload = zone.model_dump()
    payload["room_id"] = room_id
    db_zone = HomeZone(**payload)
    session.add(db_zone)
    session.commit()
    session.refresh(db_zone)
    record_audit_log(session, actor="user", module="housework", action="create_zone", object_type="home_zone", object_id=db_zone.id, after=db_zone.model_dump())
    return db_zone


@router.patch("/zones/{zone_id}", response_model=HomeZoneRead)
def update_zone(zone_id: int, zone_update: HomeZoneUpdate, session: Session = Depends(get_session)) -> HomeZone:
    zone = get_zone_or_404(session, zone_id)
    before = zone.model_dump()
    apply_update(zone, zone_update)
    session.add(zone)
    session.commit()
    session.refresh(zone)
    record_audit_log(session, actor="user", module="housework", action="update_zone", object_type="home_zone", object_id=zone.id, before=before, after=zone.model_dump())
    return zone


@router.delete("/zones/{zone_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_zone(zone_id: int, session: Session = Depends(get_session)) -> Response:
    zone = get_zone_or_404(session, zone_id)
    zone.active = False
    zone.updated_at = utc_now()
    session.add(zone)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/photos", response_model=list[HomePhotoRead])
def list_photos(session: Session = Depends(get_session)) -> list[HomePhoto]:
    return list(session.exec(select(HomePhoto).where(HomePhoto.status != "deleted").order_by(HomePhoto.created_at.desc())).all())


@router.post("/photos/upload", response_model=HomePhotoUploadResult, status_code=status.HTTP_201_CREATED)
async def upload_photo(
    file: UploadFile = File(...),
    room_id: int | None = Form(default=None),
    zone_id: int | None = Form(default=None),
    notes: str | None = Form(default=None),
    privacy_flag: str = Form(default="none"),
    session: Session = Depends(get_session),
) -> HomePhotoUploadResult:
    if not supported_photo_filename(file.filename or ""):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Supported photo formats are jpg, jpeg, png, and webp")
    if room_id is not None:
        get_room_or_404(session, room_id)
    if zone_id is not None:
        get_zone_or_404(session, zone_id)
    settings = get_housework_settings(session)
    contents = await file.read()
    if len(contents) > MAX_PHOTO_UPLOAD_BYTES:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Housework photo uploads must be 10 MB or smaller.")
    file_hash = compute_file_hash(contents)
    duplicate = session.exec(select(HomePhoto).where(HomePhoto.file_hash == file_hash, HomePhoto.status != "deleted")).first()
    warning = privacy_warning_for(file.filename or "photo", notes)
    effective_privacy_flag = privacy_flag
    if warning and privacy_flag == "none":
        effective_privacy_flag = "possible_sensitive"
    if duplicate:
        return HomePhotoUploadResult(photo=duplicate, duplicate=True, warning=warning)

    stored_path, thumbnail_path, file_hash = store_photo(contents, file.filename or "photo.jpg", settings.photo_storage_folder)
    photo = HomePhoto(
        room_id=room_id,
        zone_id=zone_id,
        filename=Path(file.filename or stored_path.name).name,
        original_file_path=file.filename,
        stored_file_path=str(stored_path),
        thumbnail_path=str(thumbnail_path) if thumbnail_path else None,
        file_hash=file_hash,
        status="uploaded",
        privacy_flag=effective_privacy_flag,
        notes=notes,
    )
    session.add(photo)
    session.commit()
    session.refresh(photo)
    record_audit_log(session, actor="user", module="housework", action="upload_photo", object_type="home_photo", object_id=photo.id, after=photo.model_dump())
    if photo.thumbnail_path is None:
        record_system_log(
            session,
            level="warning",
            module="housework",
            message="Photo thumbnail was not generated",
            details={"photo_id": photo.id, "filename": photo.filename},
        )
    return HomePhotoUploadResult(photo=photo, duplicate=False, warning=warning)


@router.get("/photos/{photo_id}", response_model=HomePhotoRead)
def get_photo(photo_id: int, session: Session = Depends(get_session)) -> HomePhoto:
    return get_photo_or_404(session, photo_id)


@router.patch("/photos/{photo_id}", response_model=HomePhotoRead)
def update_photo(photo_id: int, photo_update: HomePhotoUpdate, session: Session = Depends(get_session)) -> HomePhoto:
    photo = get_photo_or_404(session, photo_id)
    apply_update(photo, photo_update)
    session.add(photo)
    session.commit()
    session.refresh(photo)
    return photo


@router.delete("/photos/{photo_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_photo(photo_id: int, session: Session = Depends(get_session)) -> Response:
    photo = get_photo_or_404(session, photo_id)
    before = photo.model_dump()
    photo.status = "deleted"
    photo.updated_at = utc_now()
    session.add(photo)
    session.commit()
    record_audit_log(session, actor="user", module="housework", action="delete_photo", object_type="home_photo", object_id=photo.id, before=before, after=photo.model_dump())
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/photos/{photo_id}/archive", response_model=HomePhotoRead)
def archive_photo(photo_id: int, session: Session = Depends(get_session)) -> HomePhoto:
    photo = get_photo_or_404(session, photo_id)
    before = photo.model_dump()
    photo.status = "archived"
    photo.updated_at = utc_now()
    session.add(photo)
    session.commit()
    session.refresh(photo)
    record_audit_log(session, actor="user", module="housework", action="archive_photo", object_type="home_photo", object_id=photo.id, before=before, after=photo.model_dump())
    return photo


@router.post("/rooms/{room_id}/generate-job-inventory", response_model=list[CleaningJobRead])
def generate_room_job_inventory(
    room_id: int,
    request: GenerateJobInventoryRequest | None = None,
    session: Session = Depends(get_session),
) -> list[CleaningJob]:
    room = get_room_or_404(session, room_id)
    if not openai_configured():
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Vision analysis requires OPENAI_API_KEY — set it in backend/.env.local and restart.",
        )

    requested_photo_ids = request.photo_ids if request else None
    if requested_photo_ids is not None and len(requested_photo_ids) > 5:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Choose up to 5 room photos for one inventory generation.")

    if requested_photo_ids is None:
        assessed_photo_ids = {
            assessment.photo_id
            for assessment in session.exec(
                select(HomePhotoAssessment).where(
                    HomePhotoAssessment.room_id == room_id,
                    HomePhotoAssessment.assessment_source == "vision_inventory",
                )
            ).all()
        }
        photos = [
            photo
            for photo in session.exec(
                select(HomePhoto)
                .where(HomePhoto.room_id == room_id, HomePhoto.status != "deleted", HomePhoto.status != "archived")
                .order_by(HomePhoto.created_at)
            ).all()
            if photo.id not in assessed_photo_ids
        ]
    else:
        photos = []
        for photo_id in requested_photo_ids:
            photo = get_photo_or_404(session, photo_id)
            if photo.room_id != room_id:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="All selected photos must belong to this room.")
            if photo.status in {"deleted", "archived"}:
                raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Archived or deleted photos cannot be used for job inventory.")
            photos.append(photo)

    if not photos:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="No eligible room photos found for job inventory generation.")
    if len(photos) > 5:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Choose up to 5 room photos for one inventory generation.")
    if any(photo.privacy_flag == "sensitive" for photo in photos):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Sensitive photos cannot be sent to vision analysis.")

    image_paths: list[Path] = []
    for photo in photos:
        image_path = Path(photo.stored_file_path)
        if not image_path.exists():
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"Photo file is missing for {photo.filename}.")
        if image_path.stat().st_size > MAX_PHOTO_UPLOAD_BYTES:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=f"{photo.filename} is larger than 10 MB and cannot be analyzed.")
        image_paths.append(image_path)

    existing_jobs = list(
        session.exec(
            select(CleaningJob).where(
                CleaningJob.room_id == room_id,
                CleaningJob.status != "archived",
                CleaningJob.status != "dismissed",
            )
        ).all()
    )
    existing_titles = [job.title for job in existing_jobs]
    try:
        inventory = generate_cleaning_job_inventory(
            image_paths=image_paths,
            room_name=room.name,
            room_type=room.room_type,
            existing_job_titles=existing_titles,
        )
    except RuntimeError as exc:
        record_system_log(
            session,
            level="warning",
            module="housework",
            message="Cleaning job inventory generation failed",
            details={"room_id": room_id, "error": str(exc)},
        )
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc

    summary = str(inventory.get("summary") or "Suggested recurring cleaning jobs for this room.")
    assessments: list[HomePhotoAssessment] = []
    raw_inventory_json = json.dumps(inventory, default=str)
    for photo in photos:
        assessment = HomePhotoAssessment(
            photo_id=photo.id,
            room_id=room_id,
            zone_id=photo.zone_id,
            assessment_source="vision_inventory",
            status="completed",
            summary=summary,
            clutter_score=None,
            cleanliness_score=None,
            confidence_score=1.0,
            raw_model_json=raw_inventory_json,
        )
        photo.status = "assessed"
        photo.updated_at = utc_now()
        session.add(photo)
        session.add(assessment)
        assessments.append(assessment)
    session.flush()

    source_photo = photos[0]
    source_assessment = assessments[0]
    normalized_titles = {normalize_job_title(title) for title in existing_titles}
    created_jobs: list[CleaningJob] = []
    for suggested in inventory.get("suggested_jobs", []):
        if not isinstance(suggested, dict):
            continue
        title = str(suggested.get("title") or "").strip()
        normalized_title = normalize_job_title(title)
        if not title or normalized_title in normalized_titles:
            continue
        normalized_titles.add(normalized_title)
        minimum_chunk = max(5, min(30, int(suggested.get("minimum_chunk_minutes") or 10)))
        maximum_chunk = max(10, min(60, int(suggested.get("maximum_chunk_minutes") or 20)))
        if maximum_chunk < minimum_chunk:
            maximum_chunk = minimum_chunk
        estimated = max(5, min(120, int(suggested.get("estimated_minutes") or maximum_chunk)))
        job = CleaningJob(
            room_id=room_id,
            zone_id=source_photo.zone_id,
            title=title,
            description=str(suggested.get("description") or "Recurring room cleaning task."),
            job_type="clean",
            source="vision_inventory",
            source_photo_id=source_photo.id,
            source_assessment_id=source_assessment.id,
            priority=suggested.get("priority") if suggested.get("priority") in {"low", "medium", "high"} else "medium",
            effort_level=suggested.get("effort_level") if suggested.get("effort_level") in {"tiny", "small", "medium", "large"} else effort_for_minutes(estimated),
            estimated_minutes=estimated,
            minimum_chunk_minutes=minimum_chunk,
            maximum_chunk_minutes=maximum_chunk,
            recurrence_rule=cleaning_recurrence_to_rrule(str(suggested.get("recurrence") or "monthly")),
            status="suggested",
        )
        session.add(job)
        created_jobs.append(job)

    session.commit()
    for job in created_jobs:
        session.refresh(job)
        create_chunks_for_job(session, job)
        session.refresh(job)

    record_audit_log(
        session,
        actor="user",
        module="housework",
        action="generate_cleaning_job_inventory",
        object_type="home_room",
        object_id=room_id,
        after={"photo_ids": [photo.id for photo in photos], "created_job_ids": [job.id for job in created_jobs]},
    )
    return created_jobs


@router.post("/photos/{photo_id}/analyze", response_model=HomePhotoAssessmentRead)
def analyze_photo(
    photo_id: int,
    request: HomePhotoAnalyzeRequest | None = None,
    session: Session = Depends(get_session),
) -> HomePhotoAssessment:
    photo = get_photo_or_404(session, photo_id)
    settings = get_housework_settings(session)
    if photo.privacy_flag == "sensitive" and settings.analysis_enabled:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Sensitive photos cannot be sent to external analysis")
    provider = get_photo_analysis_provider(settings)
    return provider.analyze(session, photo, settings, request)


@router.get("/assessments", response_model=list[HomePhotoAssessmentRead])
def list_assessments(session: Session = Depends(get_session)) -> list[HomePhotoAssessment]:
    return list(session.exec(select(HomePhotoAssessment).order_by(HomePhotoAssessment.created_at.desc())).all())


@router.get("/assessments/{assessment_id}", response_model=HomePhotoAssessmentRead)
def get_assessment(assessment_id: int, session: Session = Depends(get_session)) -> HomePhotoAssessment:
    return get_assessment_or_404(session, assessment_id)


@router.patch("/assessments/{assessment_id}", response_model=HomePhotoAssessmentRead)
def update_assessment(
    assessment_id: int,
    assessment_update: HomePhotoAssessmentUpdate,
    session: Session = Depends(get_session),
) -> HomePhotoAssessment:
    assessment = get_assessment_or_404(session, assessment_id)
    apply_update(assessment, assessment_update)
    session.add(assessment)
    session.commit()
    session.refresh(assessment)
    return assessment


@router.post("/assessments/{assessment_id}/generate-jobs", response_model=list[CleaningJobRead])
def generate_jobs_from_assessment(assessment_id: int, session: Session = Depends(get_session)) -> list[CleaningJob]:
    assessment = get_assessment_or_404(session, assessment_id)
    settings = get_housework_settings(session)
    return suggest_jobs_from_assessment(session, assessment, settings)


@router.post("/assessments/{assessment_id}/approve-jobs", response_model=list[CleaningJobRead])
def approve_assessment_jobs(assessment_id: int, session: Session = Depends(get_session)) -> list[CleaningJob]:
    assessment = get_assessment_or_404(session, assessment_id)
    settings = get_housework_settings(session)
    jobs = suggest_jobs_from_assessment(session, assessment, settings)
    for job in jobs:
        job.status = "approved"
        job.updated_at = utc_now()
        for chunk in active_job_chunks(session, job.id):
            if chunk.status == "suggested":
                chunk.status = "approved"
                chunk.updated_at = utc_now()
                session.add(chunk)
        session.add(job)
    assessment.status = "completed"
    assessment.updated_at = utc_now()
    session.add(assessment)
    session.commit()
    return jobs


@router.post("/assessments/{assessment_id}/reject", response_model=HomePhotoAssessmentRead)
def reject_assessment(assessment_id: int, session: Session = Depends(get_session)) -> HomePhotoAssessment:
    assessment = get_assessment_or_404(session, assessment_id)
    assessment.status = "failed"
    assessment.updated_at = utc_now()
    for job in session.exec(select(CleaningJob).where(CleaningJob.source_assessment_id == assessment_id)).all():
        job.status = "archived"
        job.updated_at = utc_now()
        session.add(job)
    session.add(assessment)
    session.commit()
    session.refresh(assessment)
    return assessment


@router.get("/jobs", response_model=list[CleaningJobRead])
def list_jobs(
    room_id: int | None = None,
    status_filter: str | None = None,
    job_type: str | None = None,
    max_minutes: int | None = None,
    session: Session = Depends(get_session),
) -> list[CleaningJob]:
    jobs = list(session.exec(select(CleaningJob).where(CleaningJob.status != "archived").order_by(CleaningJob.created_at.desc())).all())
    if room_id is not None:
        jobs = [job for job in jobs if job.room_id == room_id]
    if status_filter:
        jobs = [job for job in jobs if job.status == status_filter]
    if job_type:
        jobs = [job for job in jobs if job.job_type == job_type]
    if max_minutes is not None:
        jobs = [job for job in jobs if job.estimated_minutes <= max_minutes]
    return jobs


@router.post("/jobs", response_model=CleaningJobRead, status_code=status.HTTP_201_CREATED)
def create_job(job: CleaningJobCreate, session: Session = Depends(get_session)) -> CleaningJob:
    db_job = CleaningJob.model_validate(job)
    db_job.effort_level = db_job.effort_level or effort_for_minutes(db_job.estimated_minutes)
    session.add(db_job)
    session.commit()
    session.refresh(db_job)
    create_chunks_for_job(session, db_job)
    record_audit_log(session, actor="user", module="housework", action="create_job", object_type="cleaning_job", object_id=db_job.id, after=db_job.model_dump())
    return db_job


@router.get("/jobs/{job_id}", response_model=CleaningJobRead)
def get_job(job_id: int, session: Session = Depends(get_session)) -> CleaningJob:
    return get_job_or_404(session, job_id)


@router.patch("/jobs/{job_id}", response_model=CleaningJobRead)
def update_job(job_id: int, job_update: CleaningJobUpdate, session: Session = Depends(get_session)) -> CleaningJob:
    job = get_job_or_404(session, job_id)
    apply_update(job, job_update)
    session.add(job)
    session.commit()
    session.refresh(job)
    return job


@router.delete("/jobs/{job_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_job(job_id: int, session: Session = Depends(get_session)) -> Response:
    job = get_job_or_404(session, job_id)
    job.status = "archived"
    job.updated_at = utc_now()
    for chunk in active_job_chunks(session, job_id):
        chunk.status = "archived"
        chunk.updated_at = utc_now()
        session.add(chunk)
    session.add(job)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/jobs/{job_id}/approve", response_model=CleaningJobRead)
def approve_job(job_id: int, session: Session = Depends(get_session)) -> CleaningJob:
    job = get_job_or_404(session, job_id)
    before = job.model_dump()
    job.status = "approved"
    job.updated_at = utc_now()
    for chunk in active_job_chunks(session, job_id):
        if chunk.status == "suggested":
            chunk.status = "approved"
            chunk.updated_at = utc_now()
            session.add(chunk)
    session.add(job)
    session.commit()
    session.refresh(job)
    record_audit_log(session, actor="user", module="housework", action="approve_job", object_type="cleaning_job", object_id=job.id, before=before, after=job.model_dump())
    return job


@router.post("/jobs/{job_id}/complete", response_model=CleaningJobRead)
def complete_job(job_id: int, session: Session = Depends(get_session)) -> CleaningJob:
    job = get_job_or_404(session, job_id)
    chunks = active_job_chunks(session, job_id) or create_chunks_for_job(session, job)
    for chunk in chunks:
        complete_chunk(session, chunk)
    job.status = "completed"
    job.last_completed_at = utc_now()
    job.updated_at = utc_now()
    session.add(job)
    session.commit()
    session.refresh(job)
    record_audit_log(session, actor="user", module="housework", action="complete_job", object_type="cleaning_job", object_id=job.id, after=job.model_dump())
    return job


@router.post("/jobs/{job_id}/skip", response_model=CleaningJobRead)
def skip_job(job_id: int, session: Session = Depends(get_session)) -> CleaningJob:
    job = get_job_or_404(session, job_id)
    job.status = "skipped"
    job.updated_at = utc_now()
    for chunk in active_job_chunks(session, job_id):
        skip_chunk(session, chunk)
    session.add(job)
    session.commit()
    session.refresh(job)
    record_audit_log(session, actor="user", module="housework", action="skip_job", object_type="cleaning_job", object_id=job.id, after=job.model_dump())
    return job


@router.post("/jobs/{job_id}/split", response_model=list[CleaningJobChunkRead])
def split_job(job_id: int, request: CleaningJobSplitRequest | None = None, session: Session = Depends(get_session)) -> list[CleaningJobChunk]:
    job = get_job_or_404(session, job_id)
    chunks = create_chunks_for_job(
        session,
        job,
        requested_chunk_minutes=request.chunk_minutes if request else None,
        replace_existing=True,
    )
    record_audit_log(session, actor="user", module="housework", action="split_job", object_type="cleaning_job", object_id=job.id, after={"chunk_count": len(chunks)})
    return chunks


@router.post("/jobs/{job_id}/request-schedule", response_model=HouseworkScheduleResult)
def schedule_job(
    job_id: int,
    request: HouseworkScheduleGenerateRequest | None = None,
    session: Session = Depends(get_session),
) -> HouseworkScheduleResult:
    job = get_job_or_404(session, job_id)
    if job.status == "suggested":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Suggested jobs must be approved before scheduling")
    create_chunks_for_job(session, job)
    return schedule_chunks(session, target_date=(request.date if request and request.date else job.due_date))


@router.post("/jobs/{job_id}/schedule", response_model=HouseworkScheduleResult)
def schedule_job_legacy(
    job_id: int,
    request: HouseworkScheduleGenerateRequest | None = None,
    session: Session = Depends(get_session),
) -> HouseworkScheduleResult:
    return schedule_job(job_id, request, session)


@router.get("/chunks", response_model=list[CleaningJobChunkRead])
def list_chunks(status_filter: str | None = None, session: Session = Depends(get_session)) -> list[CleaningJobChunk]:
    chunks = list(session.exec(select(CleaningJobChunk).where(CleaningJobChunk.status != "archived").order_by(CleaningJobChunk.scheduled_date, CleaningJobChunk.sequence_order)).all())
    if status_filter:
        chunks = [chunk for chunk in chunks if chunk.status == status_filter]
    return chunks


@router.patch("/chunks/{chunk_id}", response_model=CleaningJobChunkRead)
def update_chunk(chunk_id: int, chunk_update: CleaningJobChunkUpdate, session: Session = Depends(get_session)) -> CleaningJobChunk:
    chunk = get_chunk_or_404(session, chunk_id)
    apply_update(chunk, chunk_update)
    if chunk.planner_time_block_id:
        block = session.get(TimeBlock, chunk.planner_time_block_id)
        if block:
            block.title = chunk.title
            block.estimated_minutes = chunk.estimated_minutes
            block.end_time = add_minutes(block.start_time, chunk.estimated_minutes)
            block.status = chunk.status if chunk.status in {"completed", "skipped"} else block.status
            block.updated_at = utc_now()
            session.add(block)
    session.add(chunk)
    session.commit()
    session.refresh(chunk)
    return chunk


@router.post("/chunks/{chunk_id}/complete", response_model=CleaningJobChunkRead)
def complete_chunk_endpoint(chunk_id: int, session: Session = Depends(get_session)) -> CleaningJobChunk:
    return complete_chunk(session, get_chunk_or_404(session, chunk_id))


@router.post("/chunks/{chunk_id}/skip", response_model=CleaningJobChunkRead)
def skip_chunk_endpoint(chunk_id: int, session: Session = Depends(get_session)) -> CleaningJobChunk:
    return skip_chunk(session, get_chunk_or_404(session, chunk_id))


@router.post("/chunks/{chunk_id}/request-schedule", response_model=ScheduleRequestRead)
def request_chunk_schedule_endpoint(
    chunk_id: int,
    request: HouseworkScheduleGenerateRequest | None = None,
    session: Session = Depends(get_session),
) -> ScheduleRequest:
    chunk = get_chunk_or_404(session, chunk_id)
    job = get_job_or_404(session, chunk.cleaning_job_id)
    if job.status == "suggested" or chunk.status == "suggested":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Suggested chunks must be approved before scheduling")
    settings = get_housework_settings(session)
    target_date = request.date if request and request.date else date.today()
    if chunk.estimated_minutes > settings.max_housework_minutes_per_day:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Chunk is longer than the daily housework limit")
    schedule_request = create_housework_chunk_schedule_request(session, chunk, job, target_date=target_date)
    record_audit_log(
        session,
        actor="system",
        module="housework",
        action="create_schedule_request",
        object_type="cleaning_job_chunk",
        object_id=chunk.id,
        after={"schedule_request_id": schedule_request.id},
    )
    session.refresh(chunk)
    return schedule_request


@router.post("/chunks/{chunk_id}/schedule", response_model=ScheduleRequestRead)
def schedule_chunk_endpoint(
    chunk_id: int,
    request: HouseworkScheduleGenerateRequest | None = None,
    session: Session = Depends(get_session),
) -> ScheduleRequest:
    return request_chunk_schedule_endpoint(chunk_id, request, session)


@router.get("/templates", response_model=list[CleaningTemplateRead])
def list_templates(session: Session = Depends(get_session)) -> list[CleaningTemplate]:
    return list(session.exec(select(CleaningTemplate).where(CleaningTemplate.active == True).order_by(CleaningTemplate.room_type, CleaningTemplate.title)).all())  # noqa: E712


@router.post("/templates", response_model=CleaningTemplateRead, status_code=status.HTTP_201_CREATED)
def create_template(template: CleaningTemplateCreate, session: Session = Depends(get_session)) -> CleaningTemplate:
    db_template = CleaningTemplate.model_validate(template)
    session.add(db_template)
    session.commit()
    session.refresh(db_template)
    return db_template


@router.patch("/templates/{template_id}", response_model=CleaningTemplateRead)
def update_template(
    template_id: int,
    template_update: CleaningTemplateUpdate,
    session: Session = Depends(get_session),
) -> CleaningTemplate:
    template = get_template_or_404(session, template_id)
    apply_update(template, template_update)
    session.add(template)
    session.commit()
    session.refresh(template)
    return template


@router.delete("/templates/{template_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_template(template_id: int, session: Session = Depends(get_session)) -> Response:
    template = get_template_or_404(session, template_id)
    template.active = False
    template.updated_at = utc_now()
    session.add(template)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/templates/seed-defaults", response_model=list[CleaningTemplateRead])
def seed_templates(session: Session = Depends(get_session)) -> list[CleaningTemplate]:
    seed_default_housework_data(session)
    return list_templates(session)


@router.get("/supplies", response_model=list[HouseworkSupplyRead])
def list_supplies(session: Session = Depends(get_session)) -> list[HouseworkSupply]:
    return list(session.exec(select(HouseworkSupply).where(HouseworkSupply.active == True).order_by(HouseworkSupply.category, HouseworkSupply.name)).all())  # noqa: E712


@router.post("/supplies", response_model=HouseworkSupplyRead, status_code=status.HTTP_201_CREATED)
def create_supply(supply: HouseworkSupplyCreate, session: Session = Depends(get_session)) -> HouseworkSupply:
    db_supply = HouseworkSupply.model_validate(supply)
    session.add(db_supply)
    session.commit()
    session.refresh(db_supply)
    return db_supply


@router.patch("/supplies/{supply_id}", response_model=HouseworkSupplyRead)
def update_supply(supply_id: int, supply_update: HouseworkSupplyUpdate, session: Session = Depends(get_session)) -> HouseworkSupply:
    supply = get_supply_or_404(session, supply_id)
    apply_update(supply, supply_update)
    session.add(supply)
    session.commit()
    session.refresh(supply)
    return supply


@router.delete("/supplies/{supply_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_supply(supply_id: int, session: Session = Depends(get_session)) -> Response:
    supply = get_supply_or_404(session, supply_id)
    supply.active = False
    supply.updated_at = utc_now()
    session.add(supply)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/supplies/low-stock", response_model=list[HouseworkSupplyRead])
def low_stock_supplies(session: Session = Depends(get_session)) -> list[HouseworkSupply]:
    return list_low_stock_supplies(session)


@router.post("/schedule/generate-week", response_model=HouseworkScheduleResult)
def generate_housework_week(
    request: HouseworkScheduleGenerateRequest,
    session: Session = Depends(get_session),
) -> HouseworkScheduleResult:
    return schedule_chunks(session, week_start=request.week_start)


@router.post("/schedule/generate-day", response_model=HouseworkScheduleResult)
def generate_housework_day(
    request: HouseworkScheduleGenerateRequest,
    session: Session = Depends(get_session),
) -> HouseworkScheduleResult:
    return schedule_chunks(session, target_date=request.date or date.today())


@router.get("/schedule/week", response_model=HouseworkScheduleResult)
def get_housework_week(week_start: date | None = None, session: Session = Depends(get_session)) -> HouseworkScheduleResult:
    start = week_start_for(week_start or date.today())
    end = start + timedelta(days=6)
    chunks = list(
        session.exec(
            select(CleaningJobChunk)
            .where(CleaningJobChunk.scheduled_date >= start, CleaningJobChunk.scheduled_date <= end)
            .order_by(CleaningJobChunk.scheduled_date, CleaningJobChunk.sequence_order)
        ).all()
    )
    blocks = list(
        session.exec(select(TimeBlock).where(TimeBlock.category == "housework", TimeBlock.date >= start, TimeBlock.date <= end)).all()
    )
    requests = list(
        session.exec(
            select(ScheduleRequest)
            .where(ScheduleRequest.source_module == "housework", ScheduleRequest.status.in_(["pending", "scheduled"]))
            .order_by(ScheduleRequest.created_at.desc())
        ).all()
    )
    minutes_by_date: dict[str, int] = {}
    for block in blocks:
        minutes_by_date[block.date.isoformat()] = minutes_by_date.get(block.date.isoformat(), 0) + block.estimated_minutes
    return HouseworkScheduleResult(week_start=start, scheduled_chunks=chunks, schedule_requests=requests, time_blocks=blocks, minutes_by_date=minutes_by_date)


@router.get("/schedule/today", response_model=HouseworkScheduleResult)
def get_housework_today(session: Session = Depends(get_session)) -> HouseworkScheduleResult:
    today = date.today()
    chunks = list(session.exec(select(CleaningJobChunk).where(CleaningJobChunk.scheduled_date == today)).all())
    blocks = list(session.exec(select(TimeBlock).where(TimeBlock.category == "housework", TimeBlock.date == today)).all())
    requests = list(
        session.exec(
            select(ScheduleRequest).where(
                ScheduleRequest.source_module == "housework",
                ScheduleRequest.status.in_(["pending", "scheduled"]),
                ((ScheduleRequest.earliest_date == today) | (ScheduleRequest.latest_date == today)),
            )
        ).all()
    )
    return HouseworkScheduleResult(date=today, scheduled_chunks=chunks, schedule_requests=requests, time_blocks=blocks)


@router.post("/schedule/reschedule-skipped", response_model=HouseworkScheduleResult)
def reschedule_skipped(session: Session = Depends(get_session)) -> HouseworkScheduleResult:
    skipped = list(session.exec(select(CleaningJobChunk).where(CleaningJobChunk.status == "skipped")).all())
    for chunk in skipped:
        chunk.planner_time_block_id = None
        chunk.schedule_request_id = None
        chunk.scheduled_date = None
        chunk.status = "approved"
        chunk.updated_at = utc_now()
        session.add(chunk)
    session.commit()
    return schedule_chunks(session, week_start=date.today())


@router.get("/dashboard", response_model=HouseworkDashboardSummary)
def get_dashboard(session: Session = Depends(get_session)) -> HouseworkDashboardSummary:
    today = date.today()
    start = week_start_for(today)
    end = start + timedelta(days=6)
    todays_jobs = list(
        session.exec(
            select(CleaningJobChunk)
            .where(CleaningJobChunk.scheduled_date == today, CleaningJobChunk.status.in_(["scheduled", "approved"]))
            .order_by(CleaningJobChunk.sequence_order)
        ).all()
    )
    quick_jobs = list(
        session.exec(
            select(CleaningJobChunk)
            .where(CleaningJobChunk.estimated_minutes <= 15, CleaningJobChunk.status == "approved")
            .order_by(CleaningJobChunk.estimated_minutes)
            .limit(8)
        ).all()
    )
    blocks = list(session.exec(select(TimeBlock).where(TimeBlock.category == "housework", TimeBlock.date >= start, TimeBlock.date <= end)).all())
    weekly_minutes = sum(block.estimated_minutes for block in blocks)
    suggested_jobs = list(
        session.exec(select(CleaningJob).where(CleaningJob.status == "suggested").order_by(CleaningJob.created_at.desc()).limit(10)).all()
    )
    skipped_jobs = list(session.exec(select(CleaningJob).where(CleaningJob.status == "skipped").order_by(CleaningJob.updated_at.desc()).limit(10)).all())
    recurring_due = list(
        session.exec(
            select(CleaningJob)
            .where(
                CleaningJob.recurrence_rule != None,  # noqa: E711
                CleaningJob.status.in_(["approved", "scheduled", "skipped"]),
            )
            .order_by(CleaningJob.due_date)
            .limit(10)
        ).all()
    )
    active_jobs = list(session.exec(select(CleaningJob).where(CleaningJob.status.in_(["approved", "scheduled", "suggested", "skipped"]))).all())
    active_counts: dict[int, int] = {}
    for job in active_jobs:
        if job.room_id is not None:
            active_counts[job.room_id] = active_counts.get(job.room_id, 0) + 1
    rooms = list(session.exec(select(HomeRoom).where(HomeRoom.active == True)).all())  # noqa: E712
    rooms_needing_attention = sorted(rooms, key=lambda room: (-active_counts.get(room.id or 0, 0), room.priority, room.name))[:5]
    recent_photos = list(session.exec(select(HomePhoto).where(HomePhoto.status != "deleted").order_by(HomePhoto.created_at.desc()).limit(6)).all())
    recent_completed = list(
        session.exec(select(CleaningJob).where(CleaningJob.status == "completed").order_by(CleaningJob.last_completed_at.desc()).limit(6)).all()
    )
    review_items = list(
        session.exec(
            select(ReviewItem).where(ReviewItem.source_module == "housework", ReviewItem.status == "open").order_by(ReviewItem.created_at.desc()).limit(8)
        ).all()
    )
    schedule_requests = list(
        session.exec(
            select(ScheduleRequest)
            .where(ScheduleRequest.source_module == "housework", ScheduleRequest.status.in_(["pending", "scheduled"]))
            .order_by(ScheduleRequest.created_at.desc())
            .limit(8)
        ).all()
    )
    schedule_conflicts = list(
        session.exec(
            select(ScheduleConflict)
            .where(ScheduleConflict.source_module == "housework", ScheduleConflict.status == "open")
            .order_by(ScheduleConflict.created_at.desc())
            .limit(8)
        ).all()
    )
    return HouseworkDashboardSummary(
        today=today,
        todays_jobs=todays_jobs,
        quick_jobs=quick_jobs,
        weekly_scheduled_minutes=weekly_minutes,
        rooms_needing_attention=rooms_needing_attention,
        suggested_jobs_needing_review=suggested_jobs,
        skipped_jobs=skipped_jobs,
        recurring_jobs_due=recurring_due,
        low_stock_supplies=list_low_stock_supplies(session),
        recent_photos=recent_photos,
        recent_completed_jobs=recent_completed,
        review_items=review_items,
        schedule_requests=schedule_requests,
        schedule_conflicts=schedule_conflicts,
    )


@router.get("/settings", response_model=HouseworkSettingsRead)
def get_settings(session: Session = Depends(get_session)) -> HouseworkSettings:
    settings = get_housework_settings(session)
    ensure_photo_storage(settings.photo_storage_folder)
    return settings


@router.patch("/settings", response_model=HouseworkSettingsRead)
def update_settings(settings_update: HouseworkSettingsUpdate, session: Session = Depends(get_session)) -> HouseworkSettings:
    settings = get_housework_settings(session)
    apply_update(settings, settings_update)
    ensure_photo_storage(settings.photo_storage_folder)
    session.add(settings)
    session.commit()
    session.refresh(settings)
    return settings
