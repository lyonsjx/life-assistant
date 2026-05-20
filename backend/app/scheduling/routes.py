from __future__ import annotations

from datetime import date, time, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlmodel import Field, SQLModel, Session, select

from ..database import get_session
from ..models import (
    CategoryLoadLimit,
    CategoryLoadLimitCreate,
    CategoryLoadLimitRead,
    CategoryLoadLimitUpdate,
    EnergyProfile,
    EnergyProfileCreate,
    EnergyProfileRead,
    EnergyProfileUpdate,
    ScheduleConflict,
    ScheduleConflictRead,
    ScheduleGenerateRequest,
    ScheduleRequest,
    ScheduleRequestCreate,
    ScheduleRequestRead,
    ScheduleRequestUpdate,
    SchedulingProcessResult,
    TimeBlock,
    TimeBlockRead,
)
from .conflict_detection import detect_schedule_conflicts, dismiss_conflict, resolve_conflict
from .energy_profiles import update_energy_profile
from .load_limits import update_load_limit
from .planner_engine import approve_or_schedule_request, find_slot_for_request, generate_day_from_requests, generate_week_from_requests, process_pending_requests
from .schedule_requests import block_has_overlap, cancel_schedule_request, create_one_off_time_block_from_request, create_schedule_request, reject_schedule_request, update_schedule_request


router = APIRouter(prefix="/scheduling", tags=["scheduling"])


class SlotSearchRequest(SQLModel):
    title: str = Field(min_length=1, max_length=200)
    estimated_minutes: int = Field(ge=1, le=1440)
    requested_category: str = Field(default="general", max_length=80)
    rigidity: str = Field(default="flexible", max_length=40)
    earliest_date: date | None = None
    latest_date: date | None = None
    preferred_window: str | None = Field(default="any", max_length=40)
    source_module: str = Field(default="planner", max_length=80)
    source_object_type: str | None = Field(default=None, max_length=120)
    source_object_id: int | None = None
    priority: str = Field(default="medium", max_length=40)


class SlotPlacementRequest(SlotSearchRequest):
    target_date: date
    start_time: time
    end_time: time


class SlotSearchResponse(SQLModel):
    found: bool
    target_date: date | None = None
    start_time: time | None = None
    end_time: time | None = None
    label: str | None = None
    reason: str | None = None


ALLOWED_PREFERRED_WINDOWS = {"morning", "afternoon", "evening", "night", "any", ""}


def _slot_dates(payload: SlotSearchRequest) -> tuple[date, date]:
    today = date.today()
    earliest = payload.earliest_date or today
    latest = payload.latest_date or (today + timedelta(days=14))
    if latest < earliest:
        raise HTTPException(status_code=400, detail="latest_date must be on or after earliest_date.")
    return earliest, latest


def _preferred_time_of_day(payload: SlotSearchRequest) -> str | None:
    preferred = (payload.preferred_window or "any").strip().lower()
    if preferred not in ALLOWED_PREFERRED_WINDOWS:
        raise HTTPException(status_code=400, detail="preferred_window must be morning, afternoon, evening, night, or any.")
    return None if preferred in {"", "any"} else preferred


def _request_from_slot_payload(payload: SlotSearchRequest, *, earliest: date, latest: date) -> ScheduleRequest:
    return ScheduleRequest(
        title=payload.title,
        source_module=payload.source_module or "planner",
        source_object_type=payload.source_object_type,
        source_object_id=payload.source_object_id,
        requested_category=payload.requested_category or "general",
        estimated_minutes=payload.estimated_minutes,
        priority=payload.priority or "medium",
        rigidity=payload.rigidity or "flexible",
        earliest_date=earliest,
        latest_date=latest,
        preferred_time_of_day=_preferred_time_of_day(payload),
        status="pending",
    )


def _slot_label(target_date: date, start_time: time, end_time: time) -> str:
    today = date.today()
    if target_date == today:
        day_label = "Today"
    elif target_date == today + timedelta(days=1):
        day_label = "Tomorrow"
    else:
        day_label = f"{target_date.strftime('%a %b')} {target_date.day}"
    return f"{day_label} {start_time.strftime('%H:%M')}-{end_time.strftime('%H:%M')}"


def request_or_404(session: Session, request_id: int) -> ScheduleRequest:
    schedule_request = session.get(ScheduleRequest, request_id)
    if schedule_request is None:
        raise HTTPException(status_code=404, detail="Schedule request not found")
    return schedule_request


def conflict_or_404(session: Session, conflict_id: int) -> ScheduleConflict:
    conflict = session.get(ScheduleConflict, conflict_id)
    if conflict is None:
        raise HTTPException(status_code=404, detail="Schedule conflict not found")
    return conflict


@router.get("/requests", response_model=list[ScheduleRequestRead])
def list_schedule_requests(
    status_filter: str | None = None,
    source_module: str | None = None,
    session: Session = Depends(get_session),
) -> list[ScheduleRequest]:
    statement = select(ScheduleRequest)
    if status_filter:
        statement = statement.where(ScheduleRequest.status == status_filter)
    if source_module:
        statement = statement.where(ScheduleRequest.source_module == source_module)
    return list(session.exec(statement.order_by(ScheduleRequest.created_at.desc())).all())


@router.post("/requests", response_model=ScheduleRequestRead, status_code=status.HTTP_201_CREATED)
def create_request(request: ScheduleRequestCreate, session: Session = Depends(get_session)) -> ScheduleRequest:
    return create_schedule_request(session, request)


@router.get("/requests/{request_id}", response_model=ScheduleRequestRead)
def get_request(request_id: int, session: Session = Depends(get_session)) -> ScheduleRequest:
    return request_or_404(session, request_id)


@router.patch("/requests/{request_id}", response_model=ScheduleRequestRead)
def patch_request(request_id: int, update: ScheduleRequestUpdate, session: Session = Depends(get_session)) -> ScheduleRequest:
    return update_schedule_request(session, request_or_404(session, request_id), update)


@router.post("/requests/{request_id}/schedule", response_model=SchedulingProcessResult)
def schedule_request(request_id: int, session: Session = Depends(get_session)) -> SchedulingProcessResult:
    return approve_or_schedule_request(session, request_or_404(session, request_id))


@router.post("/requests/{request_id}/reject", response_model=ScheduleRequestRead)
def reject_request(request_id: int, session: Session = Depends(get_session)) -> ScheduleRequest:
    return reject_schedule_request(session, request_or_404(session, request_id))


@router.post("/requests/{request_id}/cancel", response_model=ScheduleRequestRead)
def cancel_request(request_id: int, session: Session = Depends(get_session)) -> ScheduleRequest:
    return cancel_schedule_request(session, request_or_404(session, request_id))


@router.post("/generate-day", response_model=SchedulingProcessResult, status_code=status.HTTP_201_CREATED)
def generate_day(request: ScheduleGenerateRequest | None = None, session: Session = Depends(get_session)) -> SchedulingProcessResult:
    return generate_day_from_requests(session, request.date if request and request.date else date.today())


@router.post("/generate-week", response_model=SchedulingProcessResult, status_code=status.HTTP_201_CREATED)
def generate_week(request: ScheduleGenerateRequest | None = None, session: Session = Depends(get_session)) -> SchedulingProcessResult:
    return generate_week_from_requests(session, request.week_start if request and request.week_start else date.today())


@router.post("/requests/process-pending", response_model=SchedulingProcessResult)
def process_requests(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    session: Session = Depends(get_session),
) -> SchedulingProcessResult:
    return process_pending_requests(session, start_date=start_date, end_date=end_date)


@router.post("/find-slot", response_model=SlotSearchResponse)
def find_slot(payload: SlotSearchRequest, session: Session = Depends(get_session)) -> SlotSearchResponse:
    earliest, latest = _slot_dates(payload)
    request = _request_from_slot_payload(payload, earliest=earliest, latest=latest)
    slot = find_slot_for_request(session, request, start_date=earliest, end_date=latest)
    if slot is None:
        return SlotSearchResponse(found=False, reason="No open slot fits inside that allowed date window.")
    target_date, start_time, end_time = slot
    return SlotSearchResponse(
        found=True,
        target_date=target_date,
        start_time=start_time,
        end_time=end_time,
        label=_slot_label(target_date, start_time, end_time),
    )


@router.post("/place-at-slot", response_model=TimeBlockRead, status_code=status.HTTP_201_CREATED)
def place_at_slot(payload: SlotPlacementRequest, session: Session = Depends(get_session)) -> TimeBlock:
    earliest, latest = _slot_dates(payload)
    if payload.target_date < earliest or payload.target_date > latest:
        raise HTTPException(status_code=400, detail="target_date must stay inside the allowed date window.")
    if payload.end_time <= payload.start_time:
        raise HTTPException(status_code=400, detail="end_time must be after start_time.")
    overlapping = block_has_overlap(session, payload.target_date, payload.start_time, payload.end_time)
    if overlapping is not None:
        detail = f"That time already has {overlapping.title}. I left everything unchanged."
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=detail)
    request = _request_from_slot_payload(payload, earliest=earliest, latest=latest)
    try:
        return create_one_off_time_block_from_request(
            session,
            request,
            target_date=payload.target_date,
            start_time=payload.start_time,
            end_time=payload.end_time,
        )
    except ValueError as exc:
        if "overlap" in str(exc).lower():
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"{exc}. I left everything unchanged.") from exc
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/conflicts", response_model=list[ScheduleConflictRead])
def list_conflicts(
    status_filter: str | None = None,
    session: Session = Depends(get_session),
) -> list[ScheduleConflict]:
    statement = select(ScheduleConflict)
    if status_filter:
        statement = statement.where(ScheduleConflict.status == status_filter)
    return list(session.exec(statement.order_by(ScheduleConflict.created_at.desc())).all())


@router.get("/conflicts/open", response_model=list[ScheduleConflictRead])
def list_open_conflicts(session: Session = Depends(get_session)) -> list[ScheduleConflict]:
    return list(
        session.exec(select(ScheduleConflict).where(ScheduleConflict.status == "open").order_by(ScheduleConflict.created_at.desc())).all()
    )


@router.post("/conflicts/detect", response_model=list[ScheduleConflictRead])
def detect_conflicts(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    session: Session = Depends(get_session),
) -> list[ScheduleConflict]:
    return detect_schedule_conflicts(session, start_date=start_date, end_date=end_date)


@router.post("/conflicts/{conflict_id}/resolve", response_model=ScheduleConflictRead)
def resolve_conflict_endpoint(conflict_id: int, session: Session = Depends(get_session)) -> ScheduleConflict:
    return resolve_conflict(session, conflict_or_404(session, conflict_id))


@router.post("/conflicts/{conflict_id}/dismiss", response_model=ScheduleConflictRead)
def dismiss_conflict_endpoint(conflict_id: int, session: Session = Depends(get_session)) -> ScheduleConflict:
    return dismiss_conflict(session, conflict_or_404(session, conflict_id))


@router.get("/energy-profiles", response_model=list[EnergyProfileRead])
def list_energy_profiles(session: Session = Depends(get_session)) -> list[EnergyProfile]:
    return list(session.exec(select(EnergyProfile).order_by(EnergyProfile.day_of_week, EnergyProfile.start_time)).all())


@router.post("/energy-profiles", response_model=EnergyProfileRead, status_code=status.HTTP_201_CREATED)
def create_energy_profile(profile: EnergyProfileCreate, session: Session = Depends(get_session)) -> EnergyProfile:
    db_profile = EnergyProfile.model_validate(profile)
    session.add(db_profile)
    session.commit()
    session.refresh(db_profile)
    return db_profile


@router.patch("/energy-profiles/{profile_id}", response_model=EnergyProfileRead)
def patch_energy_profile(profile_id: int, update: EnergyProfileUpdate, session: Session = Depends(get_session)) -> EnergyProfile:
    profile = session.get(EnergyProfile, profile_id)
    if profile is None:
        raise HTTPException(status_code=404, detail="Energy profile not found")
    return update_energy_profile(session, profile, update)


@router.delete("/energy-profiles/{profile_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_energy_profile(profile_id: int, session: Session = Depends(get_session)) -> Response:
    profile = session.get(EnergyProfile, profile_id)
    if profile is None:
        raise HTTPException(status_code=404, detail="Energy profile not found")
    session.delete(profile)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/load-limits", response_model=list[CategoryLoadLimitRead])
def list_load_limits(session: Session = Depends(get_session)) -> list[CategoryLoadLimit]:
    return list(session.exec(select(CategoryLoadLimit).order_by(CategoryLoadLimit.category)).all())


@router.post("/load-limits", response_model=CategoryLoadLimitRead, status_code=status.HTTP_201_CREATED)
def create_load_limit(limit: CategoryLoadLimitCreate, session: Session = Depends(get_session)) -> CategoryLoadLimit:
    db_limit = CategoryLoadLimit.model_validate(limit)
    session.add(db_limit)
    session.commit()
    session.refresh(db_limit)
    return db_limit


@router.patch("/load-limits/{limit_id}", response_model=CategoryLoadLimitRead)
def patch_load_limit(limit_id: int, update: CategoryLoadLimitUpdate, session: Session = Depends(get_session)) -> CategoryLoadLimit:
    limit = session.get(CategoryLoadLimit, limit_id)
    if limit is None:
        raise HTTPException(status_code=404, detail="Category load limit not found")
    return update_load_limit(session, limit, update)


@router.delete("/load-limits/{limit_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_load_limit(limit_id: int, session: Session = Depends(get_session)) -> Response:
    limit = session.get(CategoryLoadLimit, limit_id)
    if limit is None:
        raise HTTPException(status_code=404, detail="Category load limit not found")
    session.delete(limit)
    session.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)
