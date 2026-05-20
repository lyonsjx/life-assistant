from __future__ import annotations

from dataclasses import dataclass
from difflib import SequenceMatcher
from typing import Any

from sqlmodel import Session, select

from ..models import ActionItem, FinancialAccount, MealPlan, Recipe, ScheduleRequest, TimeBlock, TransactionCategory


@dataclass(frozen=True)
class ResolvedReference:
    kind: str
    id: int
    label: str
    score: float
    alternatives: list[dict[str, Any]]


def _score(query: str, label: str) -> float:
    q = query.strip().lower()
    l = label.strip().lower()
    if not q or not l:
        return 0
    if q == l:
        return 1
    if l.startswith(q) or q.startswith(l):
        return 0.9
    if q in l or l in q:
        return 0.82
    q_tokens = set(q.replace("-", " ").replace("_", " ").split())
    l_tokens = set(l.replace("-", " ").replace("_", " ").split())
    overlap = len(q_tokens & l_tokens) / max(1, len(q_tokens | l_tokens))
    return max(overlap * 0.75, SequenceMatcher(None, q, l).ratio() * 0.7)


def _candidates(session: Session, kind: str) -> list[tuple[int, str]]:
    if kind == "meal_plan":
        rows = session.exec(select(MealPlan).order_by(MealPlan.week_start_date.desc(), MealPlan.created_at.desc())).all()
        return [(row.id, row.name) for row in rows if row.id is not None]
    if kind == "recipe":
        rows = session.exec(select(Recipe).where(Recipe.active == True).order_by(Recipe.title)).all()  # noqa: E712
        return [(row.id, row.title) for row in rows if row.id is not None]
    if kind == "financial_account":
        rows = session.exec(select(FinancialAccount).where(FinancialAccount.active == True).order_by(FinancialAccount.name)).all()  # noqa: E712
        return [(row.id, f"{row.name} {row.institution or ''}".strip()) for row in rows if row.id is not None]
    if kind == "transaction_category":
        rows = session.exec(select(TransactionCategory).where(TransactionCategory.active == True).order_by(TransactionCategory.name)).all()  # noqa: E712
        return [(row.id, row.name) for row in rows if row.id is not None]
    if kind == "schedule_request":
        rows = session.exec(select(ScheduleRequest).order_by(ScheduleRequest.created_at.desc())).all()
        return [(row.id, row.title) for row in rows if row.id is not None]
    if kind == "time_block":
        rows = session.exec(select(TimeBlock).where(TimeBlock.status.notin_(["cancelled", "archived"])).order_by(TimeBlock.date.desc(), TimeBlock.start_time.desc())).all()
        return [(row.id, f"{row.title} {row.category}".strip()) for row in rows if row.id is not None]
    if kind == "action_item":
        rows = session.exec(select(ActionItem).order_by(ActionItem.created_at.desc())).all()
        return [(row.id, row.title) for row in rows if row.id is not None]
    return []


def resolve_named_reference(session: Session, kind: str, query: str) -> ResolvedReference | None:
    ranked = sorted(
        ((identifier, label, _score(query, label)) for identifier, label in _candidates(session, kind)),
        key=lambda item: (-item[2], item[1].lower()),
    )
    ranked = [item for item in ranked if item[2] >= 0.35]
    if not ranked:
        return None
    top = ranked[0]
    alternatives = [{"id": identifier, "label": label, "score": round(score, 3)} for identifier, label, score in ranked[1:4]]
    return ResolvedReference(kind=kind, id=top[0], label=top[1], score=round(top[2], 3), alternatives=alternatives)
