from __future__ import annotations

from collections import Counter, defaultdict
import csv
from datetime import date, datetime, time, timedelta
from io import BytesIO, StringIO
from pathlib import Path
import re
from typing import Any, Literal

from openpyxl import load_workbook
from pydantic import BaseModel, Field
from sqlmodel import Session, select

from ..models import (
    LiftingExerciseTemplate,
    LiftingPlanPrescription,
    LiftingSetLog,
    LiftingWorkout,
    LiftingWorkoutTemplate,
    Routine,
    ScheduleRequest,
    TimeBlock,
    utc_now,
)
from ..scheduling.planner_engine import process_pending_requests
from ..scheduling.time_utils import week_start_for
from .scheduling_hooks import create_lifting_schedule_request
from .seed import DEFAULT_TEMPLATE_NAMES


HEADER_ALIASES = {
    "date": "date",
    "week": "week",
    "day": "day",
    "workout": "day",
    "session": "day",
    "template": "day",
    "exercise": "exercise",
    "exercisename": "exercise",
    "movement": "exercise",
    "set": "set_number",
    "setnumber": "set_number",
    "setno": "set_number",
    "sets": "set_count",
    "setcount": "set_count",
    "repssec": "reps",
    "repsseconds": "reps",
    "reps": "reps",
    "rep": "reps",
    "seconds": "reps",
    "weight": "weight",
    "load": "weight",
    "lbs": "weight",
    "weightlbs": "weight",
    "unit": "equipment_type",
    "equipment": "equipment_type",
    "equipmenttype": "equipment_type",
    "implement": "equipment_type",
    "volume": "volume",
    "notes": "notes",
}
LOG_SHEET_NAMES = {"log", "workoutlog", "history"}
IGNORED_SHEET_NAMES = {"plan", "dashboard", "runlog", "runninglog"}
WEEKDAY_PATTERNS = {
    0: re.compile(r"\b(mon|monday)\b", re.IGNORECASE),
    1: re.compile(r"\b(tue|tues|tuesday)\b", re.IGNORECASE),
    2: re.compile(r"\b(wed|weds|wednesday)\b", re.IGNORECASE),
    3: re.compile(r"\b(thu|thur|thurs|thursday)\b", re.IGNORECASE),
    4: re.compile(r"\b(fri|friday)\b", re.IGNORECASE),
    5: re.compile(r"\b(sat|saturday)\b", re.IGNORECASE),
    6: re.compile(r"\b(sun|sunday)\b", re.IGNORECASE),
}
DAY_PREFIX_PATTERN = re.compile(
    r"^\s*(mon(?:day)?|tue(?:s(?:day)?)?|wed(?:s|nesday)?|thu(?:r|rs|rsday)?|thursday|fri(?:day)?|sat(?:urday)?|sun(?:day)?)\s*(?:—|-|:)\s*(.+)$",
    re.IGNORECASE,
)
CANCELLED_DUPLICATE_NOTE = "cancellation_reason=dedup_cleanup_2026_05"
CANCELLED_SEED_TEMPLATE_NOTE = "cancellation_reason=generic_seed_replaced_by_imported_plan"
CANCELLED_REPLACED_TEMPLATE_NOTE = "cancellation_reason=template_replaced_by_new_plan"

# These were the exact canned weekly training routines from the original starter
# schedule. They are not linked to lifting workouts, so importing a real plan
# could previously leave their independently-generated Planner blocks behind.
LEGACY_SEEDED_TRAINING_ROUTINES = frozenset(
    {
        ("Lower A", 0, time(18, 0), time(19, 15)),
        ("Upper A + quality run", 1, time(18, 0), time(19, 45)),
        ("Easy run", 2, time(18, 0), time(18, 45)),
        ("Lower B", 3, time(18, 0), time(19, 15)),
        ("Upper B + easy run", 4, time(17, 30), time(19, 0)),
        ("Long run", 5, time(12, 30), time(14, 0)),
        ("Off or optional easy", 6, time(11, 0), time(11, 30)),
    }
)


class ParsedExerciseTemplate(BaseModel):
    exercise_name: str
    category: str = "accessory"
    default_sets: int | None = None
    default_reps: int | None = None
    default_weight: float | None = None
    default_weight_unit: str = "lb"
    default_rest_seconds: int | None = None
    equipment_type: str | None = None
    notes: str | None = None
    sequence_order: int = 1


class ParsedWorkoutTemplate(BaseModel):
    name: str
    day_name: str | None = None
    weekday: int | None = None
    focus: str = "other"
    description: str | None = None
    exercises: list[ParsedExerciseTemplate] = Field(default_factory=list)


class ParsedHistoricalSet(BaseModel):
    date: date
    week: int | None = None
    day_name: str
    exercise_name: str
    set_number: int
    reps: int | None = None
    duration_seconds: int | None = None
    weight: float | None = None
    weight_unit: str = "lb"
    equipment_type: str | None = None
    notes: str | None = None
    source_row: int | None = None


class ParsedPlanPrescription(BaseModel):
    lift_name: str
    week_loads: dict[int, float] = Field(default_factory=dict)
    weight_unit: str = "lb"
    source_row: int | None = None


class ParsedWorkoutPlan(BaseModel):
    templates: list[ParsedWorkoutTemplate] = Field(default_factory=list)
    historical_sets: list[ParsedHistoricalSet] = Field(default_factory=list)
    prescriptions: list[ParsedPlanPrescription] = Field(default_factory=list)
    parse_warnings: list[str] = Field(default_factory=list)


class ImportSummary(BaseModel):
    templates_created: int = 0
    templates_updated: int = 0
    exercises_created: int = 0
    exercises_updated: int = 0
    workouts_imported: int = 0
    sets_imported: int = 0
    sets_skipped_duplicate: int = 0
    upcoming_workouts_scheduled: int = 0
    prescriptions_created: int = 0
    prescriptions_updated: int = 0
    prescriptions_resolved: int = 0
    prescriptions_unresolved: int = 0
    seed_templates_archived: int = 0
    legacy_routines_archived: int = 0
    legacy_routine_blocks_cancelled: int = 0
    warnings: list[str] = Field(default_factory=list)


def parse_workout_plan_xlsx(path: Path | bytes) -> ParsedWorkoutPlan:
    workbook_source: Path | BytesIO
    workbook_source = BytesIO(path) if isinstance(path, bytes) else Path(path)
    workbook = load_workbook(workbook_source, data_only=True)
    warnings: list[str] = []
    templates: list[ParsedWorkoutTemplate] = []
    historical_sets: list[ParsedHistoricalSet] = []
    prescriptions: list[ParsedPlanPrescription] = []

    log_sheets = []
    for sheet in workbook.worksheets:
        normalized = normalize_key(sheet.title)
        if normalized == "plan":
            prescriptions.extend(parse_plan_sheet(sheet, warnings))
            continue
        header = locate_header(sheet)
        if header is None:
            continue
        if normalized in LOG_SHEET_NAMES:
            log_sheets.append((sheet, header))
            continue
        if normalized in IGNORED_SHEET_NAMES:
            continue
        template = parse_template_sheet(sheet, header, warnings)
        if template.exercises:
            templates.append(template)

    if not templates:
        warnings.append("No workout template sheets were found. Look for sheets with Exercise, Set, Weight, and Unit columns.")

    for sheet, header in log_sheets:
        historical_sets.extend(parse_log_sheet(sheet, header, warnings))

    if not log_sheets:
        warnings.append("No historical Log, Workout Log, or History sheet was found.")

    return ParsedWorkoutPlan(templates=templates, historical_sets=historical_sets, prescriptions=prescriptions, parse_warnings=warnings)


def parse_workout_plan_csv(path: Path | bytes, *, source_name: str | None = None) -> ParsedWorkoutPlan:
    source_label = source_name or (Path(path).name if isinstance(path, Path) else "workout-plan.csv")
    text = decode_csv_text(path)
    rows = list(csv.reader(StringIO(text)))
    warnings: list[str] = []
    header = locate_csv_header(rows)
    if header is None:
        warnings.append("CSV did not include enough workout columns. Include Exercise plus Set/Sets, Reps, or Weight.")
        return ParsedWorkoutPlan(parse_warnings=warnings)

    header_row, columns = header
    raw_title = first_non_empty_csv(rows[:header_row]) or Path(source_label).stem
    records = csv_workout_records(rows, header, raw_title, warnings)
    grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
    display_day_names: dict[str, str] = {}
    for record in records:
        day_name = record.get("day_name") or raw_title
        key = normalize_day_name(day_name) or normalize_key(day_name)
        if not key:
            warnings.append(f"{source_label} row {record['row_number']}: skipped row with no Day value.")
            continue
        grouped[key].append(record)
        display_day_names.setdefault(key, day_name)

    templates: list[ParsedWorkoutTemplate] = []
    for key, group in grouped.items():
        day_name = display_day_names.get(key) or raw_title
        title_source = choose_csv_template_title(raw_title=raw_title, day_name=day_name)
        template = parse_csv_template_group(source_label, title_source, day_name, group, warnings)
        if template.exercises:
            templates.append(template)

    if not templates:
        warnings.append("No workout templates were found in the CSV.")

    historical_sets: list[ParsedHistoricalSet] = []
    if is_history_csv(source_label, raw_title):
        historical_sets = parse_csv_historical_sets(source_label, records, warnings)
    elif any(record.get("date") is not None for record in records):
        warnings.append("CSV dated rows were used for template defaults only. To import completed set history, upload a file with Log or History in the filename.")

    warnings.append("CSV imports support template/history rows only; Plan-tab prescriptions require an .xlsx workbook.")
    return ParsedWorkoutPlan(templates=templates, historical_sets=historical_sets, parse_warnings=warnings)


def parse_workout_plan_file(path: Path | bytes, *, filename: str | None = None) -> ParsedWorkoutPlan:
    suffix = Path(filename or (path.name if isinstance(path, Path) else "")).suffix.lower()
    if suffix == ".csv":
        return parse_workout_plan_csv(path, source_name=filename)
    if suffix == ".xlsx" or (isinstance(path, bytes) and not suffix):
        return parse_workout_plan_xlsx(path)
    raise ValueError("Workout plan uploads must be .xlsx or .csv files.")


def preview_import_summary(parsed: ParsedWorkoutPlan) -> ImportSummary:
    day_groups = {(row.date, row.day_name) for row in parsed.historical_sets}
    set_keys = [(row.date, row.day_name, row.exercise_name, row.set_number) for row in parsed.historical_sets]
    duplicate_sets = sum(count - 1 for count in Counter(set_keys).values() if count > 1)
    return ImportSummary(
        templates_created=len(parsed.templates),
        exercises_created=sum(len(template.exercises) for template in parsed.templates),
        workouts_imported=len(day_groups),
        sets_imported=len(parsed.historical_sets) - duplicate_sets,
        sets_skipped_duplicate=duplicate_sets,
        upcoming_workouts_scheduled=sum(4 for template in parsed.templates if template.weekday is not None),
        prescriptions_created=len(parsed.prescriptions),
        warnings=list(parsed.parse_warnings),
    )


def import_parsed_plan(session: Session, parsed: ParsedWorkoutPlan, *, mode: Literal["merge", "replace"] = "merge") -> ImportSummary:
    if mode not in {"merge", "replace"}:
        raise ValueError("mode must be merge or replace")
    summary = ImportSummary(warnings=list(parsed.parse_warnings))
    parsed_names = {template.name for template in parsed.templates}
    parsed_descriptions = {template.name: template.description for template in parsed.templates}

    # A real imported plan replaces the old canned weekly training schedule.
    # The legacy routines are matched by their full original signature, so
    # manually-created training routines remain untouched.
    if parsed.templates:
        legacy_cleanup = retire_legacy_seeded_training_routines(session)
        summary.legacy_routines_archived = legacy_cleanup["routines_archived"]
        summary.legacy_routine_blocks_cancelled = legacy_cleanup["blocks_cancelled"]
        if legacy_cleanup["routines_archived"] or legacy_cleanup["blocks_cancelled"]:
            summary.warnings.append(
                "Retired the old starter training schedule and cancelled its current/future Planner blocks."
            )

    if mode == "replace":
        for template in session.exec(select(LiftingWorkoutTemplate).where(LiftingWorkoutTemplate.active == True)).all():  # noqa: E712
            if template.name not in parsed_names or template.description != parsed_descriptions.get(template.name):
                template.active = False
                template.updated_at = utc_now()
                session.add(template)
                cancelled = cancel_current_and_future_template_workouts(session, template)
                if cancelled:
                    summary.warnings.append(f"Cancelled {cancelled} current/future workouts from replaced template '{template.name}'.")
        session.commit()

    template_map: dict[str, LiftingWorkoutTemplate] = {}
    day_map: dict[str, LiftingWorkoutTemplate] = {}
    for parsed_template in parsed.templates:
        template = session.exec(
            select(LiftingWorkoutTemplate)
            .where(LiftingWorkoutTemplate.name == parsed_template.name, LiftingWorkoutTemplate.active == True)  # noqa: E712
            .order_by(LiftingWorkoutTemplate.created_at.desc())
        ).first()
        if template is None and mode == "merge":
            template = session.exec(select(LiftingWorkoutTemplate).where(LiftingWorkoutTemplate.name == parsed_template.name).order_by(LiftingWorkoutTemplate.created_at.desc())).first()
        if template is None:
            template = LiftingWorkoutTemplate(name=parsed_template.name, focus=parsed_template.focus, description=parsed_template.description, active=True)
            session.add(template)
            session.commit()
            session.refresh(template)
            summary.templates_created += 1
        else:
            changed = False
            if template.focus != parsed_template.focus:
                template.focus = parsed_template.focus
                changed = True
            if template.description != parsed_template.description:
                template.description = parsed_template.description
                changed = True
            if not template.active:
                template.active = True
                changed = True
            if changed:
                template.updated_at = utc_now()
                session.add(template)
                session.commit()
                session.refresh(template)
                summary.templates_updated += 1
        template_map[parsed_template.name] = template
        if parsed_template.day_name:
            day_map[normalize_day_name(parsed_template.day_name)] = template
        day_map[normalize_day_name(parsed_template.name)] = template
        for parsed_exercise in parsed_template.exercises:
            exercise = session.exec(
                select(LiftingExerciseTemplate).where(
                    LiftingExerciseTemplate.workout_template_id == template.id,
                    LiftingExerciseTemplate.exercise_name == parsed_exercise.exercise_name,
                )
            ).first()
            payload = {
                "category": parsed_exercise.category,
                "default_sets": parsed_exercise.default_sets,
                "default_reps": parsed_exercise.default_reps,
                "default_weight": parsed_exercise.default_weight,
                "default_weight_unit": parsed_exercise.default_weight_unit,
                "default_rest_seconds": parsed_exercise.default_rest_seconds,
                "notes": parsed_exercise.notes,
                "sequence_order": parsed_exercise.sequence_order,
            }
            if exercise is None:
                session.add(
                    LiftingExerciseTemplate(
                        workout_template_id=template.id,
                        exercise_name=parsed_exercise.exercise_name,
                        **payload,
                    )
                )
                session.commit()
                summary.exercises_created += 1
            else:
                changed = False
                for field, value in payload.items():
                    if getattr(exercise, field) != value:
                        setattr(exercise, field, value)
                        changed = True
                if changed:
                    exercise.updated_at = utc_now()
                    session.add(exercise)
                    session.commit()
                    summary.exercises_updated += 1

    summary.seed_templates_archived += archive_seed_default_templates(session)
    import_historical_sets(session, parsed.historical_sets, day_map, summary)
    import_prescriptions(session, parsed.prescriptions, summary, template_map)
    schedule_upcoming_workouts(session, parsed.templates, template_map, summary)
    return summary


def normalize_key(value: Any) -> str:
    return re.sub(r"[^a-z0-9]", "", str(value or "").lower())


def normalize_day_name(value: str) -> str:
    normalized = value.lower()
    normalized = re.sub(r"\b(mon|monday|tue|tues|tuesday|wed|weds|wednesday|thu|thur|thurs|thursday|fri|friday|sat|saturday|sun|sunday)\b", "", normalized)
    normalized = normalized.replace("—", " ").replace("-", " ").replace("/", " ")
    normalized = re.sub(r"\b(entry|workout|day|template)\b", "", normalized)
    normalized = re.sub(r"[^a-z0-9]+", " ", normalized).strip()
    return normalized


def normalize_lift_name(value: str) -> str:
    normalized = value.lower()
    normalized = re.sub(r"\([^)]*\)", " ", normalized)
    normalized = normalized.replace("—", " ").replace("-", " ").replace("/", " ")
    normalized = re.sub(r"[^a-z0-9]+", " ", normalized).strip()
    return normalized


def locate_header(sheet: Any) -> tuple[int, dict[str, int]] | None:
    for row in sheet.iter_rows(min_row=1, max_row=min(sheet.max_row or 50, 50), values_only=False):
        mapped: dict[str, int] = {}
        for cell in row:
            key = normalize_key(cell.value)
            if key in HEADER_ALIASES:
                mapped[HEADER_ALIASES[key]] = cell.column - 1
        required = {"exercise", "set_number", "weight", "equipment_type"}
        if required.issubset(mapped):
            return row[0].row, mapped
    return None


def locate_csv_header(rows: list[list[str]]) -> tuple[int, dict[str, int]] | None:
    for row_index, row in enumerate(rows[:50]):
        mapped: dict[str, int] = {}
        for column_index, value in enumerate(row):
            key = normalize_key(value)
            if key in HEADER_ALIASES:
                mapped[HEADER_ALIASES[key]] = column_index
        if "exercise" in mapped and ("set_number" in mapped or "set_count" in mapped or "reps" in mapped or "weight" in mapped):
            return row_index, mapped
    return None


def decode_csv_text(path: Path | bytes) -> str:
    if isinstance(path, bytes):
        raw = path
    else:
        raw = Path(path).read_bytes()
    for encoding in ("utf-8-sig", "utf-8", "cp1252"):
        try:
            return raw.decode(encoding)
        except UnicodeDecodeError:
            continue
    return raw.decode("utf-8", errors="replace")


def first_non_empty_csv(rows: list[list[str]]) -> str | None:
    for row in rows:
        for value in row:
            text = text_or_none(value)
            if text:
                return text
    return None


def looks_like_workout_title(value: str | None) -> bool:
    if not value:
        return False
    key = normalize_key(value)
    if key in HEADER_ALIASES or key in GENERIC_CSV_TITLES:
        return False
    return bool(re.search(r"[a-zA-Z]", value)) and len(value.strip()) > 5


GENERIC_CSV_TITLES = {
    "csv",
    "csvexport",
    "csvworkoutplan",
    "export",
    "newprogram",
    "program",
    "sheet1",
    "workout",
    "workoutcsvexport",
    "workoutplan",
}


def choose_csv_template_title(*, raw_title: str | None, day_name: str | None) -> str:
    if day_name and looks_like_workout_title(day_name):
        return day_name
    if raw_title and looks_like_workout_title(raw_title):
        return raw_title
    return day_name or raw_title or "Imported Workout"


def is_history_csv(source_name: str, title: str | None = None) -> bool:
    key = normalize_key(source_name)
    title_key = normalize_key(title)
    return key in LOG_SHEET_NAMES or title_key in LOG_SHEET_NAMES or any(token in key or token in title_key for token in ("log", "history", "workoutlog"))


def csv_workout_records(
    rows: list[list[str]],
    header: tuple[int, dict[str, int]],
    fallback_day_name: str,
    warnings: list[str],
) -> list[dict[str, Any]]:
    header_row, columns = header
    records: list[dict[str, Any]] = []
    current_date: date | None = None
    current_week: int | None = None
    current_day: str | None = None
    current_exercise: str | None = None
    for row_number, row in enumerate(rows[header_row + 1 :], start=header_row + 2):
        if not any(text_or_none(cell) for cell in row):
            continue
        raw_date = date_or_none(cell_value(row, columns, "date"))
        if raw_date is not None:
            current_date = raw_date
        raw_week = int_or_none(cell_value(row, columns, "week"))
        if raw_week is not None:
            current_week = raw_week
        raw_day = text_or_none(cell_value(row, columns, "day"))
        if raw_day and normalize_day_name(raw_day) != normalize_day_name(current_day or ""):
            current_exercise = None
        if raw_day:
            current_day = raw_day
        raw_exercise = text_or_none(cell_value(row, columns, "exercise"))
        if raw_exercise:
            current_exercise = raw_exercise
        day_name = current_day or fallback_day_name
        set_number = int_or_none(cell_value(row, columns, "set_number"))
        set_count = int_or_none(cell_value(row, columns, "set_count"))
        if set_number is None and set_count is None:
            set_count = set_count_from_notes(text_or_none(cell_value(row, columns, "notes"))) or 1
        if not current_exercise:
            warnings.append(f"CSV row {row_number}: skipped a set row with no exercise name.")
            continue
        equipment_type = text_or_none(cell_value(row, columns, "equipment_type"))
        reps = int_or_none(cell_value(row, columns, "reps"))
        weight = float_or_none(cell_value(row, columns, "weight"))
        notes = text_or_none(cell_value(row, columns, "notes"))
        set_numbers = [set_number] if set_number is not None else list(range(1, max(1, set_count or 1) + 1))
        for expanded_set_number in set_numbers:
            records.append(
                {
                    "row_number": row_number,
                    "date": current_date,
                    "week": current_week,
                    "day_name": day_name,
                    "exercise_name": current_exercise,
                    "set_number": expanded_set_number,
                    "reps": reps,
                    "weight": weight,
                    "equipment_type": equipment_type,
                    "notes": notes,
                }
            )
    return records


def parse_csv_template_group(
    source_label: str,
    raw_title: str,
    day_name: str,
    rows: list[dict[str, Any]],
    warnings: list[str],
) -> ParsedWorkoutTemplate:
    template_rows = csv_template_rows(rows)
    title = clean_template_title(raw_title)
    exercises_by_name: dict[str, list[dict[str, Any]]] = defaultdict(list)
    order: list[str] = []
    for record in template_rows:
        exercise_name = record["exercise_name"]
        if exercise_name not in exercises_by_name:
            order.append(exercise_name)
        exercises_by_name[exercise_name].append(record)

    exercises: list[ParsedExerciseTemplate] = []
    for index, exercise_name in enumerate(order, start=1):
        exercise_rows = exercises_by_name[exercise_name]
        equipment = first_present(row.get("equipment_type") for row in exercise_rows)
        notes = first_present(row.get("notes") for row in exercise_rows)
        reps_values = [row["reps"] for row in exercise_rows if row.get("reps") is not None]
        weight_values = [row["weight"] for row in exercise_rows if row.get("weight") is not None]
        default_reps = modal_int(reps_values) or reps_from_notes(notes)
        default_weight = modal_float(weight_values)
        if is_suspicious_weight(exercise_name, default_weight):
            warnings.append(f"{source_label}: {exercise_name} has a suspicious default weight of {default_weight:g} lb.")
        category = derive_exercise_category(exercise_name, equipment)
        exercises.append(
            ParsedExerciseTemplate(
                exercise_name=exercise_name,
                category=category,
                default_sets=len(exercise_rows),
                default_reps=default_reps,
                default_weight=default_weight,
                equipment_type=equipment,
                default_rest_seconds=default_rest_seconds_for_exercise(exercise_name, category, equipment),
                notes=join_notes(equipment, notes, carry_time=equipment == "Carry-time"),
                sequence_order=index,
            )
        )

    weekday = first_weekday(extract_weekday(day_name), extract_weekday(raw_title), most_common_weekday(rows))
    return ParsedWorkoutTemplate(
        name=title,
        day_name=day_name,
        weekday=weekday,
        focus=derive_template_focus(title),
        description=template_description(title, day_name),
        exercises=exercises,
    )


def csv_template_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    no_date_rows = [row for row in rows if row.get("date") is None]
    if no_date_rows:
        return no_date_rows
    dated_rows = [row for row in rows if row.get("date") is not None]
    if not dated_rows:
        return rows
    latest_date = max(row["date"] for row in dated_rows)
    return [row for row in rows if row.get("date") == latest_date]


def most_common_weekday(rows: list[dict[str, Any]]) -> int | None:
    weekdays = [row["date"].weekday() for row in rows if row.get("date") is not None]
    return Counter(weekdays).most_common(1)[0][0] if weekdays else None


def first_weekday(*values: int | None) -> int | None:
    for value in values:
        if value is not None:
            return value
    return None


def parse_csv_historical_sets(source_label: str, records: list[dict[str, Any]], warnings: list[str]) -> list[ParsedHistoricalSet]:
    parsed: list[ParsedHistoricalSet] = []
    for record in records:
        target_date = record.get("date")
        day_name = record.get("day_name")
        exercise_name = record.get("exercise_name")
        set_number = record.get("set_number")
        if target_date is None or not day_name or not exercise_name or set_number is None:
            warnings.append(f"{source_label} row {record['row_number']}: skipped malformed historical set row.")
            continue
        equipment_type = record.get("equipment_type")
        reps_or_seconds = record.get("reps")
        is_carry_time = equipment_type == "Carry-time"
        parsed.append(
            ParsedHistoricalSet(
                date=target_date,
                week=record.get("week"),
                day_name=day_name,
                exercise_name=exercise_name,
                set_number=set_number,
                reps=None if is_carry_time else reps_or_seconds,
                duration_seconds=reps_or_seconds if is_carry_time else None,
                weight=record.get("weight"),
                equipment_type=equipment_type,
                notes=join_notes(equipment_type, record.get("notes"), carry_time=is_carry_time),
                source_row=record.get("row_number"),
            )
        )
    return parsed


def parse_template_sheet(sheet: Any, header: tuple[int, dict[str, int]], warnings: list[str]) -> ParsedWorkoutTemplate:
    header_row, columns = header
    raw_title = first_non_empty(sheet[1]) or sheet.title
    title = clean_template_title(raw_title)
    day_token = day_prefix_token(raw_title)
    day_name = read_day_name(sheet, columns) or infer_day_name_from_title(title)
    exercises_by_name: dict[str, list[dict[str, Any]]] = defaultdict(list)
    order: list[str] = []
    current_exercise: str | None = None
    for row_number, row in enumerate(sheet.iter_rows(min_row=header_row + 1, values_only=True), start=header_row + 1):
        if not any(cell is not None for cell in row):
            continue
        raw_exercise = cell_value(row, columns, "exercise")
        exercise_name = str(raw_exercise).strip() if raw_exercise not in {None, ""} else current_exercise
        if not exercise_name:
            warnings.append(f"{sheet.title} row {row_number}: skipped a set row with no exercise name.")
            continue
        current_exercise = exercise_name
        set_number = int_or_none(cell_value(row, columns, "set_number"))
        if set_number is None:
            continue
        if exercise_name not in exercises_by_name:
            order.append(exercise_name)
        exercises_by_name[exercise_name].append(
            {
                "set_number": set_number,
                "reps": int_or_none(cell_value(row, columns, "reps")),
                "weight": float_or_none(cell_value(row, columns, "weight")),
                "equipment_type": text_or_none(cell_value(row, columns, "equipment_type")),
                "notes": text_or_none(cell_value(row, columns, "notes")),
            }
        )

    exercises: list[ParsedExerciseTemplate] = []
    for index, exercise_name in enumerate(order, start=1):
        rows = exercises_by_name[exercise_name]
        equipment = first_present(row.get("equipment_type") for row in rows)
        notes = first_present(row.get("notes") for row in rows)
        reps_values = [row["reps"] for row in rows if row.get("reps") is not None]
        weight_values = [row["weight"] for row in rows if row.get("weight") is not None]
        default_reps = modal_int(reps_values) or reps_from_notes(notes)
        default_weight = modal_float(weight_values)
        if is_suspicious_weight(exercise_name, default_weight):
            warnings.append(f"{sheet.title}: {exercise_name} has a suspicious default weight of {default_weight:g} lb.")
        exercise_notes = join_notes(equipment, notes, carry_time=equipment == "Carry-time")
        category = derive_exercise_category(exercise_name, equipment)
        exercises.append(
            ParsedExerciseTemplate(
                exercise_name=exercise_name,
                category=category,
                default_sets=len(rows),
                default_reps=default_reps,
                default_weight=default_weight,
                equipment_type=equipment,
                default_rest_seconds=default_rest_seconds_for_exercise(exercise_name, category, equipment),
                notes=exercise_notes,
                sequence_order=index,
            )
        )
    return ParsedWorkoutTemplate(
        name=title,
        day_name=day_name,
        weekday=extract_weekday(day_token or raw_title),
        focus=derive_template_focus(title),
        description=template_description(title, day_name),
        exercises=exercises,
    )


def parse_log_sheet(sheet: Any, header: tuple[int, dict[str, int]], warnings: list[str]) -> list[ParsedHistoricalSet]:
    header_row, columns = header
    parsed: list[ParsedHistoricalSet] = []
    for row_number, row in enumerate(sheet.iter_rows(min_row=header_row + 1, values_only=True), start=header_row + 1):
        if not any(cell is not None for cell in row):
            continue
        target_date = date_or_none(cell_value(row, columns, "date"))
        day_name = text_or_none(cell_value(row, columns, "day"))
        exercise_name = text_or_none(cell_value(row, columns, "exercise"))
        set_number = int_or_none(cell_value(row, columns, "set_number"))
        if target_date is None or not day_name or not exercise_name or set_number is None:
            warnings.append(f"{sheet.title} row {row_number}: skipped malformed historical set row.")
            continue
        equipment_type = text_or_none(cell_value(row, columns, "equipment_type"))
        reps_or_seconds = int_or_none(cell_value(row, columns, "reps"))
        is_carry_time = equipment_type == "Carry-time"
        parsed.append(
            ParsedHistoricalSet(
                date=target_date,
                week=int_or_none(cell_value(row, columns, "week")),
                day_name=day_name,
                exercise_name=exercise_name,
                set_number=set_number,
                reps=None if is_carry_time else reps_or_seconds,
                duration_seconds=reps_or_seconds if is_carry_time else None,
                weight=float_or_none(cell_value(row, columns, "weight")),
                equipment_type=equipment_type,
                notes=join_notes(equipment_type, text_or_none(cell_value(row, columns, "notes")), carry_time=is_carry_time),
                source_row=row_number,
            )
        )
    return parsed


def parse_plan_sheet(sheet: Any, warnings: list[str]) -> list[ParsedPlanPrescription]:
    prescriptions: list[ParsedPlanPrescription] = []
    for row in sheet.iter_rows(min_row=1, max_row=min(sheet.max_row or 80, 80), values_only=False):
        week_columns: dict[int, int] = {}
        lift_column: int | None = None
        for cell in row:
            key = normalize_key(cell.value)
            if key == "lift":
                lift_column = cell.column - 1
                continue
            week_match = re.fullmatch(r"w(\d+)", key)
            if week_match:
                week_columns[int(week_match.group(1))] = cell.column - 1
        if lift_column is None or not week_columns:
            continue
        for row_number, values in enumerate(sheet.iter_rows(min_row=row[0].row + 1, values_only=True), start=row[0].row + 1):
            lift_name = text_or_none(values[lift_column] if lift_column < len(values) else None)
            if not lift_name:
                continue
            week_loads: dict[int, float] = {}
            for week, column_index in week_columns.items():
                load = float_or_none(values[column_index] if column_index < len(values) else None)
                if load is not None:
                    week_loads[week] = load
            if week_loads:
                prescriptions.append(ParsedPlanPrescription(lift_name=lift_name, week_loads=week_loads, source_row=row_number))
        break
    if not prescriptions:
        warnings.append("Plan tab did not include a Lift/W1/W2 prescription table.")
    return prescriptions


def import_prescriptions(
    session: Session,
    prescriptions: list[ParsedPlanPrescription],
    summary: ImportSummary,
    template_map: dict[str, LiftingWorkoutTemplate] | None = None,
) -> None:
    if not prescriptions:
        return
    template_ids = [template.id for template in (template_map or {}).values() if template.id is not None]
    exercise_statement = (
        select(LiftingExerciseTemplate, LiftingWorkoutTemplate)
        .join(LiftingWorkoutTemplate, LiftingExerciseTemplate.workout_template_id == LiftingWorkoutTemplate.id)
        .where(LiftingWorkoutTemplate.active == True)  # noqa: E712
    )
    if template_ids:
        exercise_statement = exercise_statement.where(LiftingExerciseTemplate.workout_template_id.in_(template_ids))
    exercise_rows = list(
        session.exec(exercise_statement).all()
    )
    for parsed in prescriptions:
        exercise, template = resolve_prescription_exercise(parsed.lift_name, exercise_rows)
        if exercise is None or template is None:
            summary.prescriptions_unresolved += 1
            summary.warnings.append(f"Plan prescription '{parsed.lift_name}' was stored but could not be matched to a lifting exercise template.")
        else:
            summary.prescriptions_resolved += 1
        existing = session.exec(select(LiftingPlanPrescription).where(LiftingPlanPrescription.lift_name == parsed.lift_name).order_by(LiftingPlanPrescription.created_at.desc())).first()
        week_loads = {str(week): load for week, load in sorted(parsed.week_loads.items())}
        if existing is None:
            session.add(
                LiftingPlanPrescription(
                    workout_template_id=template.id if template else None,
                    exercise_template_id=exercise.id if exercise else None,
                    lift_name=parsed.lift_name,
                    weight_unit=parsed.weight_unit,
                    week_loads_json=week_loads,
                )
            )
            session.commit()
            summary.prescriptions_created += 1
            continue
        changed = False
        updates = {
            "workout_template_id": template.id if template else None,
            "exercise_template_id": exercise.id if exercise else None,
            "weight_unit": parsed.weight_unit,
            "week_loads_json": week_loads,
        }
        for field, value in updates.items():
            if getattr(existing, field) != value:
                setattr(existing, field, value)
                changed = True
        if changed:
            existing.updated_at = utc_now()
            session.add(existing)
            session.commit()
            summary.prescriptions_updated += 1


def resolve_prescription_exercise(
    lift_name: str,
    exercise_rows: list[tuple[LiftingExerciseTemplate, LiftingWorkoutTemplate]],
) -> tuple[LiftingExerciseTemplate | None, LiftingWorkoutTemplate | None]:
    normalized_lift = normalize_lift_name(lift_name)
    for exercise, template in exercise_rows:
        if normalize_lift_name(exercise.exercise_name) == normalized_lift:
            return exercise, template
    for exercise, template in exercise_rows:
        normalized_exercise = normalize_lift_name(exercise.exercise_name)
        if normalized_lift and (normalized_lift in normalized_exercise or normalized_exercise in normalized_lift):
            return exercise, template
    return None, None


def import_historical_sets(session: Session, rows: list[ParsedHistoricalSet], day_map: dict[str, LiftingWorkoutTemplate], summary: ImportSummary) -> None:
    grouped: dict[tuple[date, str], list[ParsedHistoricalSet]] = defaultdict(list)
    for row in rows:
        grouped[(row.date, row.day_name)].append(row)

    for (target_date, day_name), group in sorted(grouped.items()):
        template = day_map.get(normalize_day_name(day_name))
        if template is None:
            summary.warnings.append(f"Skipped historical workout on {target_date.isoformat()} ({day_name}): no matching template.")
            continue
        workout = session.exec(
            select(LiftingWorkout).where(
                LiftingWorkout.planned_date == target_date,
                LiftingWorkout.workout_template_id == template.id,
            )
        ).first()
        if workout is None:
            workout = LiftingWorkout(
                workout_template_id=template.id,
                title=template.name,
                planned_date=target_date,
                planned_duration_minutes=estimate_template_duration(template),
                focus=template.focus,
                status="completed",
                notes="Imported from workout plan Log sheet.",
            )
            session.add(workout)
            session.commit()
            session.refresh(workout)
            summary.workouts_imported += 1
        elif workout.status != "completed":
            workout.status = "completed"
            workout.updated_at = utc_now()
            session.add(workout)
            session.commit()
            session.refresh(workout)
        for row in group:
            existing = session.exec(
                select(LiftingSetLog).where(
                    LiftingSetLog.lifting_workout_id == workout.id,
                    LiftingSetLog.exercise_name == row.exercise_name,
                    LiftingSetLog.set_number == row.set_number,
                )
            ).first()
            if existing is not None:
                summary.sets_skipped_duplicate += 1
                continue
            session.add(
                LiftingSetLog(
                    lifting_workout_id=workout.id,
                    exercise_name=row.exercise_name,
                    set_number=row.set_number,
                    reps=row.reps,
                    weight=row.weight,
                    weight_unit=row.weight_unit,
                    duration_seconds=row.duration_seconds,
                    completed=True,
                    notes=row.notes,
                )
            )
            session.commit()
            summary.sets_imported += 1


def schedule_upcoming_workouts(
    session: Session,
    parsed_templates: list[ParsedWorkoutTemplate],
    template_map: dict[str, LiftingWorkoutTemplate],
    summary: ImportSummary,
    *,
    today: date | None = None,
) -> None:
    start = today or date.today()
    end = start + timedelta(days=27)
    created_dates: list[date] = []
    for parsed_template in parsed_templates:
        if parsed_template.weekday is None:
            summary.warnings.append(f"{parsed_template.name}: no weekday marker found, so upcoming workouts were not auto-scheduled.")
            continue
        template = template_map.get(parsed_template.name)
        if template is None:
            continue
        target = start
        while target <= end:
            if target.weekday() == parsed_template.weekday:
                target_week_start = week_start_for(target)
                target_week_end = target_week_start + timedelta(days=6)
                existing = session.exec(
                    select(LiftingWorkout).where(
                        LiftingWorkout.planned_date >= target_week_start,
                        LiftingWorkout.planned_date <= target_week_end,
                        LiftingWorkout.focus == template.focus,
                        LiftingWorkout.status.in_(["planned", "scheduled", "completed"]),
                    )
                ).first()
                if existing is None:
                    workout = LiftingWorkout(
                        workout_template_id=template.id,
                        title=template.name,
                        planned_date=target,
                        planned_duration_minutes=estimate_template_duration(template),
                        focus=template.focus,
                        status="planned",
                        notes="Auto-scheduled from imported workout plan.",
                    )
                    session.add(workout)
                    session.commit()
                    session.refresh(workout)
                    create_lifting_schedule_request(session, workout)
                    created_dates.append(target)
                    summary.upcoming_workouts_scheduled += 1
            target += timedelta(days=1)
    if created_dates:
        try:
            process_pending_requests(session, start_date=min(created_dates), end_date=max(created_dates))
        except Exception as exc:
            summary.warnings.append(f"Upcoming lifting workouts were created, but Planner placement raised: {exc}")


def cell_value(row: tuple[Any, ...], columns: dict[str, int], key: str) -> Any:
    index = columns.get(key)
    if index is None or index >= len(row):
        return None
    return row[index]


def first_non_empty(row: Any) -> str | None:
    for cell in row:
        value = getattr(cell, "value", cell)
        if value not in {None, ""}:
            return str(value).strip()
    return None


def clean_template_title(value: str) -> str:
    title = re.sub(r"\s+", " ", value).strip()
    title = re.sub(r"\s+[—-]\s+Entry$", "", title, flags=re.IGNORECASE)
    return strip_day_prefix(title)


def day_prefix_token(title: str) -> str | None:
    match = DAY_PREFIX_PATTERN.match(title)
    return match.group(1) if match else None


def strip_day_prefix(title: str) -> str:
    match = DAY_PREFIX_PATTERN.match(title)
    if not match:
        return title.strip()
    return match.group(2).strip()


def read_day_name(sheet: Any, columns: dict[str, int]) -> str | None:
    for row in sheet.iter_rows(min_row=1, max_row=min(sheet.max_row or 10, 10), values_only=True):
        first = str(row[0]).strip().lower() if row and row[0] is not None else ""
        if first == "day" and len(row) > 1 and row[1] is not None:
            return str(row[1]).strip()
    return None


def infer_day_name_from_title(title: str) -> str | None:
    value = re.sub(r"\b(mon|monday|tue|tues|tuesday|wed|weds|wednesday|thu|thur|thurs|thursday|fri|friday|sat|saturday|sun|sunday)\b", "", title, flags=re.IGNORECASE)
    value = re.sub(r"\s+[—-]\s+Entry$", "", value, flags=re.IGNORECASE)
    value = value.strip(" —-")
    return value or None


def extract_weekday(value: str) -> int | None:
    for weekday, pattern in WEEKDAY_PATTERNS.items():
        if pattern.search(value):
            return weekday
    return None


def derive_template_focus(name: str) -> str:
    lowered = name.lower()
    if "lower a" in lowered or "squat" in lowered:
        return "lower_a"
    if "lower b" in lowered or "deadlift" in lowered:
        return "lower_b"
    if "upper a" in lowered or ("bench" in lowered and ("heavy" in lowered or "pull" in lowered)):
        return "upper_a"
    if "upper b" in lowered or ("bench" in lowered and ("volume" in lowered or "accessory" in lowered)):
        return "upper_b"
    if re.search(r"\bpush\b", lowered):
        return "push"
    if re.search(r"\bpull\b", lowered):
        return "pull"
    if re.search(r"\blegs?\b", lowered):
        return "legs"
    if re.search(r"\bupper\b", lowered):
        return "upper"
    if re.search(r"\blower\b", lowered):
        return "lower"
    if re.search(r"\bfull\s*body\b", lowered):
        return "full_body"
    if "deadlift" in lowered or "squat" in lowered:
        return "strength"
    if "bench" in lowered and ("volume" in lowered or "accessory" in lowered):
        return "hypertrophy"
    if "bench" in lowered or "pull" in lowered:
        return "strength"
    if "carry" in lowered or "core" in lowered:
        return "conditioning"
    return "other"


def derive_exercise_category(name: str, equipment_type: str | None) -> str:
    lowered = name.lower()
    if equipment_type == "Carry-time" or "carry" in lowered:
        return "conditioning"
    if any(term in lowered for term in ["pallof", "chop", "halo", "windmill", "anti-rotation", "core"]):
        return "core"
    if any(term in lowered for term in ["squat", "deadlift", "bench", "press", "row", "pull-up", "pulldown"]):
        return "compound"
    return "accessory"


def default_rest_seconds_for_exercise(name: str, category: str | None, equipment_type: str | None = None) -> int:
    lowered = name.lower()
    normalized_category = (category or "").lower()
    if equipment_type == "Carry-time" or "conditioning" in normalized_category or "carry" in lowered:
        return 60
    if "compound" in normalized_category or any(term in lowered for term in ["squat", "deadlift", "bench press", "overhead press", "barbell press", "row", "pull-up", "pulldown"]):
        return 180
    return 90


def template_description(name: str, day_name: str | None) -> str:
    pieces = [name]
    if day_name and day_name not in name:
        pieces.append(day_name)
    return "Imported lifting template: " + " · ".join(pieces)


def text_or_none(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def int_or_none(value: Any) -> int | None:
    if value is None or value == "":
        return None
    try:
        return int(round(float(value)))
    except (TypeError, ValueError):
        match = re.search(r"\d+", str(value))
        return int(match.group(0)) if match else None


def float_or_none(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        match = re.search(r"-?\d+(?:\.\d+)?", str(value).replace(",", ""))
        return float(match.group(0)) if match else None


def date_or_none(value: Any) -> date | None:
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    if value in {None, ""}:
        return None
    text = str(value).strip()
    for fmt in ("%Y-%m-%d", "%m/%d/%Y", "%d-%b-%y", "%d-%b-%Y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    return None


def first_present(values: Any) -> Any:
    for value in values:
        if value not in {None, ""}:
            return value
    return None


def modal_int(values: list[int | None]) -> int | None:
    clean = [value for value in values if value is not None]
    if not clean:
        return None
    return Counter(clean).most_common(1)[0][0]


def modal_float(values: list[float | None]) -> float | None:
    clean = [value for value in values if value is not None]
    if not clean:
        return None
    value = Counter(clean).most_common(1)[0][0]
    return int(value) if float(value).is_integer() else value


def reps_from_notes(notes: str | None) -> int | None:
    if not notes:
        return None
    match = re.search(r"[×x]\s*(\d+)(?:\s*[–-]\s*(\d+))?", notes)
    if not match:
        return None
    return int(match.group(2) or match.group(1))


def set_count_from_notes(notes: str | None) -> int | None:
    if not notes:
        return None
    match = re.search(r"(\d+)\s*[×x]\s*\d+", notes)
    return int(match.group(1)) if match else None


def join_notes(equipment_type: str | None, notes: str | None, *, carry_time: bool = False) -> str | None:
    pieces = []
    if carry_time:
        pieces.append("Reps column represents seconds.")
    if equipment_type:
        pieces.append(equipment_type)
    if notes:
        pieces.append(notes)
    return " · ".join(pieces) if pieces else None


def is_suspicious_weight(exercise_name: str, weight: float | None) -> bool:
    if weight is None:
        return False
    lowered = exercise_name.lower()
    return any(term in lowered for term in ["squat", "deadlift", "bench"]) and weight < 50


def estimate_template_duration(template: LiftingWorkoutTemplate) -> int:
    return 60 if template.focus in {"strength", "hypertrophy", "lower_a", "lower_b", "upper_a", "upper_b"} else 45


def duplicate_lifting_workouts_for_focus_week(session: Session, *, focus: str, planned_date: date, keep_id: int | None) -> list[LiftingWorkout]:
    start = week_start_for(planned_date)
    end = start + timedelta(days=6)
    workouts = list(
        session.exec(
            select(LiftingWorkout)
            .where(
                LiftingWorkout.focus == focus,
                LiftingWorkout.planned_date >= start,
                LiftingWorkout.planned_date <= end,
                LiftingWorkout.status.in_(["planned", "scheduled"]),
            )
            .order_by(LiftingWorkout.planned_date, LiftingWorkout.updated_at.desc(), LiftingWorkout.created_at.desc())
        ).all()
    )
    return [workout for workout in workouts if workout.id != keep_id]


def linked_time_block_for_lifting_workout(session: Session, workout: LiftingWorkout) -> TimeBlock | None:
    if workout.planner_time_block_id is not None:
        block = session.get(TimeBlock, workout.planner_time_block_id)
        if block is not None:
            return block
    if workout.id is None:
        return None
    return session.exec(
        select(TimeBlock).where(
            TimeBlock.source_type == "LiftingWorkout",
            TimeBlock.source_id == workout.id,
        )
    ).first()


def linked_time_blocks_for_lifting_workout(session: Session, workout: LiftingWorkout) -> list[TimeBlock]:
    blocks: list[TimeBlock] = []
    seen_ids: set[int] = set()
    if workout.planner_time_block_id is not None:
        block = session.get(TimeBlock, workout.planner_time_block_id)
        if block is not None:
            blocks.append(block)
            if block.id is not None:
                seen_ids.add(block.id)
    if workout.id is None:
        return blocks
    for block in session.exec(
        select(TimeBlock).where(
            TimeBlock.source_type == "LiftingWorkout",
            TimeBlock.source_id == workout.id,
        )
    ).all():
        if block.id is not None and block.id in seen_ids:
            continue
        blocks.append(block)
        if block.id is not None:
            seen_ids.add(block.id)
    return blocks


def append_cancellation_note(notes: str | None, reason: str) -> str:
    if notes and reason in notes:
        return notes
    return f"{notes.rstrip()}\n\n{reason}" if notes else reason


def cancel_lifting_workout_triplet(session: Session, workout: LiftingWorkout, *, reason: str = CANCELLED_DUPLICATE_NOTE) -> None:
    if workout.status != "cancelled":
        workout.status = "cancelled"
        workout.notes = append_cancellation_note(workout.notes, reason)
        workout.updated_at = utc_now()
        session.add(workout)
    if workout.schedule_request_id is not None:
        request = session.get(ScheduleRequest, workout.schedule_request_id)
        if request is not None:
            request.status = "cancelled"
            request.updated_at = utc_now()
            session.add(request)
    for block in linked_time_blocks_for_lifting_workout(session, workout):
        block.status = "cancelled"
        block.updated_at = utc_now()
        session.add(block)


def cancel_current_and_future_template_workouts(session: Session, template: LiftingWorkoutTemplate) -> int:
    if template.id is None:
        return 0
    start = week_start_for(date.today())
    cancelled = 0
    for workout in session.exec(
        select(LiftingWorkout).where(
            LiftingWorkout.workout_template_id == template.id,
            LiftingWorkout.planned_date >= start,
            LiftingWorkout.status.in_(["planned", "scheduled", "skipped"]),
        )
    ).all():
        if workout.status == "cancelled":
            continue
        cancel_lifting_workout_triplet(session, workout, reason=CANCELLED_REPLACED_TEMPLATE_NOTE)
        cancelled += 1
    return cancelled


def archive_seed_default_templates(session: Session) -> int:
    imported_template = session.exec(
        select(LiftingWorkoutTemplate).where(
            LiftingWorkoutTemplate.active == True,  # noqa: E712
            LiftingWorkoutTemplate.name.notin_(list(DEFAULT_TEMPLATE_NAMES)),
        )
    ).first()
    if imported_template is None:
        return 0

    archived = 0
    for template in session.exec(
        select(LiftingWorkoutTemplate).where(
            LiftingWorkoutTemplate.active == True,  # noqa: E712
            LiftingWorkoutTemplate.name.in_(list(DEFAULT_TEMPLATE_NAMES)),
        )
    ).all():
        template.active = False
        template.updated_at = utc_now()
        session.add(template)
        archived += 1
        if template.id is None:
            continue
        for workout in session.exec(
            select(LiftingWorkout).where(
                LiftingWorkout.workout_template_id == template.id,
                LiftingWorkout.status.in_(["planned", "scheduled"]),
            )
        ).all():
            cancel_lifting_workout_triplet(session, workout, reason=CANCELLED_SEED_TEMPLATE_NOTE)
    if archived:
        session.commit()
    return archived


def retire_legacy_seeded_training_routines(session: Session, *, from_date: date | None = None) -> dict[str, int]:
    """Archive only the historic canned training routines and their live blocks.

    These routines were generated before lifting workouts owned their Planner
    blocks. They have no relationship to a ``LiftingWorkout`` and therefore
    must be retired separately when a real plan takes over scheduling.
    """

    cutoff = from_date or week_start_for(date.today())
    legacy_routines = [
        routine
        for routine in session.exec(
            select(Routine).where(
                Routine.category == "training",
                Routine.status == "active",
                Routine.recurrence == "weekly",
            )
        ).all()
        if (routine.title, routine.day_of_week, routine.start_time, routine.end_time) in LEGACY_SEEDED_TRAINING_ROUTINES
    ]
    routine_ids = [routine.id for routine in legacy_routines if routine.id is not None]

    for routine in legacy_routines:
        routine.status = "archived"
        routine.updated_at = utc_now()
        session.add(routine)

    blocks_cancelled = 0
    if routine_ids:
        for block in session.exec(
            select(TimeBlock).where(
                TimeBlock.source_type == "routine",
                TimeBlock.source_id.in_(routine_ids),
                TimeBlock.date >= cutoff,
                TimeBlock.status.in_(["planned", "scheduled"]),
            )
        ).all():
            block.status = "cancelled"
            block.updated_at = utc_now()
            session.add(block)
            blocks_cancelled += 1

    if legacy_routines or blocks_cancelled:
        session.commit()

    return {
        "routines_archived": len(legacy_routines),
        "blocks_cancelled": blocks_cancelled,
    }


def cleanup_duplicate_workouts(session: Session) -> dict[str, int]:
    templates_cleaned = 0
    workouts_cleaned = 0
    blocks_cleaned = 0
    seed_templates_archived = archive_seed_default_templates(session)
    workouts_cancelled = 0
    template_by_id: dict[int, LiftingWorkoutTemplate] = {}
    for template in session.exec(select(LiftingWorkoutTemplate)).all():
        if template.id is not None:
            template_by_id[template.id] = template
        clean_name = clean_template_title(template.name)
        clean_focus = derive_template_focus(clean_name)
        changed = False
        if clean_name != template.name:
            template.name = clean_name
            changed = True
        if clean_focus != "other" and template.focus != clean_focus:
            template.focus = clean_focus
            changed = True
        if changed:
            template.updated_at = utc_now()
            session.add(template)
            templates_cleaned += 1
    session.flush()

    for workout in session.exec(select(LiftingWorkout)).all():
        changed = False
        clean_title = clean_template_title(workout.title)
        if clean_title != workout.title:
            workout.title = clean_title
            changed = True
        template = template_by_id.get(workout.workout_template_id or 0)
        if template is not None:
            if workout.title != template.name:
                workout.title = template.name
                changed = True
            if workout.focus != template.focus:
                workout.focus = template.focus
                changed = True
        if changed:
            workout.updated_at = utc_now()
            session.add(workout)
            workouts_cleaned += 1
    session.flush()

    from .scheduling_hooks import sync_lifting_workout_from_time_block

    for block in session.exec(select(TimeBlock).where(TimeBlock.source_type == "LiftingWorkout")).all():
        if sync_lifting_workout_from_time_block(session, block):
            blocks_cleaned += 1
    session.flush()

    grouped: dict[tuple[date, str], list[LiftingWorkout]] = defaultdict(list)
    for workout in session.exec(select(LiftingWorkout).where(LiftingWorkout.status.in_(["planned", "scheduled"]))).all():
        grouped[(week_start_for(workout.planned_date), workout.focus)].append(workout)
    for workouts in grouped.values():
        if len(workouts) <= 1:
            continue
        keep = max(workouts, key=lambda item: item.updated_at or item.created_at)
        for workout in workouts:
            if workout.id == keep.id:
                continue
            cancel_lifting_workout_triplet(session, workout, reason=CANCELLED_DUPLICATE_NOTE)
            workouts_cancelled += 1
    session.commit()
    return {
        "templates_cleaned": templates_cleaned,
        "workouts_cleaned": workouts_cleaned,
        "blocks_cleaned": blocks_cleaned,
        "seed_templates_archived": seed_templates_archived,
        "workouts_cancelled": workouts_cancelled,
    }
