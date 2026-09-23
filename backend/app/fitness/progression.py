from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from datetime import date

from sqlmodel import Session, select

from ..models import FitnessSettings, LiftingExerciseTemplate, LiftingPlanPrescription, LiftingSetLog, LiftingWorkout
from .log_integrity import canonical_lifting_set_logs


@dataclass(frozen=True)
class ProgressionSuggestion:
    exercise_template_id: int
    exercise_name: str
    suggested_weight: float | None
    baseline_weight: float | None
    previous_weight: float | None
    increment_lbs: float | None
    source: str
    decision: str
    reason: str


def program_week_for_workout(session: Session, workout: LiftingWorkout) -> int | None:
    settings = session.exec(select(FitnessSettings).order_by(FitnessSettings.created_at.desc())).first()
    anchor = settings.program_anchor_date if settings is not None else None
    if anchor is None:
        if workout.workout_template_id is None:
            return None
        first_completed = session.exec(
            select(LiftingWorkout)
            .where(
                LiftingWorkout.workout_template_id == workout.workout_template_id,
                LiftingWorkout.status == "completed",
            )
            .order_by(LiftingWorkout.planned_date)
        ).first()
        anchor = first_completed.planned_date if first_completed is not None else workout.planned_date
    return max(1, (workout.planned_date - anchor).days // 7 + 1)


def progression_for_workout(
    session: Session,
    workout: LiftingWorkout,
) -> tuple[dict[int, float], int | None, list[str], dict[int, ProgressionSuggestion]]:
    if workout.workout_template_id is None:
        return {}, None, [], {}
    exercises = list(
        session.exec(
            select(LiftingExerciseTemplate)
            .where(LiftingExerciseTemplate.workout_template_id == workout.workout_template_id)
            .order_by(LiftingExerciseTemplate.sequence_order)
        ).all()
    )
    exercise_ids = [exercise.id for exercise in exercises if exercise.id is not None]
    if not exercise_ids:
        return {}, None, [], {}

    program_week = program_week_for_workout(session, workout)
    plan_weights, warnings = plan_prescribed_weights(
        session,
        exercise_ids=exercise_ids,
        program_week=program_week,
    )

    weights: dict[int, float] = {}
    suggestions: dict[int, ProgressionSuggestion] = {}
    for exercise in exercises:
        if exercise.id is None:
            continue
        baseline = plan_weights.get(exercise.id, exercise.default_weight)
        suggestion = suggest_weight_for_exercise(session, workout, exercise, baseline)
        suggestions[exercise.id] = suggestion
        if suggestion.suggested_weight is not None:
            weights[exercise.id] = suggestion.suggested_weight
        elif baseline is not None:
            weights[exercise.id] = baseline
    return weights, program_week, warnings, suggestions


def plan_prescribed_weights(
    session: Session,
    *,
    exercise_ids: list[int],
    program_week: int | None,
) -> tuple[dict[int, float], list[str]]:
    if program_week is None or not exercise_ids:
        return {}, []
    prescriptions = list(
        session.exec(
            select(LiftingPlanPrescription).where(LiftingPlanPrescription.exercise_template_id.in_(exercise_ids))
        ).all()
    )
    prescribed: dict[int, float] = {}
    warnings: list[str] = []
    for prescription in prescriptions:
        if prescription.exercise_template_id is None:
            continue
        loads = {int(week): weight for week, weight in prescription.week_loads_json.items() if str(week).isdigit()}
        if not loads:
            continue
        target_week = program_week
        max_week = max(loads)
        if target_week > max_week:
            target_week = max_week
            warnings.append(f"Beyond program week {max_week} — using W{max_week} weights for {prescription.lift_name}.")
        weight = loads.get(target_week)
        if weight is not None:
            prescribed[prescription.exercise_template_id] = weight
    return prescribed, warnings


def suggest_weight_for_exercise(
    session: Session,
    workout: LiftingWorkout,
    exercise: LiftingExerciseTemplate,
    baseline_weight: float | None,
) -> ProgressionSuggestion:
    exercise_id = exercise.id or 0
    if baseline_weight is None:
        return ProgressionSuggestion(
            exercise_template_id=exercise_id,
            exercise_name=exercise.exercise_name,
            suggested_weight=None,
            baseline_weight=None,
            previous_weight=None,
            increment_lbs=None,
            source="none",
            decision="no_weight",
            reason="No default or plan weight exists for this exercise.",
        )

    recent_logs = most_recent_completed_logs_for_exercise(session, workout, exercise.exercise_name)
    if not recent_logs:
        source = "plan" if exercise.default_weight != baseline_weight else "default"
        increment = increment_for_exercise(exercise, baseline_weight)
        return ProgressionSuggestion(
            exercise_template_id=exercise_id,
            exercise_name=exercise.exercise_name,
            suggested_weight=baseline_weight,
            baseline_weight=baseline_weight,
            previous_weight=None,
            increment_lbs=increment,
            source=source,
            decision="baseline",
            reason="No prior completed sets for this exercise; using the plan/default weight.",
        )

    increment = increment_for_exercise(exercise, baseline_weight)
    weighted_logs = [log for log in recent_logs if log.weight is not None]
    if not weighted_logs:
        return ProgressionSuggestion(
            exercise_template_id=exercise_id,
            exercise_name=exercise.exercise_name,
            suggested_weight=baseline_weight,
            baseline_weight=baseline_weight,
            previous_weight=None,
            increment_lbs=increment,
            source="baseline",
            decision="no_weight_history",
            reason="Prior sets exist, but none have weights; using the plan/default weight.",
        )

    previous_weight = representative_working_weight(weighted_logs)
    target_sets = max(1, exercise.default_sets or len(recent_logs))
    target_reps = max(1, exercise.default_reps or representative_reps(recent_logs) or 1)
    target_reps_total = target_sets * target_reps
    relevant_logs = [log for log in recent_logs if log.weight is not None and log.reps is not None]
    reps_at_working_weight = sum((log.reps or 0) for log in relevant_logs if (log.weight or 0) >= previous_weight - 0.01)
    sets_at_target = sum(1 for log in relevant_logs if (log.weight or 0) >= previous_weight - 0.01 and (log.reps or 0) >= target_reps)
    completion_ratio = reps_at_working_weight / target_reps_total if target_reps_total else 1

    if sets_at_target >= target_sets:
        next_weight = round_weight(previous_weight + increment, increment)
        decision = "increase"
        reason = f"Completed {target_sets}x{target_reps} at {previous_weight:g} lb last time."
    elif completion_ratio < 0.75:
        next_weight = round_weight(max(0, previous_weight - increment), increment)
        decision = "decrease"
        reason = f"Last session reached {round(completion_ratio * 100)}% of target volume; backing off one increment."
    else:
        next_weight = round_weight(previous_weight, increment)
        decision = "hold"
        reason = f"Last session was close but not complete; holding {previous_weight:g} lb."

    return ProgressionSuggestion(
        exercise_template_id=exercise_id,
        exercise_name=exercise.exercise_name,
        suggested_weight=next_weight,
        baseline_weight=baseline_weight,
        previous_weight=previous_weight,
        increment_lbs=increment,
        source="auto_progression",
        decision=decision,
        reason=reason,
    )


def most_recent_completed_logs_for_exercise(
    session: Session,
    workout: LiftingWorkout,
    exercise_name: str,
) -> list[LiftingSetLog]:
    cutoff = workout.planned_date
    workout_ids_by_date: dict[date, list[int]] = {}
    for prior in session.exec(
        select(LiftingWorkout)
        .where(
            LiftingWorkout.status == "completed",
            LiftingWorkout.planned_date < cutoff,
        )
        .order_by(LiftingWorkout.planned_date.desc(), LiftingWorkout.updated_at.desc(), LiftingWorkout.created_at.desc())
    ).all():
        if prior.id is None:
            continue
        workout_ids_by_date.setdefault(prior.planned_date, []).append(prior.id)
    for workout_date in sorted(workout_ids_by_date, reverse=True):
        ids = workout_ids_by_date[workout_date]
        logs = [
            log
            for log in session.exec(
                select(LiftingSetLog)
                .where(
                    LiftingSetLog.lifting_workout_id.in_(ids),
                    LiftingSetLog.completed == True,  # noqa: E712
                )
                .order_by(LiftingSetLog.set_number)
            ).all()
            if log.exercise_name.lower() == exercise_name.lower()
        ]
        if logs:
            return canonical_lifting_set_logs(logs)
    return []


def representative_working_weight(logs: list[LiftingSetLog]) -> float:
    weights = [round(log.weight or 0, 2) for log in logs if log.weight is not None]
    if not weights:
        return 0
    counts = Counter(weights)
    return max(counts, key=lambda weight: (counts[weight], weight))


def representative_reps(logs: list[LiftingSetLog]) -> int | None:
    reps = [log.reps for log in logs if log.reps is not None]
    if not reps:
        return None
    counts = Counter(reps)
    return max(counts, key=lambda value: (counts[value], value))


def increment_for_exercise(exercise: LiftingExerciseTemplate, baseline_weight: float) -> float:
    name = exercise.exercise_name.lower()
    category = exercise.category.lower()
    if any(term in name for term in ["squat", "deadlift", "leg press"]) or "lower" in category:
        return 5.0
    if any(term in name for term in ["bench", "press", "overhead", "row", "pull-up", "pulldown"]):
        return 2.5
    return 5.0 if baseline_weight >= 100 else 2.5


def round_weight(weight: float, increment: float) -> float:
    if increment <= 0:
        return round(weight, 1)
    rounded = round(weight / increment) * increment
    return round(rounded, 1)
