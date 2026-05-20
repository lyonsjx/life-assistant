from __future__ import annotations

from collections import Counter, defaultdict
from datetime import date, datetime, timedelta
import json
import os
from typing import Any

from pydantic import BaseModel, Field, ValidationError, field_validator
from sqlmodel import Session, select

from ..assistant.context_builder import build_context
from ..assistant.openai_client import generate_ai_response
from ..assistant.safety import scrub_secrets
from ..models import (
    DailyCheckIn,
    FinanceImportRun,
    GarminDailyStepMetric,
    GarminSleepMetric,
    GroceryList,
    HouseworkSupply,
    Insight,
    InsightRun,
    LiftingWorkout,
    MealPlan,
    PantryItem,
    Recipe,
    ReviewItem,
    RunningWorkout,
    ScheduleConflict,
    ScheduleRequest,
    TimeBlock,
    Transaction,
    TransactionCategory,
    utc_now,
)


AI_WEEKLY_PROMPT_VERSION = "ai-weekly-insights-v1"
AI_WEEKLY_RUN_TYPE = "ai_weekly"

AI_WEEKLY_INSIGHTS_PROMPT = """You are the optional Life Assistant weekly pattern finder.
Return only JSON matching:
{"hypotheses": [{"title": string, "description": string, "severity": "info", "source_module": "ai_insights", "confidence_score": number, "evidence_keys": [string]}]}.
Only describe cross-module patterns supported by the provided evidence.
Do not invent events, diagnoses, advice, dollar details, or missing records.
If evidence is weak, ambiguous, or only supports a deterministic one-module warning, return {"hypotheses": []}.
Return hypotheses only; deterministic rules own warnings and critical alerts.
Use only evidence_keys that are present in the weekly evidence bundle.
Do not include secrets, tokens, credentials, raw finance rows, raw Garmin JSON, raw environment values, or markdown."""


class AIInsightHypothesis(BaseModel):
    title: str = Field(min_length=3, max_length=200)
    description: str = Field(min_length=10, max_length=1000)
    severity: str = Field(default="info", max_length=40)
    source_module: str = Field(default="ai_insights", max_length=80)
    confidence_score: float = Field(default=0.6, ge=0, le=1)
    evidence_keys: list[str] = Field(default_factory=list, max_length=8)

    @field_validator("evidence_keys", mode="before")
    @classmethod
    def normalize_evidence_keys(cls, value: Any) -> list[str]:
        if not isinstance(value, list):
            return []
        normalized: list[str] = []
        for item in value:
            if isinstance(item, str):
                normalized.append(item)
            elif isinstance(item, dict) and isinstance(item.get("key"), str):
                normalized.append(item["key"])
        return normalized[:8]


class AIInsightResponse(BaseModel):
    hypotheses: list[AIInsightHypothesis] = Field(default_factory=list, max_length=8)


def _json_dumps(value: Any) -> str:
    return json.dumps(value, default=str, sort_keys=True)


def _run_notes(*, week_start: date, model: str, status: str = "completed") -> str:
    return _json_dumps(
        {
            "runner": "ai_weekly_insights",
            "prompt_version": AI_WEEKLY_PROMPT_VERSION,
            "model": model,
            "week_start": week_start.isoformat(),
            "status": status,
        }
    )


def _json_ready(value: Any) -> Any:
    if isinstance(value, (date, datetime)):
        return value.isoformat()
    if isinstance(value, dict):
        return {str(key): _json_ready(item) for key, item in value.items()}
    if isinstance(value, list):
        return [_json_ready(item) for item in value]
    if isinstance(value, tuple):
        return [_json_ready(item) for item in value]
    return value


def _add_evidence(evidence: dict[str, dict[str, Any]], key: str, value: Any, *, source: str) -> None:
    evidence[key] = {"source": source, "key": key, "value": _json_ready(value)}


def _average(values: list[float]) -> float | None:
    return round(sum(values) / len(values), 2) if values else None


def _weekly_evidence(session: Session, week_start: date, week_end: date) -> dict[str, dict[str, Any]]:
    evidence: dict[str, dict[str, Any]] = {}

    blocks = list(session.exec(select(TimeBlock).where(TimeBlock.date >= week_start, TimeBlock.date <= week_end)).all())
    by_category = Counter(block.category or "other" for block in blocks)
    by_status = Counter(block.status or "unknown" for block in blocks)
    by_day_status: dict[str, Counter[str]] = defaultdict(Counter)
    for block in blocks:
        by_day_status[block.date.isoformat()][block.status or "unknown"] += 1
    _add_evidence(evidence, "planner.blocks_by_category", dict(by_category), source="planner")
    _add_evidence(evidence, "planner.blocks_by_status", dict(by_status), source="planner")
    _add_evidence(evidence, "planner.blocks_by_day_status", {day: dict(counts) for day, counts in by_day_status.items()}, source="planner")

    requests = list(session.exec(select(ScheduleRequest).where(ScheduleRequest.created_at >= datetime.combine(week_start, datetime.min.time()))).all())
    _add_evidence(evidence, "planner.pending_schedule_requests", len([item for item in requests if item.status == "pending"]), source="planner")
    conflicts = list(session.exec(select(ScheduleConflict).where(ScheduleConflict.date >= week_start, ScheduleConflict.date <= week_end)).all())
    _add_evidence(evidence, "planner.conflicts_by_severity", dict(Counter(item.severity or "unknown" for item in conflicts)), source="planner")

    runs = list(session.exec(select(RunningWorkout).where(RunningWorkout.planned_date >= week_start, RunningWorkout.planned_date <= week_end)).all())
    lifts = list(session.exec(select(LiftingWorkout).where(LiftingWorkout.planned_date >= week_start, LiftingWorkout.planned_date <= week_end)).all())
    fitness_status = Counter([item.status or "unknown" for item in runs] + [item.status or "unknown" for item in lifts])
    _add_evidence(evidence, "fitness.sessions_by_status", dict(fitness_status), source="fitness")
    _add_evidence(evidence, "fitness.session_count", len(runs) + len(lifts), source="fitness")

    sleep_rows = list(session.exec(select(GarminSleepMetric).where(GarminSleepMetric.sleep_date >= week_start, GarminSleepMetric.sleep_date <= week_end)).all())
    sleep_hours = [row.duration_seconds / 3600 for row in sleep_rows if row.duration_seconds is not None]
    _add_evidence(evidence, "garmin.average_sleep_hours", _average(sleep_hours), source="garmin")
    steps_rows = list(session.exec(select(GarminDailyStepMetric).where(GarminDailyStepMetric.date >= week_start, GarminDailyStepMetric.date <= week_end)).all())
    _add_evidence(evidence, "garmin.average_steps", _average([float(row.steps) for row in steps_rows if row.steps is not None]), source="garmin")

    checkins = list(session.exec(select(DailyCheckIn).where(DailyCheckIn.date >= week_start, DailyCheckIn.date <= week_end)).all())
    _add_evidence(evidence, "checkins.average_mood", _average([float(item.mood_score) for item in checkins if item.mood_score is not None]), source="today")
    _add_evidence(evidence, "checkins.average_energy", _average([float(item.energy_score) for item in checkins if item.energy_score is not None]), source="today")
    _add_evidence(evidence, "checkins.average_sleep_quality", _average([float(item.sleep_quality_score) for item in checkins if item.sleep_quality_score is not None]), source="today")

    categories = {item.id: item.name for item in session.exec(select(TransactionCategory)).all()}
    transactions = list(session.exec(select(Transaction).where(Transaction.date >= week_start, Transaction.date <= week_end)).all())
    totals: dict[str, float] = defaultdict(float)
    for transaction in transactions:
        totals[categories.get(transaction.category_id, "uncategorized")] += transaction.amount
    _add_evidence(evidence, "finance.category_totals", {name: round(total, 2) for name, total in totals.items()}, source="finance")
    _add_evidence(evidence, "finance.unreviewed_transactions", len([item for item in transactions if not item.reviewed]), source="finance")
    recent_imports = list(session.exec(select(FinanceImportRun).where(FinanceImportRun.started_at >= datetime.combine(week_start, datetime.min.time()))).all())
    _add_evidence(evidence, "finance.imports_by_status", dict(Counter(item.status or "unknown" for item in recent_imports)), source="finance")

    _add_evidence(evidence, "meals.meal_plans", len(session.exec(select(MealPlan).where(MealPlan.week_start_date >= week_start, MealPlan.week_start_date <= week_end)).all()), source="meals")
    _add_evidence(evidence, "meals.grocery_lists", len(session.exec(select(GroceryList).where(GroceryList.week_start_date >= week_start, GroceryList.week_start_date <= week_end)).all()), source="meals")
    _add_evidence(evidence, "meals.recipe_library_count", len(session.exec(select(Recipe).where(Recipe.active == True)).all()), source="meals")  # noqa: E712
    supplies = list(session.exec(select(HouseworkSupply).where(HouseworkSupply.active == True)).all())  # noqa: E712
    pantry_items = list(session.exec(select(PantryItem).where(PantryItem.active == True)).all())  # noqa: E712
    low_supplies = [
        item
        for item in supplies
        if item.low_stock_threshold is not None and item.quantity is not None and item.quantity <= item.low_stock_threshold
    ]
    low_pantry = [
        item
        for item in pantry_items
        if item.low_stock_threshold is not None and item.quantity is not None and item.quantity <= item.low_stock_threshold
    ]
    _add_evidence(evidence, "housework.low_stock_supplies", len(low_supplies), source="housework")
    _add_evidence(evidence, "meals.low_stock_pantry_items", len(low_pantry), source="meals")
    _add_evidence(evidence, "review.open_items", len(session.exec(select(ReviewItem).where(ReviewItem.status == "open")).all()), source="review")
    return evidence


def _valid_hypotheses(response: dict[str, Any], evidence: dict[str, dict[str, Any]]) -> list[AIInsightHypothesis]:
    try:
        validated = AIInsightResponse.model_validate(response)
    except ValidationError:
        return []
    valid_keys = set(evidence)
    result: list[AIInsightHypothesis] = []
    for hypothesis in validated.hypotheses:
        keys = [key for key in hypothesis.evidence_keys if key in valid_keys]
        if not keys:
            continue
        hypothesis.evidence_keys = keys
        result.append(hypothesis)
    return result


def run_ai_weekly_insights(session: Session, *, week_start: date) -> InsightRun:
    week_end = week_start + timedelta(days=6)
    model = os.environ.get("AI_ASSISTANT_MODEL") or "gpt-4.1-mini"
    run = InsightRun(run_type=AI_WEEKLY_RUN_TYPE, status="running", started_at=utc_now(), notes=_run_notes(week_start=week_start, model=model))
    session.add(run)
    session.commit()
    session.refresh(run)

    try:
        context = build_context(session, target_date=week_start, mode="weekly")
        evidence = _weekly_evidence(session, week_start, week_end)
        prompt_payload = {
            "task": "Find cautious weekly cross-module hypotheses for Life Assistant.",
            "week_start": week_start.isoformat(),
            "week_end": week_end.isoformat(),
            "evidence_keys": list(evidence),
            "weekly_context": context,
            "weekly_evidence": list(evidence.values()),
        }
        ai_response = generate_ai_response(
            user_text="Generate optional AI weekly insight hypotheses from the supplied weekly evidence.",
            context=scrub_secrets(prompt_payload),
            model=model,
            system_prompt=AI_WEEKLY_INSIGHTS_PROMPT,
        )
        hypotheses = _valid_hypotheses(ai_response, evidence)
    except RuntimeError as exc:
        if "OPENAI_API_KEY" not in str(exc) and "openai Python package" not in str(exc):
            run.status = "failed"
            run.error_message = str(exc)[:4000]
        else:
            run.status = "completed"
            run.error_message = "OpenAI is not configured; AI insights were skipped."
        run.finished_at = utc_now()
        run.updated_at = utc_now()
        run.notes = _run_notes(week_start=week_start, model=model, status=run.status)
        session.add(run)
        session.commit()
        session.refresh(run)
        return run
    except Exception as exc:
        run.status = "failed"
        run.error_message = str(exc)[:4000]
        run.finished_at = utc_now()
        run.updated_at = utc_now()
        run.notes = _run_notes(week_start=week_start, model=model, status="failed")
        session.add(run)
        session.commit()
        session.refresh(run)
        return run

    created = 0
    for hypothesis in hypotheses:
        cited_evidence = [evidence[key] for key in hypothesis.evidence_keys]
        insight = Insight(
            title=hypothesis.title,
            description=hypothesis.description,
            insight_type="hypothesis",
            source_module="ai_insights",
            severity="info",
            status="active",
            related_object_type="ai_weekly_hypothesis",
            related_object_id=run.id,
            action_label="Review pattern",
            action_url="/insights",
            confidence_score=max(0.0, min(1.0, hypothesis.confidence_score)),
            data_start_date=week_start,
            data_end_date=week_end,
            raw_context_json=_json_dumps({"prompt_version": AI_WEEKLY_PROMPT_VERSION, "evidence_keys": hypothesis.evidence_keys}),
            evidence_json=cited_evidence,
        )
        session.add(insight)
        created += 1

    run.status = "completed"
    run.insights_created = created
    run.finished_at = utc_now()
    run.updated_at = utc_now()
    run.notes = _run_notes(week_start=week_start, model=model, status="completed")
    if created == 0 and run.error_message is None:
        run.error_message = None
    session.add(run)
    session.commit()
    session.refresh(run)
    return run
