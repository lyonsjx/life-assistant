from __future__ import annotations

import math

from sqlmodel import Session, select

from ..core.review_queue import create_review_item
from ..models import CleaningJob, CleaningJobChunk, HomePhotoAssessment, HouseworkSettings, utc_now


PRIORITY_WEIGHT = {"high": 0, "medium": 1, "low": 2}


def effort_for_minutes(minutes: int) -> str:
    if minutes <= 10:
        return "tiny"
    if minutes <= 20:
        return "small"
    if minutes <= 45:
        return "medium"
    return "large"


def clamp_chunk_target(job: CleaningJob, requested: int | None = None) -> int:
    target = requested or job.maximum_chunk_minutes or 15
    return max(job.minimum_chunk_minutes, min(target, job.maximum_chunk_minutes))


def specific_chunk_titles(job: CleaningJob) -> list[str]:
    title = job.title.lower()
    if "kitchen" in title:
        return [
            "Clear dishes and trash from counters",
            "Wipe counters and stove",
            "Sweep kitchen floor",
            "Mop kitchen floor",
        ]
    if "bedroom" in title or "reset room" in title:
        return [
            "Collect laundry from floor or chair",
            "Clear nightstand and desk surfaces",
            "Put away clean clothes",
            "Vacuum visible floor",
        ]
    if "bathroom" in title:
        return [
            "Clear sink and counter items",
            "Wipe sink and mirror",
            "Clean toilet",
            "Reset towels and trash",
        ]
    if "laundry" in title:
        return [
            "Gather laundry",
            "Start or move laundry load",
            "Fold clean laundry",
            "Put laundry away",
        ]
    return []


def chunk_specs_for_job(job: CleaningJob, requested_chunk_minutes: int | None = None) -> list[tuple[str, str | None, int]]:
    minutes = max(1, job.estimated_minutes)
    target = clamp_chunk_target(job, requested_chunk_minutes)
    if minutes <= 10:
        return [(job.title, job.description, minutes)]
    if minutes <= 20 and target >= minutes:
        return [(job.title, job.description, minutes)]

    if minutes <= 45:
        target = max(10, min(target, 20))
    else:
        target = min(target, 20)

    chunk_count = max(2, math.ceil(minutes / target))
    base_minutes = minutes // chunk_count
    remainder = minutes % chunk_count
    titles = specific_chunk_titles(job)
    specs: list[tuple[str, str | None, int]] = []
    for index in range(chunk_count):
        chunk_minutes = base_minutes + (1 if index < remainder else 0)
        chunk_title = titles[index] if index < len(titles) else f"{job.title}: part {index + 1}"
        specs.append((chunk_title, job.description, max(5, chunk_minutes)))
    return specs


def create_chunks_for_job(
    session: Session,
    job: CleaningJob,
    *,
    requested_chunk_minutes: int | None = None,
    replace_existing: bool = False,
) -> list[CleaningJobChunk]:
    if job.id is None:
        raise ValueError("CleaningJob must be saved before chunks can be created")
    existing = list(
        session.exec(
            select(CleaningJobChunk)
            .where(CleaningJobChunk.cleaning_job_id == job.id, CleaningJobChunk.status != "archived")
            .order_by(CleaningJobChunk.sequence_order)
        ).all()
    )
    if existing and not replace_existing:
        return existing
    if replace_existing:
        for chunk in existing:
            chunk.status = "archived"
            chunk.updated_at = utc_now()
            session.add(chunk)

    specs = chunk_specs_for_job(job, requested_chunk_minutes)
    chunks: list[CleaningJobChunk] = []
    chunk_status = "suggested" if job.status == "suggested" else "approved"
    for index, (title, description, minutes) in enumerate(specs, start=1):
        chunk = CleaningJobChunk(
            cleaning_job_id=job.id,
            title=title,
            description=description,
            estimated_minutes=minutes,
            sequence_order=index,
            status=chunk_status,
        )
        session.add(chunk)
        chunks.append(chunk)
    session.commit()
    for chunk in chunks:
        session.refresh(chunk)
    return chunks


def suggest_jobs_from_assessment(
    session: Session,
    assessment: HomePhotoAssessment,
    settings: HouseworkSettings,
) -> list[CleaningJob]:
    if assessment.id is None:
        raise ValueError("Assessment must be saved before jobs can be generated")
    existing = list(session.exec(select(CleaningJob).where(CleaningJob.source_assessment_id == assessment.id)).all())
    if existing:
        return existing

    summary = assessment.summary or "Review visible room reset jobs"
    title = "Review photo and create small reset jobs"
    if assessment.room_id:
        title = "Photo-based room reset"
    if "kitchen" in summary.lower():
        title = "Kitchen reset"
    elif "bedroom" in summary.lower():
        title = "Bedroom reset"
    elif "bathroom" in summary.lower():
        title = "Bathroom quick clean"

    minutes = settings.default_chunk_minutes
    if (assessment.clutter_score or 0) >= 70:
        minutes = max(minutes, 30)
    elif (assessment.clutter_score or 0) >= 40:
        minutes = max(minutes, 20)

    job = CleaningJob(
        room_id=assessment.room_id,
        zone_id=assessment.zone_id,
        title=title,
        description=summary,
        job_type="tidy",
        source="photo_assessment",
        source_photo_id=assessment.photo_id,
        source_assessment_id=assessment.id,
        priority="medium",
        effort_level=effort_for_minutes(minutes),
        estimated_minutes=minutes,
        minimum_chunk_minutes=10,
        maximum_chunk_minutes=max(15, settings.default_chunk_minutes),
        status="suggested",
    )
    session.add(job)
    session.commit()
    session.refresh(job)
    create_chunks_for_job(session, job)
    try:
        create_review_item(
            session,
            source_module="housework",
            source_object_type="cleaning_job",
            source_object_id=job.id,
            title=f"Review housework suggestion: {job.title}",
            description=job.description,
            severity="info",
            action_url="/housework/review",
        )
    except Exception:
        pass
    return [job]
