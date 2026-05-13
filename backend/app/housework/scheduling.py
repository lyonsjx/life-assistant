from __future__ import annotations

from datetime import date, time, timedelta
import json

from sqlmodel import Session, select

from ..config import housework_photo_dir, is_production
from ..core.review_queue import create_review_item
from ..core.system_log import record_system_log
from ..models import (
    CleaningJob,
    CleaningJobChunk,
    HouseworkScheduleResult,
    HouseworkSettings,
    ScheduleRequest,
    TimeBlock,
    utc_now,
)
from ..scheduling.planner_engine import process_pending_requests
from .job_generation import PRIORITY_WEIGHT, create_chunks_for_job


def add_minutes(value: time, minutes: int) -> time:
    total = value.hour * 60 + value.minute + minutes
    total = max(0, min(total, 23 * 60 + 59))
    return time(hour=total // 60, minute=total % 60)


def week_start_for(value: date) -> date:
    return value - timedelta(days=value.weekday())


def parse_preferred_days(settings: HouseworkSettings) -> list[int]:
    try:
        parsed = json.loads(settings.preferred_housework_days)
    except json.JSONDecodeError:
        parsed = [0, 1, 2, 3, 4]
    days = [int(day) for day in parsed if isinstance(day, int | float | str) and str(day).isdigit()]
    return [day for day in days if 0 <= day <= 6] or [0, 1, 2, 3, 4]


def preferred_start_time(settings: HouseworkSettings) -> time:
    if settings.preferred_housework_time_of_day == "morning":
        return time(9, 30)
    if settings.preferred_housework_time_of_day == "afternoon":
        return time(14, 0)
    return time(18, 30)


def get_housework_settings(session: Session) -> HouseworkSettings:
    settings = session.exec(select(HouseworkSettings).order_by(HouseworkSettings.created_at)).first()
    if settings is None:
        settings = HouseworkSettings(photo_storage_folder=str(housework_photo_dir()))
        session.add(settings)
        session.commit()
        session.refresh(settings)
    elif is_production() and (settings.photo_storage_folder.startswith("~/") or settings.photo_storage_folder.startswith("/Users/")):
        settings.photo_storage_folder = str(housework_photo_dir())
        settings.updated_at = utc_now()
        session.add(settings)
        session.commit()
        session.refresh(settings)
    return settings


def existing_housework_minutes_by_date(session: Session, start: date, end: date) -> dict[date, int]:
    blocks = list(
        session.exec(
            select(TimeBlock).where(
                TimeBlock.category == "housework",
                TimeBlock.date >= start,
                TimeBlock.date <= end,
                TimeBlock.status != "cancelled",
            )
        ).all()
    )
    totals: dict[date, int] = {}
    for block in blocks:
        totals[block.date] = totals.get(block.date, 0) + block.estimated_minutes
    requests = list(
        session.exec(
            select(ScheduleRequest).where(
                ScheduleRequest.source_module == "housework",
                ScheduleRequest.status.in_(["pending", "scheduled"]),
            )
        ).all()
    )
    for request in requests:
        target = request.latest_date or request.earliest_date
        if target is not None and start <= target <= end:
            totals[target] = totals.get(target, 0) + request.estimated_minutes
    return totals


def approved_unscheduled_chunks(session: Session) -> tuple[list[CleaningJobChunk], dict[int, CleaningJob]]:
    approved_jobs = list(
        session.exec(
            select(CleaningJob)
            .where(CleaningJob.status.in_(["approved", "skipped"]))
            .order_by(CleaningJob.due_date, CleaningJob.created_at)
        ).all()
    )
    job_by_id = {job.id: job for job in approved_jobs if job.id is not None}
    for job in approved_jobs:
        existing = list(
            session.exec(
                select(CleaningJobChunk).where(
                    CleaningJobChunk.cleaning_job_id == job.id,
                    CleaningJobChunk.status != "archived",
                )
            ).all()
        )
        if not existing:
            create_chunks_for_job(session, job)

    chunks = list(
        session.exec(
            select(CleaningJobChunk)
            .where(
                CleaningJobChunk.status.in_(["approved", "skipped"]),
                CleaningJobChunk.schedule_request_id == None,  # noqa: E711
                CleaningJobChunk.planner_time_block_id == None,  # noqa: E711
            )
            .order_by(CleaningJobChunk.sequence_order)
        ).all()
    )
    chunks = [chunk for chunk in chunks if chunk.cleaning_job_id in job_by_id]
    chunks.sort(
        key=lambda chunk: (
            PRIORITY_WEIGHT.get(job_by_id[chunk.cleaning_job_id].priority, 1),
            job_by_id[chunk.cleaning_job_id].due_date or date.max,
            chunk.estimated_minutes,
            chunk.sequence_order,
        )
    )
    return chunks, job_by_id


def schedule_chunks(
    session: Session,
    *,
    week_start: date | None = None,
    target_date: date | None = None,
) -> HouseworkScheduleResult:
    settings = get_housework_settings(session)
    start = target_date or week_start_for(week_start or date.today())
    end = target_date or (start + timedelta(days=6))
    day_keys = [target_date] if target_date else [start + timedelta(days=offset) for offset in range(7)]
    preferred_days = set(parse_preferred_days(settings))
    eligible_days = [day for day in day_keys if day.weekday() in preferred_days]
    if not eligible_days:
        eligible_days = day_keys
    eligible_days = eligible_days[: settings.max_housework_days_per_week]

    minutes_by_day = existing_housework_minutes_by_date(session, start, end)
    room_counts_by_day: dict[date, dict[int | None, int]] = {day: {} for day in eligible_days}
    chunks, job_by_id = approved_unscheduled_chunks(session)
    scheduled_chunks: list[CleaningJobChunk] = []
    schedule_requests: list[ScheduleRequest] = []
    unscheduled_job_ids: set[int] = set()
    warnings: list[str] = []

    for chunk in chunks:
        job = job_by_id[chunk.cleaning_job_id]
        candidate_days = sorted(
            eligible_days,
            key=lambda day: (
                minutes_by_day.get(day, 0),
                room_counts_by_day.setdefault(day, {}).get(job.room_id, 0),
                day,
            ),
        )
        selected_day = None
        for day in candidate_days:
            used = minutes_by_day.get(day, 0)
            if used + chunk.estimated_minutes <= settings.max_housework_minutes_per_day:
                selected_day = day
                break
        if selected_day is None:
            unscheduled_job_ids.add(job.id)
            continue

        used = minutes_by_day.get(selected_day, 0)
        from .scheduling_hooks import create_housework_chunk_schedule_request

        schedule_request = create_housework_chunk_schedule_request(session, chunk, job, target_date=selected_day)
        minutes_by_day[selected_day] = used + chunk.estimated_minutes
        room_counts_by_day.setdefault(selected_day, {})[job.room_id] = (
            room_counts_by_day.setdefault(selected_day, {}).get(job.room_id, 0) + 1
        )
        scheduled_chunks.append(chunk)
        schedule_requests.append(schedule_request)

    if unscheduled_job_ids:
        warnings.append("Some approved jobs were left unscheduled because they would exceed the housework load limit.")
        unscheduled_jobs_for_review = [job_by_id[job_id] for job_id in unscheduled_job_ids if job_id in job_by_id]
        record_system_log(
            session,
            level="warning",
            module="housework",
            message="Some housework jobs could not be scheduled",
            details={"job_ids": [job.id for job in unscheduled_jobs_for_review], "max_minutes_per_day": settings.max_housework_minutes_per_day},
        )
        for job in unscheduled_jobs_for_review:
            if job.priority == "high":
                create_review_item(
                    session,
                    source_module="housework",
                    source_object_type="cleaning_job",
                    source_object_id=job.id,
                    title=f"High-priority housework was not scheduled: {job.title}",
                    description="The housework load limit left this job unscheduled. Review the job, chunk size, or daily limit.",
                    severity="important",
                    action_url="/housework/schedule",
                )

    process_result = process_pending_requests(session, start_date=start, end_date=end)
    if process_result.conflicts:
        warnings.extend(conflict.title for conflict in process_result.conflicts if conflict.title not in warnings)

    session.commit()
    for chunk in scheduled_chunks:
        session.refresh(chunk)
    unscheduled_jobs = [job_by_id[job_id] for job_id in unscheduled_job_ids if job_id in job_by_id]
    blocks = list(
        session.exec(
            select(TimeBlock).where(TimeBlock.category == "housework", TimeBlock.date >= start, TimeBlock.date <= end).order_by(TimeBlock.date, TimeBlock.start_time)
        ).all()
    )
    return HouseworkScheduleResult(
        week_start=start if target_date is None else None,
        date=target_date,
        scheduled_chunks=scheduled_chunks,
        unscheduled_jobs=unscheduled_jobs,
        schedule_requests=schedule_requests,
        time_blocks=blocks,
        minutes_by_date={day.isoformat(): minutes for day, minutes in sorted(minutes_by_day.items())},
        warnings=warnings,
    )


def complete_chunk(session: Session, chunk: CleaningJobChunk) -> CleaningJobChunk:
    chunk.status = "completed"
    chunk.completed_at = utc_now()
    chunk.updated_at = utc_now()
    if chunk.planner_time_block_id:
        block = session.get(TimeBlock, chunk.planner_time_block_id)
        if block:
            block.status = "completed"
            block.updated_at = utc_now()
            session.add(block)
    session.add(chunk)
    session.commit()
    session.refresh(chunk)

    sibling_chunks = list(session.exec(select(CleaningJobChunk).where(CleaningJobChunk.cleaning_job_id == chunk.cleaning_job_id)).all())
    if sibling_chunks and all(sibling.status == "completed" for sibling in sibling_chunks if sibling.status != "archived"):
        job = session.get(CleaningJob, chunk.cleaning_job_id)
        if job:
            job.status = "completed"
            job.last_completed_at = utc_now()
            job.updated_at = utc_now()
            session.add(job)
            session.commit()
    return chunk


def skip_chunk(session: Session, chunk: CleaningJobChunk) -> CleaningJobChunk:
    chunk.status = "skipped"
    chunk.updated_at = utc_now()
    if chunk.planner_time_block_id:
        block = session.get(TimeBlock, chunk.planner_time_block_id)
        if block:
            block.status = "skipped"
            block.updated_at = utc_now()
            session.add(block)
    session.add(chunk)
    session.commit()
    session.refresh(chunk)
    create_review_item(
        session,
        source_module="housework",
        source_object_type="cleaning_job_chunk",
        source_object_id=chunk.id,
        title=f"Reschedule skipped housework: {chunk.title}",
        description="This housework chunk was skipped and can be rescheduled lightly.",
        severity="info",
        action_url="/housework/review",
    )
    return chunk
