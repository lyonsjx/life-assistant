from __future__ import annotations

from dataclasses import dataclass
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
WEEKDAY_RRULE_CODES = ("MO", "TU", "WE", "TH", "FR", "SA", "SU")


@dataclass(frozen=True)
class RecurrenceSpec:
    """Supported RRULE subset: FREQ=DAILY, FREQ=WEEKLY;BYDAY=MO,WE,FR, or FREQ=MONTHLY;BYMONTHDAY=15."""

    freq: str
    byday: set[int] | None = None
    bymonthday: int | None = None


def parse_recurrence_rule(value: str | None, *, anchor_date: date | None = None, preferred_days: str | None = None) -> RecurrenceSpec | None:
    if not value:
        return None
    cleaned = value.strip()
    if not cleaned or cleaned.lower() == "none":
        return None

    lower = cleaned.lower()
    preferred = parse_preferred_days(preferred_days)
    anchor_weekday = anchor_date.weekday() if anchor_date else None
    if lower == "daily":
        return RecurrenceSpec(freq="DAILY")
    if lower == "weekdays":
        return RecurrenceSpec(freq="WEEKLY", byday={0, 1, 2, 3, 4})
    if lower == "weekly":
        return RecurrenceSpec(freq="WEEKLY", byday=preferred or ({anchor_weekday} if anchor_weekday is not None else None))
    if lower == "monthly":
        return RecurrenceSpec(freq="MONTHLY", bymonthday=anchor_date.day if anchor_date else None)

    parts: dict[str, str] = {}
    for part in cleaned.split(";"):
        if "=" not in part:
            continue
        key, raw = part.split("=", 1)
        parts[key.strip().upper()] = raw.strip().upper()

    freq = parts.get("FREQ")
    if freq == "DAILY":
        return RecurrenceSpec(freq="DAILY")
    if freq == "WEEKLY":
        byday_value = parts.get("BYDAY")
        days: set[int] | None = None
        if byday_value:
            parsed_days = {WEEKDAY_RRULE_CODES.index(code.strip()) for code in byday_value.split(",") if code.strip() in WEEKDAY_RRULE_CODES}
            days = parsed_days or None
        return RecurrenceSpec(freq="WEEKLY", byday=days or preferred or ({anchor_weekday} if anchor_weekday is not None else None))
    if freq == "MONTHLY":
        bymonthday = parts.get("BYMONTHDAY")
        try:
            day = int(bymonthday) if bymonthday else (anchor_date.day if anchor_date else 1)
        except ValueError:
            return None
        if 1 <= day <= 31:
            return RecurrenceSpec(freq="MONTHLY", bymonthday=day)
    return None


def recurrence_summary(value: str | None) -> str | None:
    spec = parse_recurrence_rule(value)
    if spec is None:
        return None
    if spec.freq == "DAILY":
        return "Repeats daily"
    if spec.freq == "WEEKLY":
        days = spec.byday or set(range(7))
        labels = ", ".join(WEEKDAY_RRULE_CODES[day].title() for day in sorted(days))
        return f"Repeats weekly on {labels}"
    if spec.freq == "MONTHLY":
        return f"Repeats monthly on day {spec.bymonthday}"
    return "Repeats"


def recurring_dates_for_request(request: ScheduleRequest, start_date: date, end_date: date) -> list[date]:
    spec = parse_recurrence_rule(request.recurrence_rule, anchor_date=request.earliest_date or start_date, preferred_days=request.preferred_days)
    if spec is None:
        return []
    first = max(start_date, request.earliest_date or start_date)
    last = min(end_date, request.latest_date or end_date) if request.latest_date else end_date
    if first > last:
        return []

    dates = [first + timedelta(days=offset) for offset in range((last - first).days + 1)]
    if spec.freq == "DAILY":
        return dates
    if spec.freq == "WEEKLY":
        days = spec.byday or ({(request.earliest_date or start_date).weekday()})
        return [target_date for target_date in dates if target_date.weekday() in days]
    if spec.freq == "MONTHLY":
        day = spec.bymonthday or (request.earliest_date or start_date).day
        return [target_date for target_date in dates if target_date.day == day]
    return []


def is_recurring_request(request: ScheduleRequest) -> bool:
    return parse_recurrence_rule(request.recurrence_rule, anchor_date=request.earliest_date, preferred_days=request.preferred_days) is not None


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


def find_slot_for_request(session: Session, request: ScheduleRequest, *, start_date: date, end_date: date) -> tuple[date, time, time] | None:
    for target_date in candidate_dates_for_request(request, start_date, end_date):
        if not can_fit_category_load(session, request.requested_category, target_date, request.estimated_minutes):
            continue
        for window_start, window_end in windows_for_request(session, request, target_date):
            slot = find_slot_in_window(session, request, target_date, window_start, window_end)
            if slot is None:
                continue
            return target_date, slot[0], slot[1]
    return None


def schedule_request_if_possible(session: Session, request: ScheduleRequest, *, start_date: date, end_date: date) -> TimeBlock | None:
    slot = find_slot_for_request(session, request, start_date=start_date, end_date=end_date)
    if slot is None:
        return None
    target_date, start_time, end_time = slot
    return convert_request_to_time_block(session, request, target_date=target_date, start_time=start_time, end_time=end_time)


def existing_recurring_instance(session: Session, request: ScheduleRequest, target_date: date) -> TimeBlock | None:
    if request.id is None:
        return None
    return session.exec(
        select(TimeBlock)
        .where(
            TimeBlock.source_schedule_request_id == request.id,
            TimeBlock.date == target_date,
        )
        .order_by(TimeBlock.created_at.desc())
    ).first()


def schedule_recurring_request_instances(session: Session, request: ScheduleRequest, *, start_date: date, end_date: date) -> tuple[list[TimeBlock], list[date]]:
    horizon_end = end_date + timedelta(days=7)
    if request.latest_date is not None:
        horizon_end = min(horizon_end, request.latest_date)
    blocks: list[TimeBlock] = []
    missed_dates: list[date] = []

    for target_date in recurring_dates_for_request(request, start_date, horizon_end):
        if existing_recurring_instance(session, request, target_date) is not None:
            continue
        slot = find_slot_for_request(session, request, start_date=target_date, end_date=target_date)
        if slot is None:
            if target_date <= end_date:
                missed_dates.append(target_date)
            continue
        _, start_time, end_time = slot
        blocks.append(convert_request_to_time_block(session, request, target_date=target_date, start_time=start_time, end_time=end_time))
    return blocks, missed_dates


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
            if is_recurring_request(request):
                blocks, missed_dates = schedule_recurring_request_instances(session, request, start_date=start_date, end_date=end_date)
                if blocks:
                    session.refresh(request)
                    scheduled.append(request)
                if missed_dates and not blocks:
                    conflicts.append(
                        create_unscheduled_conflict(
                            session,
                            request,
                            reason=f"No valid open slot was found for the next recurring occurrence on {missed_dates[0].isoformat()}.",
                        )
                    )
                continue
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
