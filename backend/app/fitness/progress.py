from __future__ import annotations

from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

from sqlmodel import Session, select

from ..models import (
    AllTimePR,
    ExerciseMomentum,
    ExerciseHistoryPoint,
    FitnessSettings,
    HeadlineStats,
    LiftingExerciseTemplate,
    LiftingPlanPrescription,
    LiftingSetLog,
    LiftingWorkout,
    NextWorkoutPreview,
    PRRecord,
    PrescriptionDelta,
    WeeklyExerciseSummary,
    WorkoutExerciseRollup,
    WorkoutSummary,
    utc_now,
)
from ..scheduling.time_utils import week_start_for


def epley_e1rm(weight: float, reps: int) -> float:
    return weight * (1 + reps / 30) if reps > 0 else weight


def is_pr(log: LiftingSetLog, history: list[LiftingSetLog]) -> bool:
    if log.weight is None or log.reps is None or not log.completed:
        return False
    relevant = [
        h
        for h in history
        if h.id != log.id
        and h.exercise_name.lower() == log.exercise_name.lower()
        and h.reps == log.reps
        and h.weight is not None
        and h.completed
    ]
    return not relevant or (log.weight or 0) > max(h.weight or 0 for h in relevant)


def exercise_history(session: Session, exercise_name: str | None, weeks: int = 12) -> list[ExerciseHistoryPoint]:
    start = week_start_for(date.today()) - timedelta(days=7 * (max(1, weeks) - 1))
    logs, workouts = _completed_logs_with_workouts(session, start=start, exercise_name=exercise_name)
    points: list[ExerciseHistoryPoint] = []
    ordered_logs = sorted(logs, key=lambda item: (_workout_date(workouts, item), item.created_at, item.set_number))
    prior_logs: list[LiftingSetLog] = []
    for log in ordered_logs:
        workout = workouts.get(log.lifting_workout_id or 0)
        reps = log.reps
        weight = log.weight
        points.append(
            ExerciseHistoryPoint(
                log_id=log.id or 0,
                workout_id=log.lifting_workout_id,
                date=workout.planned_date if workout is not None else log.created_at.date(),
                exercise_name=log.exercise_name,
                set_number=log.set_number,
                weight=weight,
                reps=reps,
                e1rm=epley_e1rm(weight, reps) if weight is not None and reps is not None else None,
                rpe=log.perceived_effort,
                is_pr=is_pr(log, prior_logs),
            )
        )
        prior_logs.append(log)
    return points


def exercise_weekly_summary(session: Session, exercise_name: str | None, weeks: int = 12) -> list[WeeklyExerciseSummary]:
    weeks = max(1, weeks)
    start = week_start_for(date.today()) - timedelta(days=7 * (weeks - 1))
    week_starts = [start + timedelta(days=7 * index) for index in range(weeks)]
    points = exercise_history(session, exercise_name, weeks=weeks)
    grouped: dict[date, list[ExerciseHistoryPoint]] = defaultdict(list)
    for point in points:
        grouped[week_start_for(point.date)].append(point)
    summaries: list[WeeklyExerciseSummary] = []
    for week_start in week_starts:
        week_points = grouped.get(week_start, [])
        top_weight_point = _top_history_point_by_weight(week_points)
        top_e1rm_point = _top_history_point_by_e1rm(week_points)
        session_count = len({point.workout_id for point in week_points if point.workout_id is not None})
        summaries.append(
            WeeklyExerciseSummary(
                week_start=week_start,
                top_weight=top_weight_point.weight if top_weight_point is not None else None,
                top_reps=top_weight_point.reps if top_weight_point is not None else None,
                top_e1rm=top_e1rm_point.e1rm if top_e1rm_point is not None else None,
                tonnage=sum((point.weight or 0) * (point.reps or 0) for point in week_points),
                session_count=session_count,
                pr_count=sum(1 for point in week_points if point.is_pr),
            )
        )
    return summaries


def workout_summary(session: Session, workout_id: int) -> WorkoutSummary:
    workout = session.get(LiftingWorkout, workout_id)
    if workout is None:
        raise ValueError("Lifting workout not found.")
    current_logs = _completed_logs_for_workout(session, workout_id)
    current_logs.sort(key=lambda item: (item.created_at, item.set_number))
    completed_at = _completed_at(workout)
    oldest_log = min((log.created_at for log in current_logs), default=None)
    elapsed_seconds = int((completed_at - _as_utc(oldest_log)).total_seconds()) if oldest_log and completed_at else 0
    total_tonnage = _tonnage(current_logs)
    history = _prior_logs_for_workout(session, workout)
    per_exercise: list[WorkoutExerciseRollup] = []
    for exercise_name in _exercise_order(session, workout, current_logs):
        exercise_logs = [log for log in current_logs if _same_exercise(log.exercise_name, exercise_name)]
        top = _top_log_by_e1rm(exercise_logs)
        if top is None:
            continue
        flags = [_format_pr_flag(log) for log in exercise_logs if is_pr(log, history)]
        per_exercise.append(
            WorkoutExerciseRollup(
                exercise_name=exercise_name,
                top_weight=top.weight,
                top_reps=top.reps,
                weight_unit=top.weight_unit,
                e1rm=epley_e1rm(top.weight, top.reps) if top.weight is not None and top.reps is not None else None,
                rpe=top.perceived_effort,
                pr_flags=flags,
            )
        )
    top_sets = [
        {
            "exercise_name": rollup.exercise_name,
            "reps": rollup.top_reps,
            "weight": rollup.top_weight,
            "weight_unit": rollup.weight_unit,
        }
        for rollup in per_exercise[:2]
    ]
    pr_hits = [rollup.exercise_name for rollup in per_exercise if rollup.pr_flags][:3]
    prescription_deltas = _prescription_deltas(session, workout, current_logs)
    prior_workout = _same_focus_workout_last_week(session, workout)
    if prior_workout is None or prior_workout.id is None:
        tonnage_delta = 0.0
        e1rm_delta: dict[str, float | None] = {rollup.exercise_name: None for rollup in per_exercise}
    else:
        prior_logs = _completed_logs_for_workout(session, prior_workout.id)
        tonnage_delta = total_tonnage - _tonnage(prior_logs)
        prior_e1rm = _top_e1rm_by_exercise(prior_logs)
        e1rm_delta = {
            rollup.exercise_name: (rollup.e1rm - prior_e1rm[rollup.exercise_name]) if rollup.e1rm is not None and rollup.exercise_name in prior_e1rm else None
            for rollup in per_exercise
        }
    return WorkoutSummary(
        workout_id=workout.id or 0,
        title=workout.title,
        planned_date=workout.planned_date,
        completed_at=completed_at,
        total_tonnage=total_tonnage,
        total_volume=total_tonnage,
        elapsed_seconds=max(0, elapsed_seconds),
        set_count=len(current_logs),
        exercise_count=len({log.exercise_name.lower() for log in current_logs}),
        top_sets=top_sets,
        pr_hits=pr_hits,
        per_exercise=per_exercise,
        prescription_deltas=prescription_deltas,
        tonnage_vs_last_week=tonnage_delta,
        top_e1rm_vs_last_week=e1rm_delta,
    )


def recent_prs(session: Session, since: date) -> list[PRRecord]:
    logs, workouts = _completed_logs_with_workouts(session, start=None, exercise_name=None)
    ordered = sorted(logs, key=lambda item: (_workout_date(workouts, item), item.created_at, item.set_number))
    records: list[PRRecord] = []
    prior_logs: list[LiftingSetLog] = []
    for log in ordered:
        workout = workouts.get(log.lifting_workout_id or 0)
        workout_date = workout.planned_date if workout is not None else log.created_at.date()
        if workout_date >= since and is_pr(log, prior_logs):
            records.append(
                PRRecord(
                    log_id=log.id or 0,
                    workout_id=log.lifting_workout_id,
                    date=workout_date,
                    exercise_name=log.exercise_name,
                    set_number=log.set_number,
                    weight=log.weight,
                    reps=log.reps,
                    weight_unit=log.weight_unit,
                    e1rm=epley_e1rm(log.weight, log.reps) if log.weight is not None and log.reps is not None else None,
                )
            )
        prior_logs.append(log)
    return sorted(records, key=lambda item: (item.date, item.log_id), reverse=True)


def list_tracked_exercises(session: Session) -> list[str]:
    logs, workouts = _completed_logs_with_workouts(session, start=None, exercise_name=None)
    latest: dict[str, tuple[date, datetime, str]] = {}
    for log in logs:
        workout = workouts.get(log.lifting_workout_id or 0)
        workout_date = workout.planned_date if workout is not None else log.created_at.date()
        key = log.exercise_name.lower()
        current = latest.get(key)
        candidate = (workout_date, log.created_at, log.exercise_name)
        if current is None or candidate[:2] > current[:2]:
            latest[key] = candidate
    return [item[2] for item in sorted(latest.values(), key=lambda value: (value[0], value[1]), reverse=True)]


def total_weekly_tonnage(session: Session, weeks: int = 12) -> list[WeeklyExerciseSummary]:
    return exercise_weekly_summary(session, None, weeks=weeks)


def headline_stats(session: Session, weeks: int = 4) -> HeadlineStats:
    weeks = max(1, weeks)
    today = date.today()
    current_week = week_start_for(today)
    last_week = current_week - timedelta(days=7)
    window_start = current_week - timedelta(days=7 * (weeks - 1))
    prior_window_start = window_start - timedelta(days=7 * weeks)
    prior_window_end = window_start - timedelta(days=1)

    logs, workouts = _completed_logs_with_workouts(session, start=None, exercise_name=None)
    tonnage_by_week: dict[date, float] = defaultdict(float)
    sessions_by_week: dict[date, set[int]] = defaultdict(set)
    last_workout_date: date | None = None
    for log in logs:
        workout = workouts.get(log.lifting_workout_id or 0)
        workout_date = workout.planned_date if workout is not None else log.created_at.date()
        week_start = week_start_for(workout_date)
        tonnage_by_week[week_start] += (log.weight or 0) * (log.reps or 0)
        if log.lifting_workout_id is not None:
            sessions_by_week[week_start].add(log.lifting_workout_id)
        if last_workout_date is None or workout_date > last_workout_date:
            last_workout_date = workout_date

    tonnage_this_week = tonnage_by_week.get(current_week, 0)
    tonnage_last_week = tonnage_by_week.get(last_week, 0)
    tonnage_delta_pct = None
    if tonnage_last_week > 0:
        tonnage_delta_pct = ((tonnage_this_week - tonnage_last_week) / tonnage_last_week) * 100
    total_tonnage_this_window = sum(
        total for week, total in tonnage_by_week.items() if window_start <= week <= current_week
    )
    sessions_this_window = len(
        {
            workout_id
            for week, workout_ids in sessions_by_week.items()
            if window_start <= week <= current_week
            for workout_id in workout_ids
        }
    )

    prs = _all_pr_records(session)
    pr_count_this_window = sum(1 for record in prs if window_start <= record.date <= today)
    pr_count_prior_window = sum(1 for record in prs if prior_window_start <= record.date <= prior_window_end)

    weeks_with_sessions = {week for week, workout_ids in sessions_by_week.items() if workout_ids}
    training_streak_weeks = _current_week_streak(weeks_with_sessions, current_week)
    longest_streak_weeks = _longest_week_streak(weeks_with_sessions)
    days_since_last_workout = (today - last_workout_date).days if last_workout_date is not None else 0

    next_workout = session.exec(
        select(LiftingWorkout)
        .where(
            LiftingWorkout.planned_date >= today,
            LiftingWorkout.status.in_(["planned", "scheduled"]),
        )
        .order_by(LiftingWorkout.planned_date, LiftingWorkout.created_at)
    ).first()
    next_preview = (
        NextWorkoutPreview(
            title=next_workout.title,
            planned_date=next_workout.planned_date,
            focus=next_workout.focus,
        )
        if next_workout is not None
        else None
    )

    return HeadlineStats(
        tonnage_this_week=tonnage_this_week,
        tonnage_last_week=tonnage_last_week,
        tonnage_delta_pct=tonnage_delta_pct,
        pr_count_this_window=pr_count_this_window,
        pr_count_prior_window=pr_count_prior_window,
        training_streak_weeks=training_streak_weeks,
        longest_streak_weeks=longest_streak_weeks,
        most_improved_exercise=_most_improved_exercise(session, window_start, prior_window_start, prior_window_end),
        sessions_this_window=sessions_this_window,
        total_tonnage_this_window=total_tonnage_this_window,
        days_since_last_workout=max(0, days_since_last_workout),
        next_planned_workout=next_preview,
    )


def all_time_prs(session: Session, limit: int = 10) -> list[AllTimePR]:
    logs, workouts = _completed_logs_with_workouts(session, start=None, exercise_name=None)
    today = date.today()
    records: list[AllTimePR] = []
    for log in logs:
        if log.weight is None or log.reps is None or log.reps <= 0:
            continue
        workout = workouts.get(log.lifting_workout_id or 0)
        achieved_on = workout.planned_date if workout is not None else log.created_at.date()
        records.append(
            AllTimePR(
                exercise_name=log.exercise_name,
                weight=log.weight,
                reps=log.reps,
                e1rm=epley_e1rm(log.weight, log.reps),
                achieved_on=achieved_on,
                weeks_since=max(0, (today - achieved_on).days // 7),
            )
        )
    return sorted(records, key=lambda item: (item.e1rm, item.weight, item.reps), reverse=True)[: max(1, limit)]


def _completed_logs_with_workouts(
    session: Session,
    *,
    start: date | None,
    exercise_name: str | None,
) -> tuple[list[LiftingSetLog], dict[int, LiftingWorkout]]:
    workout_query = select(LiftingWorkout).where(LiftingWorkout.status == "completed")
    if start is not None:
        workout_query = workout_query.where(LiftingWorkout.planned_date >= start)
    workouts = {workout.id: workout for workout in session.exec(workout_query).all() if workout.id is not None}
    if not workouts:
        return [], {}
    logs = [
        log
        for log in session.exec(select(LiftingSetLog).where(LiftingSetLog.completed == True)).all()  # noqa: E712
        if log.lifting_workout_id in workouts and (exercise_name is None or _same_exercise(log.exercise_name, exercise_name))
    ]
    return logs, workouts


def _all_pr_records(session: Session) -> list[PRRecord]:
    logs, workouts = _completed_logs_with_workouts(session, start=None, exercise_name=None)
    ordered = sorted(logs, key=lambda item: (_workout_date(workouts, item), item.created_at, item.set_number))
    records: list[PRRecord] = []
    prior_logs: list[LiftingSetLog] = []
    for log in ordered:
        workout = workouts.get(log.lifting_workout_id or 0)
        workout_date = workout.planned_date if workout is not None else log.created_at.date()
        if is_pr(log, prior_logs):
            records.append(
                PRRecord(
                    log_id=log.id or 0,
                    workout_id=log.lifting_workout_id,
                    date=workout_date,
                    exercise_name=log.exercise_name,
                    set_number=log.set_number,
                    weight=log.weight,
                    reps=log.reps,
                    weight_unit=log.weight_unit,
                    e1rm=epley_e1rm(log.weight, log.reps) if log.weight is not None and log.reps is not None else None,
                )
            )
        prior_logs.append(log)
    return records


def _current_week_streak(weeks_with_sessions: set[date], current_week: date) -> int:
    count = 0
    cursor = current_week
    while cursor in weeks_with_sessions:
        count += 1
        cursor -= timedelta(days=7)
    return count


def _longest_week_streak(weeks_with_sessions: set[date]) -> int:
    if not weeks_with_sessions:
        return 0
    longest = 0
    current = 0
    previous: date | None = None
    for week in sorted(weeks_with_sessions):
        if previous is None or week == previous + timedelta(days=7):
            current += 1
        else:
            current = 1
        longest = max(longest, current)
        previous = week
    return longest


def _most_improved_exercise(
    session: Session,
    window_start: date,
    prior_window_start: date,
    prior_window_end: date,
) -> ExerciseMomentum | None:
    exercises = list_tracked_exercises(session)
    best: ExerciseMomentum | None = None
    for exercise_name in exercises:
        current_points = exercise_history(session, exercise_name, weeks=52)
        current_e1rms = [
            point.e1rm
            for point in current_points
            if point.e1rm is not None and point.date >= window_start
        ]
        prior_e1rms = [
            point.e1rm
            for point in current_points
            if point.e1rm is not None and prior_window_start <= point.date <= prior_window_end
        ]
        if not current_e1rms or not prior_e1rms:
            continue
        current_best = max(current_e1rms)
        prior_best = max(prior_e1rms)
        if prior_best <= 0:
            continue
        delta = current_best - prior_best
        delta_pct = (delta / prior_best) * 100
        if delta <= 0:
            continue
        candidate = ExerciseMomentum(
            exercise_name=exercise_name,
            e1rm_delta_lbs=delta,
            e1rm_delta_pct=delta_pct,
            current_e1rm=current_best,
        )
        if best is None or candidate.e1rm_delta_pct > best.e1rm_delta_pct:
            best = candidate
    return best


def _completed_logs_for_workout(session: Session, workout_id: int) -> list[LiftingSetLog]:
    return list(
        session.exec(
            select(LiftingSetLog)
            .where(LiftingSetLog.lifting_workout_id == workout_id, LiftingSetLog.completed == True)  # noqa: E712
            .order_by(LiftingSetLog.created_at, LiftingSetLog.set_number)
        ).all()
    )


def _prior_logs_for_workout(session: Session, workout: LiftingWorkout) -> list[LiftingSetLog]:
    if workout.id is None:
        return []
    workouts = {
        candidate.id: candidate
        for candidate in session.exec(select(LiftingWorkout).where(LiftingWorkout.status == "completed")).all()
        if candidate.id is not None and candidate.id != workout.id
    }
    logs = [
        log
        for log in session.exec(select(LiftingSetLog).where(LiftingSetLog.completed == True)).all()  # noqa: E712
        if log.lifting_workout_id in workouts
    ]
    return [
        log
        for log in logs
        if (_workout_date(workouts, log), log.created_at, log.id or 0) < (workout.planned_date, workout.created_at, workout.id or 0)
    ]


def _workout_date(workouts: dict[int, LiftingWorkout], log: LiftingSetLog) -> date:
    workout = workouts.get(log.lifting_workout_id or 0)
    return workout.planned_date if workout is not None else log.created_at.date()


def _same_exercise(value: str, query: str) -> bool:
    return value.strip().lower() == query.strip().lower()


def _top_history_point_by_weight(points: list[ExerciseHistoryPoint]) -> ExerciseHistoryPoint | None:
    valid = [point for point in points if point.weight is not None]
    if not valid:
        return None
    return sorted(valid, key=lambda item: (item.weight or 0, item.reps or 0, item.e1rm or 0), reverse=True)[0]


def _top_history_point_by_e1rm(points: list[ExerciseHistoryPoint]) -> ExerciseHistoryPoint | None:
    valid = [point for point in points if point.weight is not None]
    if not valid:
        return None
    return sorted(valid, key=lambda item: (item.e1rm or 0, item.weight or 0, item.reps or 0), reverse=True)[0]


def _top_log_by_e1rm(logs: list[LiftingSetLog]) -> LiftingSetLog | None:
    valid = [log for log in logs if log.weight is not None and log.reps is not None]
    if not valid:
        return None
    return sorted(valid, key=lambda item: (epley_e1rm(item.weight or 0, item.reps or 0), item.weight or 0, item.reps or 0), reverse=True)[0]


def _tonnage(logs: list[LiftingSetLog]) -> float:
    return sum((log.weight or 0) * (log.reps or 0) for log in logs if log.completed)


def _exercise_order(session: Session, workout: LiftingWorkout, logs: list[LiftingSetLog]) -> list[str]:
    names: list[str] = []
    if workout.workout_template_id is not None:
        for exercise in session.exec(
            select(LiftingExerciseTemplate)
            .where(LiftingExerciseTemplate.workout_template_id == workout.workout_template_id)
            .order_by(LiftingExerciseTemplate.sequence_order)
        ).all():
            if any(_same_exercise(log.exercise_name, exercise.exercise_name) for log in logs):
                names.append(exercise.exercise_name)
    for log in logs:
        if not any(_same_exercise(log.exercise_name, name) for name in names):
            names.append(log.exercise_name)
    return names


def _format_pr_flag(log: LiftingSetLog) -> str:
    if log.weight is None or log.reps is None:
        return log.exercise_name
    return f"{log.weight:g}x{log.reps}"


def _prescription_deltas(session: Session, workout: LiftingWorkout, logs: list[LiftingSetLog]) -> list[PrescriptionDelta]:
    template_exercises = _exercise_templates_by_name(session, workout)
    prescribed_by_exercise_id = _prescribed_weights_for_workout(session, workout, list(template_exercises.values()))
    deltas: list[PrescriptionDelta] = []
    for log in logs:
        exercise = template_exercises.get(log.exercise_name.lower())
        prescribed_weight = None
        if exercise is not None and exercise.id is not None:
            prescribed_weight = prescribed_by_exercise_id.get(exercise.id, exercise.default_weight)
        if prescribed_weight is None or log.weight is None:
            continue
        delta_lbs = log.weight - prescribed_weight
        delta_pct = (delta_lbs / prescribed_weight) * 100 if prescribed_weight else None
        deltas.append(
            PrescriptionDelta(
                exercise_name=log.exercise_name,
                set_number=log.set_number,
                actual_weight=log.weight,
                prescribed_weight=prescribed_weight,
                delta_lbs=delta_lbs,
                delta_pct=delta_pct,
            )
        )
    return deltas


def _exercise_templates_by_name(session: Session, workout: LiftingWorkout) -> dict[str, LiftingExerciseTemplate]:
    if workout.workout_template_id is None:
        return {}
    return {
        exercise.exercise_name.lower(): exercise
        for exercise in session.exec(
            select(LiftingExerciseTemplate).where(LiftingExerciseTemplate.workout_template_id == workout.workout_template_id)
        ).all()
    }


def _prescribed_weights_for_workout(
    session: Session,
    workout: LiftingWorkout,
    exercises: list[LiftingExerciseTemplate],
) -> dict[int, float]:
    exercise_ids = [exercise.id for exercise in exercises if exercise.id is not None]
    if not exercise_ids:
        return {}
    program_week = _program_week_for_workout(session, workout)
    if program_week is None:
        return {}
    prescriptions = list(
        session.exec(
            select(LiftingPlanPrescription).where(LiftingPlanPrescription.exercise_template_id.in_(exercise_ids))
        ).all()
    )
    prescribed: dict[int, float] = {}
    for prescription in prescriptions:
        if prescription.exercise_template_id is None:
            continue
        loads = {int(week): weight for week, weight in prescription.week_loads_json.items() if str(week).isdigit()}
        if not loads:
            continue
        target_week = min(program_week, max(loads))
        weight = loads.get(target_week)
        if weight is not None:
            prescribed[prescription.exercise_template_id] = weight
    return prescribed


def _program_week_for_workout(session: Session, workout: LiftingWorkout) -> int | None:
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


def _same_focus_workout_last_week(session: Session, workout: LiftingWorkout) -> LiftingWorkout | None:
    previous_start = week_start_for(workout.planned_date) - timedelta(days=7)
    previous_end = previous_start + timedelta(days=6)
    query = (
        select(LiftingWorkout)
        .where(
            LiftingWorkout.id != workout.id,
            LiftingWorkout.status == "completed",
            LiftingWorkout.focus == workout.focus,
            LiftingWorkout.planned_date >= previous_start,
            LiftingWorkout.planned_date <= previous_end,
        )
        .order_by(LiftingWorkout.planned_date.desc(), LiftingWorkout.updated_at.desc())
    )
    if workout.workout_template_id is not None:
        template_match = session.exec(query.where(LiftingWorkout.workout_template_id == workout.workout_template_id)).first()
        if template_match is not None:
            return template_match
    return session.exec(query).first()


def _top_e1rm_by_exercise(logs: list[LiftingSetLog]) -> dict[str, float]:
    result: dict[str, float] = {}
    for log in logs:
        if log.weight is None or log.reps is None:
            continue
        value = epley_e1rm(log.weight, log.reps)
        result[log.exercise_name] = max(result.get(log.exercise_name, 0), value)
    return result


def _completed_at(workout: LiftingWorkout) -> datetime | None:
    value = workout.updated_at if workout.status == "completed" else None
    return _as_utc(value) if value is not None else None


def _as_utc(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)
