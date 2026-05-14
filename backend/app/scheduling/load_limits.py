from __future__ import annotations

from datetime import date, timedelta

from sqlmodel import Session, select

from ..models import CategoryLoadLimit, CategoryLoadLimitCreate, CategoryLoadLimitUpdate, TimeBlock, utc_now
from .time_utils import week_start_for


DEFAULT_CATEGORY_LOAD_LIMITS = [
    CategoryLoadLimitCreate(category="housework", max_minutes_per_day=30, max_minutes_per_week=150, max_blocks_per_day=None),
    CategoryLoadLimitCreate(category="finance", max_minutes_per_day=60, max_minutes_per_week=90, max_blocks_per_day=None),
    CategoryLoadLimitCreate(category="finances", max_minutes_per_day=60, max_minutes_per_week=90, max_blocks_per_day=None),
    CategoryLoadLimitCreate(category="meals", max_minutes_per_day=180, max_minutes_per_week=240, max_blocks_per_day=None),
    CategoryLoadLimitCreate(category="fitness", max_minutes_per_day=180, max_minutes_per_week=600, max_blocks_per_day=None),
    CategoryLoadLimitCreate(category="admin", max_minutes_per_day=60, max_minutes_per_week=180, max_blocks_per_day=None),
]
INACTIVE_TIME_BLOCK_STATUSES = ["cancelled", "skipped", "completed", "archived"]


def seed_default_load_limits(session: Session) -> None:
    for limit in DEFAULT_CATEGORY_LOAD_LIMITS:
        existing_limits = list(session.exec(select(CategoryLoadLimit).where(CategoryLoadLimit.category == limit.category).order_by(CategoryLoadLimit.id)).all())
        if not existing_limits:
            session.add(CategoryLoadLimit.model_validate(limit))
            continue
        existing = existing_limits[0]
        changed = False
        for key, value in limit.model_dump().items():
            if getattr(existing, key) is None and value is not None:
                setattr(existing, key, value)
                changed = True
        if changed:
            session.add(existing)
        for duplicate in existing_limits[1:]:
            session.delete(duplicate)
    session.commit()


def update_load_limit(session: Session, limit: CategoryLoadLimit, update: CategoryLoadLimitUpdate) -> CategoryLoadLimit:
    for key, value in update.model_dump(exclude_unset=True).items():
        setattr(limit, key, value)
    limit.updated_at = utc_now()
    session.add(limit)
    session.commit()
    session.refresh(limit)
    return limit


def get_active_limit(session: Session, category: str) -> CategoryLoadLimit | None:
    return session.exec(
        select(CategoryLoadLimit).where(CategoryLoadLimit.category == category, CategoryLoadLimit.active == True)  # noqa: E712
    ).first()


def category_load_for_day(session: Session, category: str, target_date: date) -> tuple[int, int]:
    blocks = list(
        session.exec(
            select(TimeBlock).where(
                TimeBlock.category == category,
                TimeBlock.date == target_date,
                TimeBlock.status.notin_(INACTIVE_TIME_BLOCK_STATUSES),
            )
        ).all()
    )
    return sum(block.estimated_minutes for block in blocks), len(blocks)


def category_load_for_week(session: Session, category: str, target_date: date) -> int:
    week_start = week_start_for(target_date)
    week_end = week_start + timedelta(days=6)
    blocks = list(
        session.exec(
            select(TimeBlock).where(
                TimeBlock.category == category,
                TimeBlock.date >= week_start,
                TimeBlock.date <= week_end,
                TimeBlock.status.notin_(INACTIVE_TIME_BLOCK_STATUSES),
            )
        ).all()
    )
    return sum(block.estimated_minutes for block in blocks)


def can_fit_category_load(session: Session, category: str, target_date: date, minutes: int) -> bool:
    limit = get_active_limit(session, category)
    if limit is None:
        return True

    day_minutes, day_blocks = category_load_for_day(session, category, target_date)
    week_minutes = category_load_for_week(session, category, target_date)

    if limit.max_minutes_per_day is not None and day_minutes + minutes > limit.max_minutes_per_day:
        return False
    if limit.max_minutes_per_week is not None and week_minutes + minutes > limit.max_minutes_per_week:
        return False
    if limit.max_blocks_per_day is not None and day_blocks + 1 > limit.max_blocks_per_day:
        return False
    return True
