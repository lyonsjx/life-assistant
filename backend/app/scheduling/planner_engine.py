from __future__ import annotations

from datetime import date, time, timedelta

from sqlmodel import Session, select

from ..core.review_queue import create_review_item
from ..core.system_log import record_system_log
from ..models import EnergyProfile, ScheduleConflict, ScheduleConflictCreate, ScheduleConflictRead, ScheduleRequest, ScheduleRequestRead, SchedulingProcessResult, TimeBlock
from .conflict_detection import create_or_keep_conflict, detect_schedule_conflicts
from .load_limits import can_fit_category_load
from .schedule_requests import convert_request_to_time_block, day_blocks
from .time_utils import minutes_from_time, time_from_minutes, week_dates, week_start_for


RIGIDITY_WEIGHT = {"fixed": 0, "anchored": 1, "flexible": 2, "optional": 3}
PRIORITY_WEIGHT = {"high": 0, "medium": 1, "low": 2}
HIGH_FOCUS_CATEGORIES = {"coding", "school", "fitness", "training", "study"}
LIGHT_CATEGORIES = {"finance", "finances", "meal planning", "meals", "housework", "admin"}
BROAD_WINDOWS = {
    "morning": (time(8, 0), time(12, 0)),
    "afternoon": (time(12, 0), time(17, 0)),
    "evening": (time(17, 0), time(21, 0)),
    "night": (time(21, 0), time(23, 0)),
}
GENERATED_FLEX_BUFFER_MINUTES = 15


def parse_preferred_days(value: str | None) -> set[int] | None:
    if not value:
        return None
    names = {"mon": 0, "monday": 0, "tue": 1, "tuesday": 1, "wed": 2, "wednesday": 2, "thu": 3, "thursday": 3, "fri": 4, "friday": 4, "sat": 5, "saturday": 5, "sun": 6, "sunday": 6}
    days: set[int] = set()
    for part in value.split(","):
        cleaned = part.strip().lower()
        if not cleaned:
            continue
        if cleaned.isdigit():
            day = int(cleaned)
            if 0 <= day <= 6:
                days.add(day)
        elif cleaned in names:
            days.add(names[cleaned])
    return days or None


def candidate_dates_for_request(request: ScheduleRequest, start_date: date, end_date: date) -> list[date]:
    first = max(start_date, request.earliest_date or start_date)
    last = min(end_date, request.latest_date or end_date)
    if first > last:
        return []
    preferred_days = parse_preferred_days(request.preferred_days)
    dates = [first + timedelta(days=offset) for offset in range((last - first).days + 1)]
    preferred = [target_date for target_date in dates if preferred_days is not None and target_date.weekday() in preferred_days]
    remaining = [target_date for target_date in dates if target_date not in preferred]
    return preferred + remaining if preferred else dates


def energy_rank(category: str, energy_level: str) -> int:
    if category in HIGH_FOCUS_CATEGORIES:
        return {"high": 0, "medium": 1, "low": 2}.get(energy_level, 1)
    if category in LIGHT_CATEGORIES:
        return {"medium": 0, "low": 1, "high": 2}.get(energy_level, 1)
    return {"medium": 0, "high": 1, "low": 2}.get(energy_level, 1)


def clamp_window(start: time, end: time, request: ScheduleRequest) -> tuple[time, time] | None:
    start_minutes = minutes_from_time(start)
    end_minutes = minutes_from_time(end)
    if request.avoid_before_time is not None:
        start_minutes = max(start_minutes, minutes_from_time(request.avoid_before_time))
    if request.avoid_after_time is not None:
        end_minutes = min(end_minutes, minutes_from_time(request.avoid_after_time))
    if end_minutes - start_minutes < request.estimated_minutes:
        return None
    return time_from_minutes(start_minutes), time_from_minutes(end_minutes)


def windows_for_request(session: Session, request: ScheduleRequest, target_date: date) -> list[tuple[time, time]]:
    profiles = list(
        session.exec(
            select(EnergyProfile).where(
                EnergyProfile.day_of_week == target_date.weekday(),
                EnergyProfile.active == True,  # noqa: E712
            )
        ).all()
    )
    profiles.sort(key=lambda profile: (energy_rank(request.requested_category, profile.energy_level), profile.start_time))
    windows = [(profile.start_time, profile.end_time) for profile in profiles]

    if request.preferred_time_of_day in BROAD_WINDOWS:
        preferred_start, preferred_end = BROAD_WINDOWS[request.preferred_time_of_day]
        preferred_windows = []
        other_windows = []
        for start, end in windows:
            if minutes_from_time(start) < minutes_from_time(preferred_end) and minutes_from_time(end) > minutes_from_time(preferred_start):
                preferred_windows.append((max(start, preferred_start), min(end, preferred_end)))
            else:
                other_windows.append((start, end))
        windows = preferred_windows + other_windows

    if not windows:
        windows = [BROAD_WINDOWS.get(request.preferred_time_of_day or "", (time(9, 0), time(21, 0)))]

    clamped = [window for window in (clamp_window(start, end, request) for start, end in windows) if window is not None]
    return clamped


def find_slot_in_window(session: Session, request: ScheduleRequest, target_date: date, window_start: time, window_end: time) -> tuple[time, time] | None:
    occupied: list[tuple[int, int]] = []
    for block in day_blocks(session, target_date):
        start = minutes_from_time(block.start_time)
        end = minutes_from_time(block.end_time)
        if block.rigidity in {"flexible", "optional"}:
            end += GENERATED_FLEX_BUFFER_MINUTES
        occupied.append((start, end))
    occupied.sort()

    cursor = minutes_from_time(window_start)
    window_end_minutes = minutes_from_time(window_end)
    for start, end in occupied:
        if end <= cursor:
            continue
        if start >= window_end_minutes:
            break
        if start - cursor >= request.estimated_minutes:
            return time_from_minutes(cursor), time_from_minutes(cursor + request.estimated_minutes)
        cursor = max(cursor, end)

    if window_end_minutes - cursor >= request.estimated_minutes:
        return time_from_minutes(cursor), time_from_minutes(cursor + request.estimated_minutes)
    return None


def schedule_request_if_possible(session: Session, request: ScheduleRequest, *, start_date: date, end_date: date) -> TimeBlock | None:
    for target_date in candidate_dates_for_request(request, start_date, end_date):
        if not can_fit_category_load(session, request.requested_category, target_date, request.estimated_minutes):
            continue
        for window_start, window_end in windows_for_request(session, request, target_date):
            slot = find_slot_in_window(session, request, target_date, window_start, window_end)
            if slot is None:
                continue
            return convert_request_to_time_block(session, request, target_date=target_date, start_time=slot[0], end_time=slot[1])
    return None


def create_unscheduled_conflict(session: Session, request: ScheduleRequest, *, reason: str | None = None) -> ScheduleConflict:
    description = reason or "No valid open slot was found within the request's allowed dates and load limits."
    conflict = create_or_keep_conflict(
        session,
        ScheduleConflictCreate(
            date=request.latest_date,
            conflict_type="unscheduled_required_item" if request.rigidity in {"fixed", "anchored"} else "other",
            severity="critical" if request.rigidity in {"fixed", "anchored"} or request.priority == "high" else "warning",
            title=f"Could not schedule: {request.title}",
            description=description,
            source_module=request.source_module,
            source_object_type=request.source_object_type or "schedule_request",
            source_object_id=request.source_object_id,
            related_schedule_request_id=request.id,
        ),
    )
    create_review_item(
        session,
        source_module="scheduling",
        source_object_type="schedule_request",
        source_object_id=request.id,
        title=f"Scheduling failed: {request.title}",
        description=f"Planner could not place this request. {description}",
        severity="important" if conflict.severity == "critical" else "warning",
        action_url="/planner/requests",
    )
    record_system_log(
        session,
        level="warning",
        module="scheduling",
        message="Schedule request could not be placed",
        details={"request_id": request.id, "title": request.title, "reason": reason},
    )
    return conflict


def pending_requests(session: Session, *, start_date: date, end_date: date) -> list[ScheduleRequest]:
    requests = list(session.exec(select(ScheduleRequest).where(ScheduleRequest.status == "pending")).all())
    eligible = []
    for request in requests:
        if request.latest_date is not None and request.latest_date < start_date:
            eligible.append(request)
        elif request.earliest_date is not None and request.earliest_date > end_date:
            continue
        else:
            eligible.append(request)
    return sorted(
        eligible,
        key=lambda request: (
            RIGIDITY_WEIGHT.get(request.rigidity, 2),
            PRIORITY_WEIGHT.get(request.priority, 1),
            request.latest_date or end_date,
            request.estimated_minutes,
            request.created_at,
        ),
    )


def process_pending_requests(
    session: Session,
    *,
    start_date: date | None = None,
    end_date: date | None = None,
) -> SchedulingProcessResult:
    start_date = start_date or date.today()
    end_date = end_date or (start_date + timedelta(days=6))
    scheduled: list[ScheduleRequest] = []
    conflicts: list[ScheduleConflict] = []

    for request in pending_requests(session, start_date=start_date, end_date=end_date):
        try:
            block = schedule_request_if_possible(session, request, start_date=start_date, end_date=end_date)
        except ValueError as exc:
            conflicts.append(create_unscheduled_conflict(session, request, reason=str(exc)))
            continue
        if block is None:
            conflicts.append(create_unscheduled_conflict(session, request))
        else:
            session.refresh(request)
            scheduled.append(request)

    detection_conflicts = detect_schedule_conflicts(session, start_date=start_date, end_date=end_date)
    conflict_ids = {conflict.id for conflict in conflicts if conflict.id is not None}
    conflicts.extend(conflict for conflict in detection_conflicts if conflict.id not in conflict_ids)
    remaining = pending_requests(session, start_date=start_date, end_date=end_date)
    return SchedulingProcessResult(
        scheduled_requests=[ScheduleRequestRead.model_validate(request) for request in scheduled],
        pending_requests=[ScheduleRequestRead.model_validate(request) for request in remaining],
        conflicts=[ScheduleConflictRead.model_validate(conflict) for conflict in conflicts],
    )


def generate_day_from_requests(session: Session, target_date: date) -> SchedulingProcessResult:
    return process_pending_requests(session, start_date=target_date, end_date=target_date)


def generate_week_from_requests(session: Session, requested_week_start: date) -> SchedulingProcessResult:
    start = week_start_for(requested_week_start)
    return process_pending_requests(session, start_date=start, end_date=week_dates(start)[-1])


def approve_or_schedule_request(session: Session, request: ScheduleRequest) -> SchedulingProcessResult:
    start = request.earliest_date or date.today()
    end = request.latest_date or (start + timedelta(days=6))
    return process_pending_requests(session, start_date=start, end_date=end)
