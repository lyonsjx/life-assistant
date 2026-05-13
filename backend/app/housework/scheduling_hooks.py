from __future__ import annotations

from datetime import date

from sqlmodel import Session, select

from ..models import CleaningJob, CleaningJobChunk, ScheduleRequest, ScheduleRequestCreate, TimeBlock, utc_now
from ..scheduling.schedule_requests import create_schedule_request
from .scheduling import get_housework_settings


def existing_request(session: Session, chunk_id: int | None) -> ScheduleRequest | None:
    if chunk_id is None:
        return None
    return session.exec(
        select(ScheduleRequest).where(
            ScheduleRequest.source_module == "housework",
            ScheduleRequest.source_object_type == "CleaningJobChunk",
            ScheduleRequest.source_object_id == chunk_id,
            ScheduleRequest.status.in_(["pending", "scheduled"]),
        )
    ).first()


def create_housework_chunk_schedule_request(
    session: Session,
    chunk: CleaningJobChunk,
    job: CleaningJob,
    *,
    target_date: date | None = None,
) -> ScheduleRequest:
    if chunk.id is None:
        raise ValueError("CleaningJobChunk must be saved before scheduling")
    existing = existing_request(session, chunk.id)
    if existing is not None:
        chunk.schedule_request_id = existing.id
        if existing.generated_time_block_id is not None:
            chunk.planner_time_block_id = existing.generated_time_block_id
            chunk.status = "scheduled"
            chunk.scheduled_date = target_date or chunk.scheduled_date
        chunk.updated_at = utc_now()
        job.schedule_request_id = existing.id
        if existing.generated_time_block_id is not None:
            job.planner_time_block_id = existing.generated_time_block_id
            job.status = "scheduled"
        job.updated_at = utc_now()
        session.add(chunk)
        session.add(job)
        session.commit()
        return existing

    settings = get_housework_settings(session)
    request = create_schedule_request(
        session,
        ScheduleRequestCreate(
            title=chunk.title,
            description=chunk.description or job.description,
            source_module="housework",
            source_object_type="CleaningJobChunk",
            source_object_id=chunk.id,
            requested_category="housework",
            estimated_minutes=chunk.estimated_minutes,
            priority=job.priority,
            rigidity="flexible",
            earliest_date=target_date or date.today(),
            latest_date=target_date or job.due_date,
            preferred_time_of_day=settings.preferred_housework_time_of_day,
            status="pending",
        ),
        actor="system",
    )
    chunk.schedule_request_id = request.id
    chunk.status = "scheduled"
    chunk.scheduled_date = target_date
    chunk.updated_at = utc_now()
    job.schedule_request_id = request.id
    job.status = "scheduled"
    job.updated_at = utc_now()
    session.add(chunk)
    session.add(job)
    session.commit()
    return request


def link_generated_time_block(session: Session, request: ScheduleRequest) -> None:
    if request.generated_time_block_id is None or request.source_object_type != "CleaningJobChunk" or request.source_object_id is None:
        return
    chunk = session.get(CleaningJobChunk, request.source_object_id)
    block = session.get(TimeBlock, request.generated_time_block_id)
    if chunk is None or block is None:
        return
    job = session.get(CleaningJob, chunk.cleaning_job_id)
    chunk.schedule_request_id = request.id
    chunk.planner_time_block_id = block.id
    chunk.scheduled_date = block.date
    chunk.status = "scheduled"
    chunk.updated_at = utc_now()
    session.add(chunk)
    if job is not None:
        job.schedule_request_id = request.id
        job.planner_time_block_id = block.id
        job.status = "scheduled"
        job.updated_at = utc_now()
        session.add(job)
    session.commit()
