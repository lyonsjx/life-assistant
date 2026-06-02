from __future__ import annotations

from datetime import date, datetime, timedelta, timezone

from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine

from app.fitness.progress import all_time_prs, epley_e1rm, exercise_weekly_summary, headline_stats, is_pr, workout_summary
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


def test_headline_stats_streak_counts_consecutive_weeks_with_sessions() -> None:
    with session_factory() as session:
        template = create_template(session)
        current_week = week_start_for(date.today())
        for offset in [0, 1, 2]:
            workout = create_workout(session, template=template, planned_date=current_week - timedelta(days=7 * offset))
            add_set(session, workout=workout, reps=5, weight=200 + offset, set_number=1)
        older = create_workout(session, template=template, planned_date=current_week - timedelta(days=28))
        add_set(session, workout=older, reps=5, weight=180, set_number=1)

        stats = headline_stats(session, weeks=4)

        assert stats.training_streak_weeks == 3
        assert stats.longest_streak_weeks == 3
        assert stats.sessions_this_window == 3
        assert stats.tonnage_this_week == 1000


def test_headline_stats_most_improved_picks_highest_e1rm_pct() -> None:
    with session_factory() as session:
        template = create_template(session)
        current_week = week_start_for(date.today())
        prior_week = current_week - timedelta(days=28)
        prior = create_workout(session, template=template, planned_date=prior_week)
        current = create_workout(session, template=template, planned_date=current_week)
        add_set(session, workout=prior, exercise_name="Bench Press", reps=5, weight=200, set_number=1)
        add_set(session, workout=current, exercise_name="Bench Press", reps=5, weight=220, set_number=1)
        add_set(session, workout=prior, exercise_name="Deadlift", reps=5, weight=300, set_number=2)
        add_set(session, workout=current, exercise_name="Deadlift", reps=5, weight=360, set_number=2)

        stats = headline_stats(session, weeks=4)

        assert stats.most_improved_exercise is not None
        assert stats.most_improved_exercise.exercise_name == "Deadlift"
        assert round(stats.most_improved_exercise.e1rm_delta_pct, 1) == 20.0


def test_all_time_prs_returns_top_n_by_e1rm() -> None:
    with session_factory() as session:
        template = create_template(session)
        workout = create_workout(session, template=template, planned_date=date.today())
        add_set(session, workout=workout, exercise_name="Bench Press", reps=5, weight=225, set_number=1)
        add_set(session, workout=workout, exercise_name="Deadlift", reps=3, weight=405, set_number=2)
        add_set(session, workout=workout, exercise_name="Back Squat", reps=1, weight=315, set_number=3)

        prs = all_time_prs(session, limit=2)

        assert [record.exercise_name for record in prs] == ["Deadlift", "Back Squat"]
        assert prs[0].e1rm > prs[1].e1rm
