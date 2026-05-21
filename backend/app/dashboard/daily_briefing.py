from __future__ import annotations

from datetime import date, datetime, time, timedelta

from sqlmodel import Session, select

from ..core.habit_streaks import compute_active_habit_streaks
from ..models import (
    DailyBriefing,
    DailyBriefingCache,
    GroceryList,
    ImportedTransactionRaw,
    MealPlanEntry,
    Recipe,
    StatementTransactionRaw,
    TimeBlock,
    utc_now,
)


CACHE_TTL = timedelta(minutes=30)
STRUCTURAL_BLOCK_CATEGORIES = {"sleep", "rest", "routine"}
STRUCTURAL_BLOCK_TITLES = {
    "sleep",
    "am routine",
    "pm routine",
    "morning routine",
    "wind down",
    "wake up",
}


def _active_blocks(session: Session, target_date: date) -> list[TimeBlock]:
    return list(
        session.exec(
            select(TimeBlock)
            .where(
                TimeBlock.date == target_date,
                TimeBlock.status.notin_(["cancelled", "skipped", "completed", "archived"]),
            )
            .order_by(TimeBlock.start_time, TimeBlock.end_time)
        ).all()
    )


def _format_time(value: time) -> str:
    text = value.strftime("%I:%M %p").lstrip("0")
    return text.replace(":00 ", " ")


def _plural(count: int, singular: str, plural_text: str | None = None) -> str:
    return f"{count} {singular if count == 1 else plural_text or f'{singular}s'}"


def _is_structural_block(block: TimeBlock) -> bool:
    category = (block.category or "").strip().lower()
    title = " ".join((block.title or "").strip().lower().split())
    return category in STRUCTURAL_BLOCK_CATEGORIES or title in STRUCTURAL_BLOCK_TITLES


def schedule_sentence(session: Session, target_date: date) -> str | None:
    blocks = [block for block in _active_blocks(session, target_date) if not _is_structural_block(block)]
    if not blocks:
        return None
    first = blocks[0]
    return f"Today you have {_plural(len(blocks), 'block')}; first up is '{first.title}' at {_format_time(first.start_time)}."


def habit_sentence(session: Session) -> str | None:
    streaks = [streak for streak in compute_active_habit_streaks(session) if streak.current_streak >= 2]
    if not streaks:
        return None
    streak = sorted(streaks, key=lambda item: (item.at_risk, item.current_streak), reverse=True)[0]
    if streak.at_risk:
        return f"Your {streak.habit_name} streak is at {streak.current_streak} days — don't break it tonight."
    return f"Your {streak.habit_name} streak is at {streak.current_streak} days."


def meals_sentence(session: Session, target_date: date) -> str | None:
    entries = list(session.exec(select(MealPlanEntry).where(MealPlanEntry.date == target_date).order_by(MealPlanEntry.meal_slot)).all())
    grocery = session.exec(
        select(GroceryList)
        .where(GroceryList.status.notin_(["completed", "archived"]))
        .order_by(GroceryList.created_at.desc())
    ).first()
    recipe_title: str | None = None
    planned_entries = [entry for entry in entries if entry.recipe_id is not None]
    dinner = next((entry for entry in planned_entries if entry.meal_slot == "dinner"), planned_entries[0] if planned_entries else None)
    if dinner is not None:
        recipe = session.get(Recipe, dinner.recipe_id)
        recipe_title = recipe.title if recipe else "your planned meal"
    if recipe_title and grocery:
        return f"Tonight's plan: {recipe_title}. Grocery list is ready."
    if recipe_title:
        return f"Tonight's plan: {recipe_title}."
    if grocery:
        return "Grocery list is ready."
    return None


def finance_sentence(session: Session) -> str | None:
    raw_count = len(list(session.exec(select(ImportedTransactionRaw).where(ImportedTransactionRaw.status == "needs_review")).all()))
    statement_count = len(list(session.exec(select(StatementTransactionRaw).where(StatementTransactionRaw.status == "needs_review")).all()))
    count = raw_count + statement_count
    if count == 0:
        return None
    return f"{_plural(count, 'transaction')} waiting review."


def closing_sentence(session: Session, target_date: date) -> str | None:
    minutes = sum(block.estimated_minutes for block in _active_blocks(session, target_date))
    if minutes == 0:
        return None
    if minutes < 120:
        return "Lighter day than usual."
    if minutes > 360:
        return "Heavy day — pace yourself."
    return None


def generate_daily_briefing(session: Session, target_date: date) -> DailyBriefing:
    return DailyBriefing(
        target_date=target_date,
        weather_sentence=None,
        schedule_sentence=schedule_sentence(session, target_date),
        habit_sentence=habit_sentence(session),
        meals_sentence=meals_sentence(session, target_date),
        finance_sentence=finance_sentence(session),
        closing_sentence=closing_sentence(session, target_date),
        generated_at=utc_now(),
    )


def _briefing_from_cache(cache: DailyBriefingCache) -> DailyBriefing:
    return DailyBriefing(
        target_date=cache.target_date,
        weather_sentence=cache.weather_sentence,
        schedule_sentence=cache.schedule_sentence,
        habit_sentence=cache.habit_sentence,
        meals_sentence=cache.meals_sentence,
        finance_sentence=cache.finance_sentence,
        closing_sentence=cache.closing_sentence,
        generated_at=cache.generated_at,
    )


def _cache_briefing(session: Session, briefing: DailyBriefing) -> DailyBriefing:
    cache = DailyBriefingCache(
        target_date=briefing.target_date,
        weather_sentence=briefing.weather_sentence,
        schedule_sentence=briefing.schedule_sentence,
        habit_sentence=briefing.habit_sentence,
        meals_sentence=briefing.meals_sentence,
        finance_sentence=briefing.finance_sentence,
        closing_sentence=briefing.closing_sentence,
        generated_at=briefing.generated_at,
    )
    session.add(cache)
    session.commit()
    session.refresh(cache)
    return _briefing_from_cache(cache)


def get_or_generate_daily_briefing(session: Session, target_date: date, *, refresh: bool = False) -> DailyBriefing:
    if not refresh:
        cutoff = utc_now() - CACHE_TTL
        cached = session.exec(
            select(DailyBriefingCache)
            .where(DailyBriefingCache.target_date == target_date, DailyBriefingCache.generated_at >= cutoff)
            .order_by(DailyBriefingCache.generated_at.desc())
        ).first()
        if cached is not None:
            return _briefing_from_cache(cached)
    return _cache_briefing(session, generate_daily_briefing(session, target_date))
