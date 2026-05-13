from __future__ import annotations

from datetime import time

from sqlmodel import Session, select

from ..core.audit_log import record_audit_log
from ..models import ScheduleAnchor, ScheduleAnchorCreate, ScheduleAnchorUpdate, ScheduleTemplate, utc_now


DEFAULT_ANCHORS = [
    ("Sleep", "sleep", 0, time(0, 0), time(9, 30), "weekly", "fixed", "Mon-Thu default sleep anchor."),
    ("Sleep", "sleep", 1, time(0, 0), time(9, 30), "weekly", "fixed", "Mon-Thu default sleep anchor."),
    ("Sleep", "sleep", 2, time(0, 0), time(9, 30), "weekly", "fixed", "Mon-Thu default sleep anchor."),
    ("Sleep", "sleep", 3, time(0, 0), time(9, 30), "weekly", "fixed", "Mon-Thu default sleep anchor."),
    ("Sleep", "sleep", 4, time(4, 0), time(11, 30), "weekly", "fixed", "Fri-Sun default sleep anchor after work nights."),
    ("Sleep", "sleep", 5, time(4, 0), time(11, 30), "weekly", "fixed", "Fri-Sun default sleep anchor after work nights."),
    ("Sleep", "sleep", 6, time(4, 0), time(11, 30), "weekly", "fixed", "Fri-Sun default sleep anchor after work nights."),
]


def reconcile_default_sleep_anchors(session: Session) -> None:
    default_windows = {(time(0, 0), time(9, 30)), (time(4, 0), time(11, 30))}
    desired_by_day = {day: (start, end, notes) for _, _, day, start, end, _, _, notes in DEFAULT_ANCHORS}
    for anchor in session.exec(select(ScheduleAnchor).where(ScheduleAnchor.title == "Sleep", ScheduleAnchor.anchor_type == "sleep", ScheduleAnchor.active == True)).all():  # noqa: E712
        if anchor.day_of_week is None or anchor.day_of_week not in desired_by_day:
            continue
        if (anchor.start_time, anchor.end_time) not in default_windows:
            continue
        start, end, notes = desired_by_day[anchor.day_of_week]
        anchor.start_time = start
        anchor.end_time = end
        anchor.notes = notes
        anchor.updated_at = utc_now()
        session.add(anchor)


def seed_default_schedule_anchors(session: Session) -> list[ScheduleAnchor]:
    reconcile_default_sleep_anchors(session)
    for title, anchor_type, day, start, end, recurrence, rigidity, notes in DEFAULT_ANCHORS:
        existing = session.exec(
            select(ScheduleAnchor).where(
                ScheduleAnchor.title == title,
                ScheduleAnchor.anchor_type == anchor_type,
                ScheduleAnchor.day_of_week == day,
                ScheduleAnchor.start_time == start,
                ScheduleAnchor.end_time == end,
            )
        ).first()
        if existing is None:
            session.add(
                ScheduleAnchor(
                    title=title,
                    anchor_type=anchor_type,
                    day_of_week=day,
                    start_time=start,
                    end_time=end,
                    recurrence_rule=recurrence,
                    rigidity=rigidity,
                    active=True,
                    notes=notes,
                )
            )
    session.commit()
    return list_anchors(session)


def list_anchors(session: Session) -> list[ScheduleAnchor]:
    return list(session.exec(select(ScheduleAnchor).order_by(ScheduleAnchor.day_of_week, ScheduleAnchor.start_time)).all())


def create_anchor(session: Session, payload: ScheduleAnchorCreate) -> ScheduleAnchor:
    anchor = ScheduleAnchor.model_validate(payload)
    session.add(anchor)
    session.commit()
    session.refresh(anchor)
    record_audit_log(session, actor="user", module="settings", action="create_schedule_anchor", object_type="schedule_anchor", object_id=anchor.id, after=anchor.model_dump())
    return anchor


def update_anchor(session: Session, anchor: ScheduleAnchor, update: ScheduleAnchorUpdate) -> ScheduleAnchor:
    before = anchor.model_dump()
    for key, value in update.model_dump(exclude_unset=True).items():
        setattr(anchor, key, value)
    anchor.updated_at = utc_now()
    session.add(anchor)
    session.commit()
    session.refresh(anchor)
    record_audit_log(session, actor="user", module="settings", action="update_schedule_anchor", object_type="schedule_anchor", object_id=anchor.id, before=before, after=anchor.model_dump())
    return anchor


def minutes_between(start: time, end: time) -> int:
    start_minutes = start.hour * 60 + start.minute
    end_minutes = end.hour * 60 + end.minute
    if end_minutes <= start_minutes:
        end_minutes += 24 * 60
    return end_minutes - start_minutes


def generate_schedule_templates_from_anchors(session: Session) -> list[ScheduleTemplate]:
    generated: list[ScheduleTemplate] = []
    for anchor in list_anchors(session):
        if not anchor.active or anchor.day_of_week is None:
            continue
        existing = session.exec(
            select(ScheduleTemplate).where(
                ScheduleTemplate.title == anchor.title,
                ScheduleTemplate.category == anchor.anchor_type,
                ScheduleTemplate.day_of_week == anchor.day_of_week,
                ScheduleTemplate.start_time == anchor.start_time,
            )
        ).first()
        if existing is not None:
            generated.append(existing)
            continue
        template = ScheduleTemplate(
            title=anchor.title,
            category=anchor.anchor_type,
            day_of_week=anchor.day_of_week,
            start_time=anchor.start_time,
            end_time=anchor.end_time,
            estimated_minutes=minutes_between(anchor.start_time, anchor.end_time),
            priority="high" if anchor.rigidity == "fixed" else "medium",
            rigidity=anchor.rigidity,
            recurrence=anchor.recurrence_rule or "weekly",
            status="active",
        )
        session.add(template)
        session.flush()
        generated.append(template)
    session.commit()
    return generated
