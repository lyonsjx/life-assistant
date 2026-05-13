from __future__ import annotations

from fastapi import APIRouter, Depends, Query
from sqlmodel import Session

from ..database import get_session
from .schemas import GlobalSearchResponse
from .service import search_all


router = APIRouter(prefix="/search", tags=["search"])


@router.get("", response_model=GlobalSearchResponse)
def global_search(
    q: str = Query(default="", max_length=160),
    limit: int = Query(default=60, ge=1, le=200),
    session: Session = Depends(get_session),
) -> GlobalSearchResponse:
    return search_all(session, q, limit=limit)


@router.get("/suggestions", response_model=GlobalSearchResponse)
def search_suggestions(
    q: str = Query(default="", max_length=160),
    session: Session = Depends(get_session),
) -> GlobalSearchResponse:
    return search_all(session, q, limit=12)

