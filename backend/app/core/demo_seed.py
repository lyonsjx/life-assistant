from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import Any

from sqlmodel import Session, select

from ..finance_imports.demo_seed import DEMO_FINANCE_REVIEW_FILENAME, seed_demo_finance_review_data
from ..fitness.seed import DEMO_WORKOUT_TITLE, seed_demo_workout
from ..meals.grocery import generate_grocery_list_from_meal_plan
from ..meals.seed import seed_default_meals_data
from ..models import (
    ActionItem,
    CleaningJob,
    CleaningJobChunk,
    FinanceImportRun,
    GroceryList,
    GroceryListItem,
    Habit,
    HabitLog,
    ImportedTransactionRaw,
    Insight,
    MealPlan,
    MealPlanEntry,
    Recipe,
    Reminder,
    RunningWorkout,
    TimeBlock,
    utc_now,
)
from ..scheduling.time_utils import week_start_for
from .audit_log import record_audit_log
from .smoke_tests import DemoDataResult


DEMO_PREFIX = "[Demo]"
DEMO_SOURCE = "demo_mode"


def _demo_title(title: str) -> str:
    return f"{DEMO_PREFIX} {title}"


def _count(session: Session, model: type[Any], where_clause: Any) -> int:
    return len(list(session.exec(select(model).where(where_clause)).all()))


def _existing(session: Session, model: type[Any], where_clause: Any) -> Any | None:
    return session.exec(select(model).where(where_clause).limit(1)).first()


def _ensure_time_block(
    session: Session,
    *,
    title: str,
    category: str,
    block_date: date,
    start: time,
    end: time,
    minutes: int,
    priority: str = "medium",
) -> TimeBlock:
    existing = _existing(session, TimeBlock, TimeBlock.title == _demo_title(title))
    if existing is not None:
        return existing
    block = TimeBlock(
        title=_demo_title(title),
        category=category,
        date=block_date,
        start_time=start,
        end_time=end,
        estimated_minutes=minutes,
        priority=priority,
        rigidity="flexible",
        status="scheduled",
        source_type=DEMO_SOURCE,
    )
    session.add(block)
    session.flush()
    return block


def _seed_time_blocks(session: Session, anchor: date) -> None:
    week_start = week_start_for(anchor)
    primary_day = [
        ("Morning workout", "fitness", time(7, 0), time(7, 45), 45, "high"),
        ("Deep work sprint", "work", time(9, 0), time(10, 30), 90, "high"),
        ("Project follow-up", "work", time(13, 0), time(14, 0), 60, "medium"),
        ("Meal prep reset", "meals", time(16, 30), time(17, 15), 45, "medium"),
        ("Reading wind-down", "admin", time(20, 30), time(21, 0), 30, "low"),
    ]
    for title, category, start, end, minutes, priority in primary_day:
        _ensure_time_block(session, title=title, category=category, block_date=anchor, start=start, end=end, minutes=minutes, priority=priority)

    weekly_blocks = [
        (0, "Inbox sweep", "admin", time(8, 30), time(9, 0), 30),
        (0, "Dinner prep", "meals", time(18, 0), time(18, 40), 40),
        (1, "Strength training", "fitness", time(7, 15), time(8, 0), 45),
        (1, "Focus block", "work", time(10, 0), time(11, 30), 90),
        (2, "Home reset", "housework", time(12, 30), time(13, 0), 30),
        (2, "Reading buffer", "admin", time(19, 30), time(20, 0), 30),
        (3, "Easy run", "fitness", time(7, 0), time(7, 35), 35),
        (3, "Budget check", "finance", time(17, 30), time(18, 0), 30),
        (4, "Project wrap", "work", time(9, 30), time(10, 30), 60),
        (4, "Grocery planning", "meals", time(15, 0), time(15, 20), 20),
        (5, "Grocery shop", "meals", time(10, 30), time(11, 30), 60),
        (6, "Weekly reset", "review", time(18, 0), time(19, 0), 60),
    ]
    for offset, title, category, start, end, minutes in weekly_blocks:
        block_date = week_start + timedelta(days=offset)
        _ensure_time_block(session, title=title, category=category, block_date=block_date, start=start, end=end, minutes=minutes)


def _ensure_habit(session: Session, name: str, description: str, area: str) -> Habit:
    existing = _existing(session, Habit, Habit.name == _demo_title(name))
    if existing is not None:
        return existing
    habit = Habit(name=_demo_title(name), description=description, frequency="daily", area=area, is_active=True)
    session.add(habit)
    session.flush()
    return habit


def _ensure_habit_log(session: Session, habit: Habit, log_date: date, completed: bool) -> None:
    existing = session.exec(select(HabitLog).where(HabitLog.habit_id == habit.id, HabitLog.log_date == log_date)).first()
    if existing is not None:
        existing.completed = completed
        session.add(existing)
        return
    session.add(HabitLog(habit_id=habit.id or 0, log_date=log_date, completed=completed))


def _seed_habits(session: Session, anchor: date) -> None:
    habit_patterns = [
        ("Morning walk", "Get outside before the day gets noisy.", "fitness", lambda index: True),
        ("Read 10 pages", "A small daily reading habit.", "learning", lambda index: index not in {3, 8}),
        ("Stretch", "Keep the joints friendly.", "fitness", lambda index: index < 6),
        ("Kitchen reset", "Five minutes to keep tomorrow easier.", "home", lambda index: index % 3 != 0),
    ]
    for name, description, area, completed_for_index in habit_patterns:
        habit = _ensure_habit(session, name, description, area)
        for index in range(14):
            log_date = anchor - timedelta(days=13 - index)
            _ensure_habit_log(session, habit, log_date, bool(completed_for_index(index)))


def _seed_actions(session: Session, anchor: date) -> None:
    actions = [
        ("Send project update", "A fake high-priority action so Today has something useful to show.", "high", anchor - timedelta(days=1), 25),
        ("Book dental cleaning", "Demo overdue errand.", "medium", anchor - timedelta(days=2), 15),
        ("Prepare dinner containers", "Demo meal-prep support action.", "medium", anchor, 20),
        ("Review grocery list", "Check demo groceries before shopping.", "medium", anchor, 10),
        ("Text a friend back", "A human-sized demo reminder action.", "low", anchor + timedelta(days=1), 5),
        ("Pick weekend route", "Choose a low-stress long-run route.", "low", anchor + timedelta(days=3), 10),
    ]
    for title, description, priority, due_date, minutes in actions:
        if _existing(session, ActionItem, ActionItem.title == _demo_title(title)) is not None:
            continue
        session.add(
            ActionItem(
                title=_demo_title(title),
                description=description,
                source_module=DEMO_SOURCE,
                status="suggested",
                priority=priority,
                estimated_minutes=minutes,
                due_date=due_date,
            )
        )


def _seed_reminders(session: Session, anchor: date) -> None:
    base = datetime.combine(anchor, time(9, 0), tzinfo=utc_now().tzinfo)
    reminders = [
        ("Refill water bottle", "Tiny demo reminder for the morning.", base.replace(hour=9), "low", "personal"),
        ("Take a real lunch break", "Demo reminder to make the day feel sane.", base.replace(hour=12), "medium", "wellbeing"),
        ("Start wind-down", "Demo end-of-day nudge.", base.replace(hour=20), "medium", "routine"),
        ("Reply to yesterday's note", "Demo overdue reminder.", base - timedelta(days=1), "medium", "personal"),
        ("Prep gym bag", "Demo upcoming reminder.", base + timedelta(days=1, hours=10), "medium", "fitness"),
        ("Put bins out", "Demo housework reminder.", base + timedelta(days=2, hours=9), "low", "housework"),
        ("Check pantry staples", "Demo meal planning reminder.", base + timedelta(days=3, hours=7), "low", "meals"),
        ("Sunday reset", "Demo weekly reset reminder.", base + timedelta(days=5, hours=9), "medium", "review"),
    ]
    for title, description, trigger_at, priority, category in reminders:
        if _existing(session, Reminder, Reminder.title == _demo_title(title)) is not None:
            continue
        session.add(
            Reminder(
                title=_demo_title(title),
                description=description,
                source_module=DEMO_SOURCE,
                reminder_type="time_based",
                trigger_at=trigger_at,
                due_at=trigger_at,
                priority=priority,
                status="pending",
                category=category,
            )
        )


def _seed_meals(session: Session, anchor: date) -> None:
    seed_default_meals_data(session)
    week_start = week_start_for(anchor)
    plan_name = _demo_title(f"Meal plan {week_start.isoformat()}")
    meal_plan = _existing(session, MealPlan, MealPlan.name == plan_name)
    if meal_plan is None:
        meal_plan = MealPlan(
            week_start_date=week_start,
            name=plan_name,
            status="active",
            notes=f"{DEMO_SOURCE}: coherent demo meal plan.",
        )
        session.add(meal_plan)
        session.flush()

    recipes = list(session.exec(select(Recipe).where(Recipe.active == True).order_by(Recipe.id).limit(5)).all())  # noqa: E712
    for index, recipe in enumerate(recipes):
        entry_date = week_start + timedelta(days=index)
        existing = session.exec(
            select(MealPlanEntry).where(
                MealPlanEntry.meal_plan_id == meal_plan.id,
                MealPlanEntry.recipe_id == recipe.id,
                MealPlanEntry.date == entry_date,
                MealPlanEntry.meal_slot == "dinner",
            )
        ).first()
        if existing is not None:
            continue
        session.add(
            MealPlanEntry(
                meal_plan_id=meal_plan.id or 0,
                recipe_id=recipe.id or 0,
                date=entry_date,
                meal_slot="dinner",
                servings_planned=recipe.servings or 2,
                leftovers_expected=index in {1, 2},
                status="planned",
                notes=DEMO_SOURCE,
            )
        )
    session.flush()
    grocery_list = generate_grocery_list_from_meal_plan(session, meal_plan.id or 0)
    grocery_list.name = _demo_title(f"Grocery list {week_start.isoformat()}")
    grocery_list.status = "active"
    session.add(grocery_list)
    session.flush()


def _seed_insights(session: Session, anchor: date) -> None:
    insights = [
        ("A lighter morning works well", "Your demo schedule keeps the first hard focus block after the workout, which makes the morning feel less stacked.", "schedule_pattern"),
        ("Meal prep is already protected", "There is a meal-prep block and a grocery list in the demo week, so the food plan has a clear next step.", "meal_plan_status"),
    ]
    week_start = week_start_for(anchor)
    for title, description, insight_type in insights:
        if _existing(session, Insight, Insight.title == _demo_title(title)) is not None:
            continue
        session.add(
            Insight(
                title=_demo_title(title),
                description=description,
                insight_type=insight_type,
                source_module=DEMO_SOURCE,
                severity="info",
                status="active",
                data_start_date=week_start,
                data_end_date=week_start + timedelta(days=6),
                raw_context_json='{"source":"demo_mode"}',
            )
        )


def _seed_housework(session: Session, anchor: date) -> None:
    jobs = [
        ("Vacuum living room", "Quick pass through the main room so the floor feels reset.", "weekly", 20, "FREQ=WEEKLY"),
        ("Wipe bathroom sink", "Small recurring bathroom reset.", "weekly", 10, "FREQ=WEEKLY"),
        ("Reset entryway", "Shoes, mail, and surfaces back to neutral.", "biweekly", 15, "FREQ=WEEKLY;INTERVAL=2"),
    ]
    for title, description, job_type, minutes, recurrence in jobs:
        if _existing(session, CleaningJob, CleaningJob.title == _demo_title(title)) is not None:
            continue
        session.add(
            CleaningJob(
                title=_demo_title(title),
                description=description,
                job_type=job_type,
                source=DEMO_SOURCE,
                priority="medium",
                effort_level="small",
                estimated_minutes=minutes,
                minimum_chunk_minutes=10,
                maximum_chunk_minutes=max(15, minutes),
                recurrence_rule=recurrence,
                status="approved",
                due_date=anchor + timedelta(days=2),
                notes=DEMO_SOURCE,
            )
        )


def _demo_counts(session: Session) -> dict[str, int]:
    demo_meal_plan_ids = [
        plan.id
        for plan in session.exec(select(MealPlan).where(MealPlan.name.like(f"{DEMO_PREFIX}%"))).all()
        if plan.id is not None
    ]
    demo_grocery_ids = [
        grocery.id
        for grocery in session.exec(
            select(GroceryList).where(
                (GroceryList.name.like(f"{DEMO_PREFIX}%"))
                | (GroceryList.meal_plan_id.in_(demo_meal_plan_ids) if demo_meal_plan_ids else GroceryList.id == -1)
            )
        ).all()
        if grocery.id is not None
    ]
    demo_habit_ids = [habit.id for habit in session.exec(select(Habit).where(Habit.name.like(f"{DEMO_PREFIX}%"))).all() if habit.id is not None]
    demo_finance_run_ids = [
        run.id
        for run in session.exec(select(FinanceImportRun).where(FinanceImportRun.original_filename == DEMO_FINANCE_REVIEW_FILENAME)).all()
        if run.id is not None
    ]
    demo_job_ids = [job.id for job in session.exec(select(CleaningJob).where(CleaningJob.title.like(f"{DEMO_PREFIX}%"))).all() if job.id is not None]
    return {
        "time_blocks": _count(session, TimeBlock, (TimeBlock.source_type == DEMO_SOURCE) | (TimeBlock.title.like(f"{DEMO_PREFIX}%"))),
        "habits": len(demo_habit_ids),
        "habit_logs": _count(session, HabitLog, HabitLog.habit_id.in_(demo_habit_ids)) if demo_habit_ids else 0,
        "action_items": _count(session, ActionItem, (ActionItem.source_module == DEMO_SOURCE) | (ActionItem.title.like(f"{DEMO_PREFIX}%"))),
        "reminders": _count(session, Reminder, (Reminder.source_module == DEMO_SOURCE) | (Reminder.title.like(f"{DEMO_PREFIX}%"))),
        "meal_plans": len(demo_meal_plan_ids),
        "meal_plan_entries": _count(session, MealPlanEntry, MealPlanEntry.meal_plan_id.in_(demo_meal_plan_ids)) if demo_meal_plan_ids else 0,
        "grocery_lists": len(demo_grocery_ids),
        "grocery_list_items": _count(session, GroceryListItem, GroceryListItem.grocery_list_id.in_(demo_grocery_ids)) if demo_grocery_ids else 0,
        "finance_import_runs": len(demo_finance_run_ids),
        "finance_review_rows": _count(session, ImportedTransactionRaw, ImportedTransactionRaw.import_run_id.in_(demo_finance_run_ids)) if demo_finance_run_ids else 0,
        "running_workouts": _count(session, RunningWorkout, RunningWorkout.title == DEMO_WORKOUT_TITLE),
        "insights": _count(session, Insight, (Insight.source_module == DEMO_SOURCE) | (Insight.title.like(f"{DEMO_PREFIX}%"))),
        "cleaning_jobs": len(demo_job_ids),
        "cleaning_job_chunks": _count(session, CleaningJobChunk, CleaningJobChunk.cleaning_job_id.in_(demo_job_ids)) if demo_job_ids else 0,
    }


def seed_demo_day_of_life(session: Session, *, anchor: date | None = None) -> dict[str, int]:
    anchor_date = anchor or date.today()
    _seed_time_blocks(session, anchor_date)
    _seed_habits(session, anchor_date)
    _seed_actions(session, anchor_date)
    _seed_reminders(session, anchor_date)
    _seed_meals(session, anchor_date)
    seed_demo_finance_review_data(session)
    seed_demo_workout(session)
    _seed_insights(session, anchor_date)
    _seed_housework(session, anchor_date)
    session.commit()
    created = _demo_counts(session)
    record_audit_log(session, actor="user", module="core", action="seed_demo_day_of_life", object_type="demo_data", after={"created": created, "anchor": anchor_date})
    return created


def _delete_rows(session: Session, rows: list[Any]) -> int:
    for row in rows:
        session.delete(row)
    return len(rows)


def clear_demo_day_of_life(session: Session) -> dict[str, int]:
    deleted: dict[str, int] = {}

    demo_grocery_lists = list(session.exec(select(GroceryList).where(GroceryList.name.like(f"{DEMO_PREFIX}%"))).all())
    demo_grocery_ids = [grocery.id for grocery in demo_grocery_lists if grocery.id is not None]
    deleted["grocery_list_items"] = _delete_rows(
        session,
        list(session.exec(select(GroceryListItem).where(GroceryListItem.grocery_list_id.in_(demo_grocery_ids))).all()) if demo_grocery_ids else [],
    )
    deleted["grocery_lists"] = _delete_rows(session, demo_grocery_lists)

    demo_meal_plans = list(session.exec(select(MealPlan).where(MealPlan.name.like(f"{DEMO_PREFIX}%"))).all())
    demo_meal_plan_ids = [plan.id for plan in demo_meal_plans if plan.id is not None]
    deleted["meal_plan_entries"] = _delete_rows(
        session,
        list(session.exec(select(MealPlanEntry).where(MealPlanEntry.meal_plan_id.in_(demo_meal_plan_ids))).all()) if demo_meal_plan_ids else [],
    )
    deleted["meal_plans"] = _delete_rows(session, demo_meal_plans)

    demo_finance_runs = list(session.exec(select(FinanceImportRun).where(FinanceImportRun.original_filename == DEMO_FINANCE_REVIEW_FILENAME)).all())
    demo_finance_run_ids = [run.id for run in demo_finance_runs if run.id is not None]
    deleted["finance_review_rows"] = _delete_rows(
        session,
        list(session.exec(select(ImportedTransactionRaw).where(ImportedTransactionRaw.import_run_id.in_(demo_finance_run_ids))).all()) if demo_finance_run_ids else [],
    )
    deleted["finance_import_runs"] = _delete_rows(session, demo_finance_runs)

    demo_habits = list(session.exec(select(Habit).where(Habit.name.like(f"{DEMO_PREFIX}%"))).all())
    demo_habit_ids = [habit.id for habit in demo_habits if habit.id is not None]
    deleted["habit_logs"] = _delete_rows(
        session,
        list(session.exec(select(HabitLog).where(HabitLog.habit_id.in_(demo_habit_ids))).all()) if demo_habit_ids else [],
    )
    deleted["habits"] = _delete_rows(session, demo_habits)

    demo_jobs = list(session.exec(select(CleaningJob).where((CleaningJob.source == DEMO_SOURCE) | (CleaningJob.title.like(f"{DEMO_PREFIX}%")))).all())
    demo_job_ids = [job.id for job in demo_jobs if job.id is not None]
    deleted["cleaning_job_chunks"] = _delete_rows(
        session,
        list(session.exec(select(CleaningJobChunk).where(CleaningJobChunk.cleaning_job_id.in_(demo_job_ids))).all()) if demo_job_ids else [],
    )
    deleted["cleaning_jobs"] = _delete_rows(session, demo_jobs)

    deleted["time_blocks"] = _delete_rows(
        session,
        list(session.exec(select(TimeBlock).where((TimeBlock.source_type == DEMO_SOURCE) | (TimeBlock.title.like(f"{DEMO_PREFIX}%")))).all()),
    )
    deleted["action_items"] = _delete_rows(
        session,
        list(session.exec(select(ActionItem).where((ActionItem.source_module == DEMO_SOURCE) | (ActionItem.title.like(f"{DEMO_PREFIX}%")))).all()),
    )
    deleted["reminders"] = _delete_rows(
        session,
        list(session.exec(select(Reminder).where((Reminder.source_module == DEMO_SOURCE) | (Reminder.title.like(f"{DEMO_PREFIX}%")))).all()),
    )
    deleted["insights"] = _delete_rows(
        session,
        list(session.exec(select(Insight).where((Insight.source_module == DEMO_SOURCE) | (Insight.title.like(f"{DEMO_PREFIX}%")))).all()),
    )
    deleted["running_workouts"] = _delete_rows(session, list(session.exec(select(RunningWorkout).where(RunningWorkout.title == DEMO_WORKOUT_TITLE)).all()))

    session.commit()
    record_audit_log(session, actor="user", module="core", action="clear_demo_day_of_life", object_type="demo_data", before={"deleted": deleted})
    return deleted


def seed_demo_day_of_life_result(session: Session, *, anchor: date | None = None) -> DemoDataResult:
    created = seed_demo_day_of_life(session, anchor=anchor)
    return DemoDataResult(
        status="ok",
        created=created,
        message="Demo day-of-life loaded. Open Today to see a populated, fake routine across Planner, habits, reminders, meals, finance, fitness, insights, and housework.",
    )


def clear_demo_day_of_life_result(session: Session) -> DemoDataResult:
    deleted = clear_demo_day_of_life(session)
    return DemoDataResult(
        status="ok",
        deleted=deleted,
        message="Demo day-of-life data cleared. Real personal records were left alone.",
    )
