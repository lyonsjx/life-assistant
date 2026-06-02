from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from app.fitness.progress import epley_e1rm, exercise_weekly_summary, is_pr, workout_summary
from app.models import LiftingExerciseTemplate, LiftingSetLog, LiftingWorkout, LiftingWorkoutTemplate
from app.scheduling.time_utils import week_start_for


def session_factory() -> Session:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    return Session(engine)


def create_template(session: Session, *, name: str = "Upper A", focus: str = "upper", default_weight: float = 225) -> LiftingWorkoutTemplate:
    template = LiftingWorkoutTemplate(name=name, focus=focus)
    session.add(template)
    session.commit()
    session.refresh(template)
    exercise = LiftingExerciseTemplate(
        workout_template_id=template.id or 0,
        exercise_name="Bench Press",
        category="compound",
        default_sets=3,
        default_reps=5,
        default_weight=default_weight,
        default_weight_unit="lb",
        sequence_order=1,
    )
    session.add(exercise)
    session.commit()
    return template


def create_workout(
    session: Session,
    *,
    template: LiftingWorkoutTemplate,
    planned_date: date,
    title: str = "Upper A",
    focus: str = "upper",
) -> LiftingWorkout:
    workout = LiftingWorkout(
        workout_template_id=template.id,
        title=title,
        planned_date=planned_date,
        planned_duration_minutes=60,
        focus=focus,
        status="completed",
        updated_at=datetime(2026, 6, 1, 18, 0, tzinfo=timezone.utc),
    )
    session.add(workout)
    session.commit()
    session.refresh(workout)
    return workout


def add_set(
    session: Session,
    *,
    workout: LiftingWorkout,
    exercise_name: str = "Bench Press",
    set_number: int = 1,
    reps: int = 5,
    weight: float = 225,
    created_at: datetime | None = None,
) -> LiftingSetLog:
    log = LiftingSetLog(
        lifting_workout_id=workout.id,
        exercise_name=exercise_name,
        set_number=set_number,
        reps=reps,
        weight=weight,
        weight_unit="lb",
        perceived_effort=8,
        completed=True,
        created_at=created_at or datetime(2026, 6, 1, 17, 0, tzinfo=timezone.utc),
    )
    session.add(log)
    session.commit()
    session.refresh(log)
    return log


def test_epley_e1rm_matches_expected_values() -> None:
    assert epley_e1rm(300, 5) == 350
    assert epley_e1rm(225, 0) == 225


def test_is_pr_true_when_beats_best_at_same_reps() -> None:
    with session_factory() as session:
        template = create_template(session)
        workout = create_workout(session, template=template, planned_date=date.today())
        old = add_set(session, workout=workout, reps=5, weight=220, set_number=1)
        new = add_set(session, workout=workout, reps=5, weight=225, set_number=2)

        assert is_pr(new, [old]) is True


def test_is_pr_false_when_tied_or_below() -> None:
    with session_factory() as session:
        template = create_template(session)
        workout = create_workout(session, template=template, planned_date=date.today())
        old = add_set(session, workout=workout, reps=5, weight=225, set_number=1)
        tied = add_set(session, workout=workout, reps=5, weight=225, set_number=2)
        below = add_set(session, workout=workout, reps=5, weight=220, set_number=3)

        assert is_pr(tied, [old]) is False
        assert is_pr(below, [old]) is False


def test_weekly_summary_aggregates_tonnage_and_pr_count() -> None:
    with session_factory() as session:
        template = create_template(session)
        current_week = week_start_for(date.today())
        prior = create_workout(session, template=template, planned_date=current_week - timedelta(days=7))
        current = create_workout(session, template=template, planned_date=current_week)
        add_set(session, workout=prior, reps=5, weight=100, set_number=1)
        add_set(session, workout=current, reps=5, weight=105, set_number=1)
        add_set(session, workout=current, reps=8, weight=90, set_number=2)

        weekly = exercise_weekly_summary(session, "Bench Press", weeks=2)
        current_summary = weekly[-1]

        assert current_summary.tonnage == 1245
        assert current_summary.session_count == 1
        assert current_summary.top_weight == 105
        assert current_summary.pr_count == 2


def test_workout_summary_computes_prescription_delta_in_lbs_and_pct() -> None:
    with session_factory() as session:
        template = create_template(session, default_weight=225)
        workout = create_workout(session, template=template, planned_date=date.today())
        add_set(session, workout=workout, reps=5, weight=215, set_number=1)

        summary = workout_summary(session, workout.id or 0)

        assert summary.tonnage_vs_last_week == 0
        assert len(summary.prescription_deltas) == 1
        delta = summary.prescription_deltas[0]
        assert delta.delta_lbs == -10
        assert round(delta.delta_pct or 0, 2) == -4.44


def test_workout_summary_compares_vs_one_week_ago() -> None:
    with session_factory() as session:
        template = create_template(session)
        current_week = week_start_for(date.today())
        prior = create_workout(session, template=template, planned_date=current_week - timedelta(days=7))
        current = create_workout(session, template=template, planned_date=current_week)
        add_set(session, workout=prior, reps=5, weight=100, set_number=1)
        add_set(session, workout=current, reps=5, weight=110, set_number=1)

        summary = workout_summary(session, current.id or 0)

        assert summary.total_tonnage == 550
        assert summary.tonnage_vs_last_week == 50
        assert round(summary.top_e1rm_vs_last_week["Bench Press"], 2) == 11.67
