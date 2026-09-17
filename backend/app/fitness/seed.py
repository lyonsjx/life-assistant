from __future__ import annotations

from datetime import date, timedelta

from sqlmodel import Session, select

from ..models import FitnessSettings, LiftingExerciseTemplate, LiftingWorkoutTemplate, RunningWorkout, utc_now


DEFAULT_TEMPLATES = {
    "Lower A / Squat": ("lower", ["Back Squat", "Romanian Deadlift", "Split Squat or Lunge", "Calf Raise", "Core"]),
    "Upper A": ("upper", ["Bench Press or Dumbbell Bench", "Row", "Overhead Press", "Pulldown or Pull-up", "Arms/accessory"]),
    "Lower B / Deadlift": ("lower", ["Deadlift", "Front Squat or Leg Press", "Hamstring Curl", "Carry", "Core"]),
    "Upper B": ("upper", ["Incline Press", "Row variation", "Lateral Raise", "Pulldown or Pull-up", "Arms/accessory"]),
}
DEFAULT_TEMPLATE_NAMES = set(DEFAULT_TEMPLATES)


def default_rest_seconds_for_seed_exercise(name: str, category: str) -> int:
    lowered = name.lower()
    normalized_category = category.lower()
    if "carry" in lowered or normalized_category == "conditioning":
        return 60
    if normalized_category in {"squat", "hinge", "push", "pull", "compound"} or any(term in lowered for term in ["squat", "deadlift", "bench", "press", "row", "pull-up", "pulldown"]):
        return 180
    return 90


def seed_fitness_settings(session: Session) -> None:
    """Create only the harmless fitness settings row for a new installation.

    Workout templates must come from the user's import or explicit creation,
    not a generic 3x8 fallback plan.
    """
    if session.exec(select(FitnessSettings)).first() is None:
        session.add(FitnessSettings())
        session.commit()


def seed_default_fitness_data(session: Session) -> None:
    seed_fitness_settings(session)

    if session.exec(select(LiftingWorkoutTemplate)).first() is not None:
        session.commit()
        return

    for template_name, (focus, exercises) in DEFAULT_TEMPLATES.items():
        template = session.exec(select(LiftingWorkoutTemplate).where(LiftingWorkoutTemplate.name == template_name)).first()
        if template is None:
            template = LiftingWorkoutTemplate(name=template_name, focus=focus, active=True)
            session.add(template)
            session.flush()
        existing_exercises = list(session.exec(select(LiftingExerciseTemplate).where(LiftingExerciseTemplate.workout_template_id == template.id)).all())
        if not existing_exercises and template.id is not None:
            for index, exercise in enumerate(exercises, start=1):
                category = "squat" if "squat" in exercise.lower() else "hinge" if "deadlift" in exercise.lower() or "romanian" in exercise.lower() else "push" if "press" in exercise.lower() or "bench" in exercise.lower() else "pull" if "row" in exercise.lower() or "pulldown" in exercise.lower() else "core" if "core" in exercise.lower() else "accessory"
                session.add(
                    LiftingExerciseTemplate(
                        workout_template_id=template.id,
                        exercise_name=exercise,
                        category=category,
                        default_sets=3,
                        default_reps=8,
                        default_weight_unit="lb",
                        default_rest_seconds=default_rest_seconds_for_seed_exercise(exercise, category),
                        sequence_order=index,
                    )
                )
    session.commit()


DEMO_WORKOUT_TITLE = "[Demo] Mobile check easy run"


def seed_demo_workout(session: Session) -> RunningWorkout:
    target_date = date.today() + timedelta(days=1)
    existing = session.exec(select(RunningWorkout).where(RunningWorkout.title == DEMO_WORKOUT_TITLE)).first()
    if existing is not None:
        if existing.planned_date < date.today():
            existing.planned_date = target_date
            existing.updated_at = utc_now()
            session.add(existing)
            session.commit()
            session.refresh(existing)
        return existing

    workout = RunningWorkout(
        title=DEMO_WORKOUT_TITLE,
        workout_type="easy",
        planned_date=target_date,
        planned_distance=3,
        planned_distance_unit="mi",
        planned_duration_minutes=35,
        planned_intensity="easy",
        status="planned",
        notes="Demo planned workout for mobile QA. Safe to edit or delete.",
    )
    session.add(workout)
    session.commit()
    session.refresh(workout)
    return workout
