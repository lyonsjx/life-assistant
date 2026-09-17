from __future__ import annotations

from datetime import date, time, timedelta
from pathlib import Path

from fastapi.testclient import TestClient
from openpyxl import Workbook
from sqlalchemy.pool import StaticPool
from sqlmodel import Session, SQLModel, create_engine, select

from app.database import get_session
from app.fitness.scheduling_hooks import create_lifting_schedule_request
from app.fitness.plan_import import extract_weekday, import_parsed_plan, parse_workout_plan_csv, parse_workout_plan_xlsx, preview_import_summary
from app.fitness.seed import DEFAULT_TEMPLATE_NAMES, seed_default_fitness_data
from app.main import app, seed_default_schedule_data
from app.models import LiftingExerciseTemplate, LiftingPlanPrescription, LiftingSetLog, LiftingWorkout, LiftingWorkoutTemplate, Routine, ScheduleRequest, TimeBlock
from app.scheduling.planner_engine import process_pending_requests
from app.scheduling.time_utils import week_start_for


REFERENCE_XLSX = Path(__file__).resolve().parents[1] / "scripts" / "powerlifting_v2.0.xlsx"


def session_for_import() -> Session:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    session = Session(engine)
    seed_default_schedule_data(session)
    return session


def test_parser_produces_reference_templates_and_history() -> None:
    parsed = parse_workout_plan_xlsx(REFERENCE_XLSX)

    assert len(parsed.templates) == 4
    assert [template.weekday for template in parsed.templates] == [0, 1, 3, 4]
    assert len(parsed.historical_sets) == 994
    assert len(parsed.prescriptions) == 2
    squat = next(prescription for prescription in parsed.prescriptions if prescription.lift_name.startswith("Back Squat"))
    assert squat.week_loads[1] == 250
    assert squat.week_loads[4] == 225
    assert squat.week_loads[8] == 262.5


def test_dry_run_summary_matches_reference_shape() -> None:
    parsed = parse_workout_plan_xlsx(REFERENCE_XLSX)
    summary = preview_import_summary(parsed)

    assert summary.templates_created == 4
    assert summary.exercises_created == 27
    assert summary.workouts_imported == 57
    assert summary.sets_imported == 954
    assert summary.sets_skipped_duplicate == 40
    assert summary.prescriptions_created == 2


def test_import_is_idempotent_for_templates_exercises_workouts_and_sets() -> None:
    parsed = parse_workout_plan_xlsx(REFERENCE_XLSX)
    with session_for_import() as session:
        first = import_parsed_plan(session, parsed)
        second = import_parsed_plan(session, parsed)

        assert first.templates_created == 4
        assert first.exercises_created == 27
        assert first.workouts_imported == 57
        assert first.sets_imported == 954
        assert first.prescriptions_created == 2
        assert first.prescriptions_resolved == 2
        assert second.templates_created == 0
        assert second.exercises_created == 0
        assert second.workouts_imported == 0
        assert second.sets_imported == 0
        assert second.sets_skipped_duplicate == 994
        assert second.prescriptions_created == 0
        assert second.prescriptions_updated == 0
        assert len(session.exec(select(LiftingWorkoutTemplate)).all()) == 4
        assert len(session.exec(select(LiftingExerciseTemplate)).all()) == 27
        assert len(session.exec(select(LiftingPlanPrescription)).all()) == 2
        assert len(session.exec(select(LiftingWorkout)).all()) == 73
        assert len(session.exec(select(LiftingSetLog)).all()) == 954


def test_import_archives_generic_seed_templates_and_preserves_prescriptions() -> None:
    parsed = parse_workout_plan_xlsx(REFERENCE_XLSX)
    with session_for_import() as session:
        seed_default_fitness_data(session)
        seed_templates = session.exec(select(LiftingWorkoutTemplate).where(LiftingWorkoutTemplate.name.in_(list(DEFAULT_TEMPLATE_NAMES)))).all()
        assert len(seed_templates) == 4

        summary = import_parsed_plan(session, parsed)

        assert summary.seed_templates_archived == 4
        active_templates = session.exec(select(LiftingWorkoutTemplate).where(LiftingWorkoutTemplate.active == True)).all()  # noqa: E712
        assert {template.name for template in active_templates} == {template.name for template in parsed.templates}
        assert not ({template.name for template in active_templates} & DEFAULT_TEMPLATE_NAMES)
        lower_a = next(template for template in active_templates if template.name == "Lower A (Squat)")
        lower_b = next(template for template in active_templates if template.name == "Lower B (Deadlift)")
        lower_a_exercises = session.exec(
            select(LiftingExerciseTemplate)
            .where(LiftingExerciseTemplate.workout_template_id == lower_a.id)
            .order_by(LiftingExerciseTemplate.sequence_order)
        ).all()
        lower_b_exercises = session.exec(
            select(LiftingExerciseTemplate)
            .where(LiftingExerciseTemplate.workout_template_id == lower_b.id)
            .order_by(LiftingExerciseTemplate.sequence_order)
        ).all()

        assert [(exercise.exercise_name, exercise.default_sets, exercise.default_reps) for exercise in lower_a_exercises[:3]] == [
            ("Back Squat", 3, 3),
            ("RDL", 3, 8),
            ("Reverse Lunge", 2, 10),
        ]
        assert (lower_b_exercises[0].exercise_name, lower_b_exercises[0].default_sets, lower_b_exercises[0].default_reps) == ("Deadlift", 3, 4)
        assert {exercise.exercise_name for exercise in lower_a_exercises + lower_b_exercises}.isdisjoint({"Core", "Carry", "Arms/accessory"})


def test_import_retires_only_legacy_seeded_training_routines_and_current_blocks() -> None:
    csv_plan = "\n".join(
        [
            "Workout,Exercise,Sets,Reps,Load,Equipment,Notes",
            "Mon — Push,Bench Press,3,5,185,Barbell,",
        ]
    ).encode()
    parsed = parse_workout_plan_csv(csv_plan, source_name="new-plan.csv")
    with session_for_import() as session:
        legacy_routine = session.exec(select(Routine).where(Routine.title == "Lower A")).one()
        personal_routine = Routine(
            title="Personal hill repeats",
            category="training",
            day_of_week=2,
            start_time=time(7, 0),
            end_time=time(7, 45),
            estimated_minutes=45,
            priority="medium",
            rigidity="anchored",
            recurrence="weekly",
        )
        session.add(personal_routine)
        session.commit()
        session.refresh(personal_routine)

        current_week = week_start_for(date.today())
        current_block = TimeBlock(
            title="Lower A",
            category="training",
            date=current_week,
            day_of_week=current_week.weekday(),
            start_time=time(18, 0),
            end_time=time(19, 15),
            estimated_minutes=75,
            priority="high",
            rigidity="anchored",
            recurrence="weekly",
            status="scheduled",
            source_type="routine",
            source_id=legacy_routine.id,
        )
        historical_date = current_week - timedelta(days=7)
        historical_block = TimeBlock(
            title="Lower A",
            category="training",
            date=historical_date,
            day_of_week=historical_date.weekday(),
            start_time=time(18, 0),
            end_time=time(19, 15),
            estimated_minutes=75,
            priority="high",
            rigidity="anchored",
            recurrence="weekly",
            status="scheduled",
            source_type="routine",
            source_id=legacy_routine.id,
        )
        personal_block = TimeBlock(
            title=personal_routine.title,
            category="training",
            date=current_week,
            day_of_week=current_week.weekday(),
            start_time=time(7, 0),
            end_time=time(7, 45),
            estimated_minutes=45,
            priority="medium",
            rigidity="anchored",
            recurrence="weekly",
            status="scheduled",
            source_type="routine",
            source_id=personal_routine.id,
        )
        session.add_all([current_block, historical_block, personal_block])
        session.commit()

        summary = import_parsed_plan(session, parsed)

        session.refresh(legacy_routine)
        session.refresh(personal_routine)
        session.refresh(current_block)
        session.refresh(historical_block)
        session.refresh(personal_block)
        assert summary.legacy_routines_archived == 7
        assert summary.legacy_routine_blocks_cancelled == 1
        assert legacy_routine.status == "archived"
        assert current_block.status == "cancelled"
        assert historical_block.status == "scheduled"
        assert personal_routine.status == "active"
        assert personal_block.status == "scheduled"


def test_lower_a_template_has_expected_exercise_count() -> None:
    parsed = parse_workout_plan_xlsx(REFERENCE_XLSX)
    lower_a = next(template for template in parsed.templates if "Lower A" in template.name)

    assert len(lower_a.exercises) == 6
    assert [exercise.exercise_name for exercise in lower_a.exercises[:3]] == ["Back Squat", "RDL", "Reverse Lunge"]
    assert next(exercise for exercise in lower_a.exercises if exercise.exercise_name == "Back Squat").default_rest_seconds == 180
    assert next(exercise for exercise in lower_a.exercises if exercise.exercise_name == "RDL").default_rest_seconds == 90


def test_known_historical_workout_has_expected_set_logs() -> None:
    parsed = parse_workout_plan_xlsx(REFERENCE_XLSX)
    with session_for_import() as session:
        import_parsed_plan(session, parsed)
        template = session.exec(select(LiftingWorkoutTemplate).where(LiftingWorkoutTemplate.name.contains("Lower A"))).first()
        assert template is not None
        squat = session.exec(
            select(LiftingExerciseTemplate).where(
                LiftingExerciseTemplate.workout_template_id == template.id,
                LiftingExerciseTemplate.exercise_name == "Back Squat",
            )
        ).one()
        prescription = session.exec(select(LiftingPlanPrescription).where(LiftingPlanPrescription.exercise_template_id == squat.id)).one()
        assert squat.default_rest_seconds == 180
        assert prescription.week_loads_json["8"] == 262.5
        workout = session.exec(
            select(LiftingWorkout).where(
                LiftingWorkout.planned_date == date(2025, 12, 29),
                LiftingWorkout.workout_template_id == template.id,
            )
        ).one()
        logs = session.exec(select(LiftingSetLog).where(LiftingSetLog.lifting_workout_id == workout.id)).all()

        assert workout.status == "completed"
        assert len(logs) == 16
        squat_sets = [log for log in logs if log.exercise_name == "Back Squat"]
        assert [log.reps for log in squat_sets] == [3, 3, 3]
        assert [log.weight for log in squat_sets] == [250, 250, 250]


def test_replace_mode_archives_unmatched_templates_and_preserves_history() -> None:
    parsed = parse_workout_plan_xlsx(REFERENCE_XLSX)
    with session_for_import() as session:
        old = LiftingWorkoutTemplate(name="Old local template", focus="other", active=True)
        session.add(old)
        session.commit()
        import_parsed_plan(session, parsed, mode="replace")

        session.refresh(old)
        assert old.active is False
        assert len(session.exec(select(LiftingWorkoutTemplate).where(LiftingWorkoutTemplate.active == True)).all()) == 4  # noqa: E712
        assert len(session.exec(select(LiftingSetLog)).all()) == 954


def test_replace_mode_cancels_current_and_future_workouts_for_archived_templates() -> None:
    csv_plan = "\n".join(
        [
            "Workout,Exercise,Sets,Reps,Load,Equipment,Notes",
            "Mon — Push,Bench Press,3,5,185,Barbell,",
        ]
    ).encode()
    parsed = parse_workout_plan_csv(csv_plan, source_name="new-plan.csv")
    with session_for_import() as session:
        old = LiftingWorkoutTemplate(name="Old Lower A", focus="lower_a", active=True)
        session.add(old)
        session.commit()
        target_date = date.today()
        old_workout = LiftingWorkout(
            workout_template_id=old.id,
            title=old.name,
            planned_date=target_date,
            focus=old.focus,
            status="planned",
            planned_duration_minutes=60,
        )
        session.add(old_workout)
        session.commit()
        session.refresh(old_workout)
        create_lifting_schedule_request(session, old_workout)
        process_pending_requests(session, start_date=target_date, end_date=target_date)
        session.refresh(old_workout)
        assert old_workout.planner_time_block_id is not None
        stale_block = TimeBlock(
            title=old_workout.title,
            category="fitness",
            date=target_date,
            day_of_week=target_date.weekday(),
            start_time=time(17, 0),
            end_time=time(18, 0),
            estimated_minutes=60,
            source_type="LiftingWorkout",
            source_id=old_workout.id,
            status="scheduled",
        )
        session.add(stale_block)
        session.commit()
        session.refresh(stale_block)

        import_parsed_plan(session, parsed, mode="replace")

        session.refresh(old)
        session.refresh(old_workout)
        request = session.get(ScheduleRequest, old_workout.schedule_request_id)
        block = session.get(TimeBlock, old_workout.planner_time_block_id)
        stale_block = session.get(TimeBlock, stale_block.id)
        assert old.active is False
        assert old_workout.status == "cancelled"
        assert request is not None and request.status == "cancelled"
        assert block is not None and block.status == "cancelled"
        assert stale_block is not None and stale_block.status == "cancelled"


def test_day_of_week_extraction_from_template_names() -> None:
    assert extract_weekday("Mon — Lower A") == 0
    assert extract_weekday("Tue — Upper A") == 1
    assert extract_weekday("Thu — Lower B") == 3
    assert extract_weekday("Fri — Upper B") == 4


def test_synthetic_future_workbook_with_different_sheet_names_parses(tmp_path: Path) -> None:
    workbook_path = tmp_path / "future-plan.xlsx"
    workbook = Workbook()
    default = workbook.active
    workbook.remove(default)
    for sheet_name, title, day_name in [
        ("Workout 1", "Wednesday — Full Body — Entry", "Full Body"),
        ("Workout 2", "Sat - Upper Pump", "Upper Pump"),
    ]:
        sheet = workbook.create_sheet(sheet_name)
        sheet["A1"] = title
        sheet["A7"] = "Date"
        sheet["B7"] = "Week"
        sheet["C7"] = "Day"
        sheet["D7"] = "Exercise"
        sheet["E7"] = "Set"
        sheet["F7"] = "Reps/Sec"
        sheet["G7"] = "Weight"
        sheet["H7"] = "Unit"
        sheet["I7"] = "Volume"
        sheet["J7"] = "Notes"
        sheet.append([date(2026, 6, 3), 1, day_name, "Bench Press", 1, 5, 185, "Barbell", 925, "3x5"])
        sheet.append([None, None, None, None, 2, 5, 185, "Barbell", 925, "3x5"])
    log = workbook.create_sheet("History")
    log.append(["Date", "Week", "Day", "Exercise", "Set", "Reps/Sec", "Weight", "Unit", "Volume", "Notes"])
    log.append([date(2026, 6, 3), 1, "Full Body", "Bench Press", 1, 5, 185, "Barbell", 925, "3x5"])
    workbook.save(workbook_path)

    parsed = parse_workout_plan_xlsx(workbook_path)

    assert len(parsed.templates) == 2
    assert [template.name for template in parsed.templates] == ["Full Body", "Upper Pump"]
    assert [template.weekday for template in parsed.templates] == [2, 5]
    assert len(parsed.historical_sets) == 1


def test_csv_plan_parser_groups_day_column_and_keeps_continuation_sets(tmp_path: Path) -> None:
    csv_path = tmp_path / "new-program.csv"
    csv_path.write_text(
        "\n".join(
            [
                "Workout CSV Export",
                "Date,Week,Day,Exercise,Set,Reps/Sec,Weight,Unit,Volume,Notes",
                "2026-06-01,1,Mon — Lower A (Squat),Back Squat,1,3,250,Barbell,750,3x3",
                ",,,,2,3,250,Barbell,750,3x3",
                ",,,,3,3,250,Barbell,750,3x3",
                "2026-06-02,1,Tue — Upper A,Bench Press,1,5,185,Barbell,925,5x5",
                ",,,,2,5,185,Barbell,925,5x5",
            ]
        )
    )

    parsed = parse_workout_plan_csv(csv_path)

    assert [template.name for template in parsed.templates] == ["Lower A (Squat)", "Upper A"]
    assert [template.weekday for template in parsed.templates] == [0, 1]
    lower_a = parsed.templates[0]
    upper_a = parsed.templates[1]
    assert [(exercise.exercise_name, exercise.default_sets, exercise.default_reps, exercise.default_weight) for exercise in lower_a.exercises] == [
        ("Back Squat", 3, 3, 250),
    ]
    assert [(exercise.exercise_name, exercise.default_sets, exercise.default_reps, exercise.default_weight) for exercise in upper_a.exercises] == [
        ("Bench Press", 2, 5, 185),
    ]
    assert parsed.historical_sets == []
    assert any("Plan-tab prescriptions require an .xlsx workbook" in warning for warning in parsed.parse_warnings)


def test_csv_history_parser_imports_log_rows_when_filename_marks_history(tmp_path: Path) -> None:
    csv_path = tmp_path / "Workout Log.csv"
    csv_path.write_text(
        "\n".join(
            [
                "Workout Log",
                "Date,Week,Day,Exercise,Set,Reps/Sec,Weight,Unit,Volume,Notes",
                "2026-06-01,1,Mon — Lower A (Squat),Back Squat,1,3,250,Barbell,750,3x3",
                ",,,,2,3,250,Barbell,750,3x3",
            ]
        )
    )

    parsed = parse_workout_plan_csv(csv_path)

    assert len(parsed.templates) == 1
    assert len(parsed.historical_sets) == 2
    assert [row.set_number for row in parsed.historical_sets] == [1, 2]
    assert {row.date for row in parsed.historical_sets} == {date(2026, 6, 1)}


def test_csv_plan_parser_accepts_compact_sets_reps_load_shape(tmp_path: Path) -> None:
    csv_path = tmp_path / "compact-plan.csv"
    csv_path.write_text(
        "\n".join(
            [
                "Workout,Exercise,Sets,Reps,Load,Equipment,Notes",
                "Mon — Lower A (Squat),Back Squat,3,3,250,Barbell,",
                "Mon — Lower A (Squat),RDL,3,8,185,Barbell,",
                "Tue — Upper A,Bench Press,5,5,185,Barbell,",
                "Tue — Upper A,Lat Pulldown,3,10,120,Cable,",
            ]
        )
    )

    parsed = parse_workout_plan_csv(csv_path)

    assert [template.name for template in parsed.templates] == ["Lower A (Squat)", "Upper A"]
    assert [template.weekday for template in parsed.templates] == [0, 1]
    lower_a = parsed.templates[0]
    upper_a = parsed.templates[1]
    assert [(exercise.exercise_name, exercise.default_sets, exercise.default_reps, exercise.default_weight) for exercise in lower_a.exercises] == [
        ("Back Squat", 3, 3, 250),
        ("RDL", 3, 8, 185),
    ]
    assert [(exercise.exercise_name, exercise.default_sets, exercise.default_reps, exercise.default_weight) for exercise in upper_a.exercises] == [
        ("Bench Press", 5, 5, 185),
        ("Lat Pulldown", 3, 10, 120),
    ]


def test_csv_plan_import_schedules_push_pull_legs_upper_without_focus_collision(tmp_path: Path) -> None:
    csv_path = tmp_path / "compact-four-day-plan.csv"
    csv_path.write_text(
        "\n".join(
            [
                "Workout,Exercise,Sets,Reps,Load,Equipment,Notes",
                "Mon — Push,Bench Press,3,5,185,Barbell,",
                "Tue — Pull,Barbell Row,3,8,155,Barbell,",
                "Thu — Legs,Back Squat,3,5,225,Barbell,",
                "Fri — Upper,Overhead Press,3,6,115,Barbell,",
            ]
        )
    )
    parsed = parse_workout_plan_csv(csv_path)

    assert [(template.name, template.focus, template.weekday) for template in parsed.templates] == [
        ("Push", "push", 0),
        ("Pull", "pull", 1),
        ("Legs", "legs", 3),
        ("Upper", "upper", 4),
    ]
    with session_for_import() as session:
        summary = import_parsed_plan(session, parsed)
        workouts = session.exec(
            select(LiftingWorkout)
            .where(LiftingWorkout.status.in_(["planned", "scheduled"]))
            .order_by(LiftingWorkout.planned_date, LiftingWorkout.id)
        ).all()

        assert summary.upcoming_workouts_scheduled == 16
        assert {workout.focus for workout in workouts} == {"push", "pull", "legs", "upper"}
        assert len(workouts) == 16


def test_upload_endpoint_imports_plan() -> None:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        seed_default_schedule_data(session)

    def get_test_session():
        with Session(engine) as session:
            yield session

    app.dependency_overrides[get_session] = get_test_session
    try:
        with TestClient(app) as client, REFERENCE_XLSX.open("rb") as file:
            response = client.post(
                "/fitness/lifting/plan-imports/upload?mode=merge",
                files={"file": ("powerlifting_v2.0.xlsx", file, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")},
            )

        assert response.status_code == 200
        payload = response.json()
        assert payload["templates_created"] == 4
        assert payload["sets_imported"] == 954
        assert payload["upcoming_workouts_scheduled"] == 16
    finally:
        app.dependency_overrides.clear()


def test_upload_endpoint_imports_csv_plan() -> None:
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        seed_default_schedule_data(session)

    def get_test_session():
        with Session(engine) as session:
            yield session

    csv_payload = "\n".join(
        [
            "CSV Workout Plan",
            "Date,Week,Day,Exercise,Set,Reps/Sec,Weight,Unit,Volume,Notes",
            "2026-06-01,1,Mon — Lower A (Squat),Back Squat,1,3,250,Barbell,750,3x3",
            ",,,,2,3,250,Barbell,750,3x3",
            ",,,,3,3,250,Barbell,750,3x3",
        ]
    ).encode()

    app.dependency_overrides[get_session] = get_test_session
    try:
        with TestClient(app) as client:
            response = client.post(
                "/fitness/lifting/plan-imports/upload?mode=merge",
                files={"file": ("new-program.csv", csv_payload, "text/csv")},
            )

        assert response.status_code == 200
        payload = response.json()
        assert payload["templates_created"] == 1
        assert payload["exercises_created"] == 1
        assert payload["workouts_imported"] == 0
        assert payload["upcoming_workouts_scheduled"] == 4
    finally:
        app.dependency_overrides.clear()
