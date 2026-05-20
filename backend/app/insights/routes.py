from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
import json

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlmodel import Session, select

from ..core.feature_flags import is_feature_enabled
from ..database import get_session
from ..models import (
    ActionItemRead,
    Insight,
    InsightRead,
    InsightRule,
    InsightRuleRead,
    InsightRuleUpdate,
    InsightRun,
    InsightRunRead,
    ReviewItemRead,
    TrendMetric,
    TrendMetricRead,
)
from ..scheduling.time_utils import week_start_for
from .ai_runner import AI_WEEKLY_RUN_TYPE, run_ai_weekly_insights
from .engine import active_insights, create_action_from_insight, create_review_from_insight, dismiss_insight, resolve_insight, run_insights
from .rules import seed_default_insight_rules, update_insight_rule
from .trends import recalculate_trend_metrics


router = APIRouter(prefix="/insights", tags=["insights"])


def insight_or_404(session: Session, insight_id: int) -> Insight:
    insight = session.get(Insight, insight_id)
    if insight is None:
        raise HTTPException(status_code=404, detail="Insight not found")
    return insight


def rule_or_404(session: Session, rule_id: int) -> InsightRule:
    rule = session.get(InsightRule, rule_id)
    if rule is None:
        raise HTTPException(status_code=404, detail="Insight rule not found")
    return rule


def _aware(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


def _ai_run_week_start(run: InsightRun) -> date | None:
    if not run.notes:
        return None
    try:
        notes = json.loads(run.notes)
    except json.JSONDecodeError:
        return None
    value = notes.get("week_start") if isinstance(notes, dict) else None
    if not isinstance(value, str):
        return None
    try:
        return date.fromisoformat(value)
    except ValueError:
        return None


def _recent_ai_weekly_run(session: Session, week_start: date) -> InsightRun | None:
    cutoff = datetime.now(timezone.utc) - timedelta(hours=6)
    runs = list(session.exec(select(InsightRun).where(InsightRun.run_type == AI_WEEKLY_RUN_TYPE).order_by(InsightRun.created_at.desc()).limit(20)).all())
    for run in runs:
        if _ai_run_week_start(run) != week_start:
            continue
        timestamp = run.finished_at or run.started_at or run.created_at
        if timestamp and _aware(timestamp) >= cutoff:
            return run
    return None


@router.get("", response_model=list[InsightRead])
def list_insights(
    status_filter: str | None = Query(default=None),
    source_module: str | None = None,
    severity: str | None = None,
    limit: int = Query(default=100, ge=1, le=500),
    session: Session = Depends(get_session),
) -> list[Insight]:
    statement = select(Insight)
    if status_filter:
        statement = statement.where(Insight.status == status_filter)
    if source_module:
        statement = statement.where(Insight.source_module == source_module)
    if severity:
        statement = statement.where(Insight.severity == severity)
    return list(session.exec(statement.order_by(Insight.created_at.desc()).limit(limit)).all())


@router.get("/active", response_model=list[InsightRead])
def list_active_insights(source_module: str | None = None, limit: int = Query(default=50, ge=1, le=200), session: Session = Depends(get_session)) -> list[Insight]:
    return active_insights(session, source_module=source_module, limit=limit)


@router.get("/rules", response_model=list[InsightRuleRead])
def list_rules(session: Session = Depends(get_session)) -> list[InsightRule]:
    seed_default_insight_rules(session)
    return list(session.exec(select(InsightRule).order_by(InsightRule.source_module, InsightRule.key)).all())


@router.patch("/rules/{rule_id}", response_model=InsightRuleRead)
def patch_rule(rule_id: int, update: InsightRuleUpdate, session: Session = Depends(get_session)) -> InsightRule:
    return update_insight_rule(session, rule_or_404(session, rule_id), update)


@router.post("/rules/seed-defaults", response_model=list[InsightRuleRead])
def seed_rules(session: Session = Depends(get_session)) -> list[InsightRule]:
    seed_default_insight_rules(session)
    return list(session.exec(select(InsightRule).order_by(InsightRule.source_module, InsightRule.key)).all())


@router.get("/trends", response_model=list[TrendMetricRead])
def list_trends(
    metric_key: str | None = None,
    source_module: str | None = None,
    window: str | None = None,
    limit: int = Query(default=250, ge=1, le=1000),
    session: Session = Depends(get_session),
) -> list[TrendMetric]:
    statement = select(TrendMetric)
    if metric_key:
        statement = statement.where(TrendMetric.metric_key == metric_key)
    if source_module:
        statement = statement.where(TrendMetric.source_module == source_module)
    if window:
        statement = statement.where(TrendMetric.window == window)
    return list(session.exec(statement.order_by(TrendMetric.date.desc(), TrendMetric.created_at.desc()).limit(limit)).all())


@router.get("/trends/{metric_key}", response_model=list[TrendMetricRead])
def get_trend(metric_key: str, limit: int = Query(default=120, ge=1, le=1000), session: Session = Depends(get_session)) -> list[TrendMetric]:
    return list(session.exec(select(TrendMetric).where(TrendMetric.metric_key == metric_key).order_by(TrendMetric.date.desc()).limit(limit)).all())


@router.post("/trends/recalculate", response_model=list[TrendMetricRead])
def recalculate_trends(
    start_date: date | None = None,
    end_date: date | None = None,
    session: Session = Depends(get_session),
) -> list[TrendMetric]:
    return recalculate_trend_metrics(session, start_date=start_date, end_date=end_date)


@router.get("/runs", response_model=list[InsightRunRead])
def list_runs(limit: int = Query(default=100, ge=1, le=500), session: Session = Depends(get_session)) -> list[InsightRun]:
    return list(session.exec(select(InsightRun).order_by(InsightRun.created_at.desc()).limit(limit)).all())


@router.get("/runs/{run_id}", response_model=InsightRunRead)
def get_run(run_id: int, session: Session = Depends(get_session)) -> InsightRun:
    run = session.get(InsightRun, run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="Insight run not found")
    return run


@router.post("/run", response_model=InsightRunRead, status_code=status.HTTP_201_CREATED)
def run_all_insights(start_date: date | None = None, end_date: date | None = None, session: Session = Depends(get_session)) -> InsightRun:
    return run_insights(session, run_type="full", start_date=start_date, end_date=end_date)


@router.post("/run-today", response_model=InsightRunRead, status_code=status.HTTP_201_CREATED)
def run_today_insights(target_date: date | None = Query(default=None, alias="date"), session: Session = Depends(get_session)) -> InsightRun:
    return run_insights(session, run_type="today", start_date=target_date or date.today(), end_date=target_date or date.today())


@router.post("/run-weekly", response_model=InsightRunRead, status_code=status.HTTP_201_CREATED)
def run_weekly_insights(week_start: date | None = None, session: Session = Depends(get_session)) -> InsightRun:
    return run_insights(session, run_type="weekly", start_date=week_start or date.today())


@router.post("/run-ai-weekly")
def run_ai_weekly(week_start: date | None = None, session: Session = Depends(get_session)) -> dict:
    if not is_feature_enabled(session, "ai_insights_enabled", default=False):
        raise HTTPException(status_code=403, detail="AI insights are disabled. Enable ai_insights_enabled in Settings > Feature Flags to run them.")

    start = week_start_for(week_start or date.today())
    recent = _recent_ai_weekly_run(session, start)
    if recent is not None:
        timestamp = recent.finished_at or recent.started_at or recent.created_at
        next_available = _aware(timestamp) + timedelta(hours=6)
        return {
            "skipped": True,
            "next_available_at": next_available.isoformat(),
            "last_run_id": recent.id,
        }

    run = run_ai_weekly_insights(session, week_start=start)
    payload = InsightRunRead.model_validate(run).model_dump(mode="json")
    payload["skipped"] = False
    return payload


@router.get("/{insight_id}", response_model=InsightRead)
def get_insight(insight_id: int, session: Session = Depends(get_session)) -> Insight:
    return insight_or_404(session, insight_id)


@router.post("/{insight_id}/dismiss", response_model=InsightRead)
def dismiss(insight_id: int, session: Session = Depends(get_session)) -> Insight:
    return dismiss_insight(session, insight_or_404(session, insight_id))


@router.post("/{insight_id}/resolve", response_model=InsightRead)
def resolve(insight_id: int, session: Session = Depends(get_session)) -> Insight:
    return resolve_insight(session, insight_or_404(session, insight_id))


@router.post("/{insight_id}/create-action", response_model=ActionItemRead)
def create_action(insight_id: int, session: Session = Depends(get_session)):
    return create_action_from_insight(session, insight_or_404(session, insight_id))


@router.post("/{insight_id}/create-review-item", response_model=ReviewItemRead)
def create_review(insight_id: int, session: Session = Depends(get_session)):
    return create_review_from_insight(session, insight_or_404(session, insight_id))
