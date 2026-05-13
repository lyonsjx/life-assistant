from __future__ import annotations

from sqlmodel import Session, select

from ..models import FitnessSettings, LiftingExerciseTemplate, LiftingWorkoutTemplate


DEFAULT_TEMPLATES = {
    "Lower A / Squat": ("lower", ["Back Squat", "Romanian Deadlift", "Split Squat or Lunge", "Calf Raise", "Core"]),
    "Upper A": ("upper", ["Bench Press or Dumbbell Bench", "Row", "Overhead Press", "Pulldown or Pull-up", "Arms/accessory"]),
    "Lower B / Deadlift": ("lower", ["Deadlift", "Front Squat or Leg Press", "Hamstring Curl", "Carry", "Core"]),
    "Upper B": ("upper", ["Incline Press", "Row variation", "Lateral Raise", "Pulldown or Pull-up", "Arms/accessory"]),
}


def seed_default_fitness_data(session: Session) -> None:
    if session.exec(select(FitnessSettings)).first() is None:
        session.add(FitnessSettings())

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
                        sequence_order=index,
                    )
                )
    session.commit()

