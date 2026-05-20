from __future__ import annotations

from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlmodel import Session

from ..database import get_session
from ..models import (
    DailyCheckIn,
    DailyCheckInCreate,
    DailyCheckInRead,
    DailyCheckInUpdate,
    DailyCloseout,
    DailyCloseoutCreate,
    DailyCloseoutRead,
    DailyCloseoutUpdate,
    DailyBriefingRead,
    DashboardWeeklyReviewSummary,
    TodayDashboardSummary,
    WeeklyReview,
    WeeklyReviewCreate,
    WeeklyReviewGenerateRequest,
    WeeklyReviewRead,
    WeeklyReviewSetupRequest,
    WeeklyReviewSetupSummary,
    WeeklyReviewUpdate,
    utc_now,
)
from .daily_briefing import get_or_generate_daily_briefing
from .today_service import get_today_dashboard
from .weekly_review_service import complete_weekly_review, generate_weekly_review_summary, get_or_create_weekly_review, get_weekly_review_dashboard, setup_next_week


router = APIRouter(prefix="/dashboard", tags=["dashboard"])


def checkin_or_404(session: Session, checkin_id: int) -> DailyCheckIn:
    checkin = session.get(DailyCheckIn, checkin_id)
    if checkin is None:
        raise HTTPException(status_code=404, detail="Daily check-in not found")
    return checkin


def closeout_or_404(session: Session, closeout_id: int) -> DailyCloseout:
    closeout = session.get(DailyCloseout, closeout_id)
    if closeout is None:
        raise HTTPException(status_code=404, detail="Daily closeout not found")
    return closeout


def review_or_404(session: Session, review_id: int) -> WeeklyReview:
    review = session.get(WeeklyReview, review_id)
    if review is None:
        raise HTTPException(status_code=404, detail="Weekly review not found")
    return review


@router.get("/today", response_model=TodayDashboardSummary)
def today_dashboard(target_date: date | None = Query(default=None, alias="date"), session: Session = Depends(get_session)) -> TodayDashboardSummary:
    return get_today_dashboard(session, target_date or date.today())


@router.get("/daily-briefing", response_model=DailyBriefingRead)
def daily_briefing(
    target_date: date | None = Query(default=None, alias="date"),
    refresh: bool = False,
    session: Session = Depends(get_session),
) -> DailyBriefingRead:
    return get_or_generate_daily_briefing(session, target_date or date.today(), refresh=refresh)


@router.get("/weekly-review", response_model=DashboardWeeklyReviewSummary)
def weekly_review_dashboard(week_start: date | None = None, session: Session = Depends(get_session)) -> DashboardWeeklyReviewSummary:
    return get_weekly_review_dashboard(session, week_start or date.today())


@router.post("/daily-check-in", response_model=DailyCheckInRead, status_code=status.HTTP_201_CREATED)
def create_daily_check_in(checkin: DailyCheckInCreate, session: Session = Depends(get_session)) -> DailyCheckIn:
    db_checkin = DailyCheckIn.model_validate(checkin)
    if db_checkin.completed_at is None:
        db_checkin.completed_at = utc_now()
    session.add(db_checkin)
    session.commit()
    session.refresh(db_checkin)
    return db_checkin


@router.patch("/daily-check-in/{checkin_id}", response_model=DailyCheckInRead)
def patch_daily_check_in(checkin_id: int, update: DailyCheckInUpdate, session: Session = Depends(get_session)) -> DailyCheckIn:
    checkin = checkin_or_404(session, checkin_id)
    for key, value in update.model_dump(exclude_unset=True).items():
        setattr(checkin, key, value)
    checkin.updated_at = utc_now()
    session.add(checkin)
    session.commit()
    session.refresh(checkin)
    return checkin


@router.post("/daily-closeout", response_model=DailyCloseoutRead, status_code=status.HTTP_201_CREATED)
def create_daily_closeout(closeout: DailyCloseoutCreate, session: Session = Depends(get_session)) -> DailyCloseout:
    db_closeout = DailyCloseout.model_validate(closeout)
    if db_closeout.completed_at is None:
        db_closeout.completed_at = utc_now()
    session.add(db_closeout)
    session.commit()
    session.refresh(db_closeout)
    return db_closeout


@router.patch("/daily-closeout/{closeout_id}", response_model=DailyCloseoutRead)
def patch_daily_closeout(closeout_id: int, update: DailyCloseoutUpdate, session: Session = Depends(get_session)) -> DailyCloseout:
    closeout = closeout_or_404(session, closeout_id)
    for key, value in update.model_dump(exclude_unset=True).items():
        setattr(closeout, key, value)
    closeout.updated_at = utc_now()
    session.add(closeout)
    session.commit()
    session.refresh(closeout)
    return closeout


@router.post("/weekly-review", response_model=WeeklyReviewRead, status_code=status.HTTP_201_CREATED)
def create_dashboard_weekly_review(review: WeeklyReviewCreate, session: Session = Depends(get_session)) -> WeeklyReview:
    week_start = review.week_start or review.week_start_date or date.today()
    week_review = WeeklyReview.model_validate(review, update={"week_start": week_start, "week_start_date": review.week_start_date or week_start})
    if week_review.week_end_date is None:
        week_review.week_end_date = week_start + timedelta(days=6)
    session.add(week_review)
    session.commit()
    session.refresh(week_review)
    return week_review


@router.patch("/weekly-review/{review_id}", response_model=WeeklyReviewRead)
def patch_dashboard_weekly_review(review_id: int, update: WeeklyReviewUpdate, session: Session = Depends(get_session)) -> WeeklyReview:
    review = review_or_404(session, review_id)
    for key, value in update.model_dump(exclude_unset=True).items():
        setattr(review, key, value)
    if update.week_start is not None and review.week_start_date is None:
        review.week_start_date = update.week_start
    review.updated_at = utc_now()
    session.add(review)
    session.commit()
    session.refresh(review)
    return review


@router.post("/weekly-review/{review_id}/complete", response_model=WeeklyReviewRead)
def complete_dashboard_weekly_review(review_id: int, session: Session = Depends(get_session)) -> WeeklyReview:
    return complete_weekly_review(session, review_or_404(session, review_id))


@router.post("/weekly-review/generate-summary", response_model=WeeklyReviewRead)
def generate_dashboard_weekly_review_summary(request: WeeklyReviewGenerateRequest | None = None, session: Session = Depends(get_session)) -> WeeklyReview:
    return generate_weekly_review_summary(session, request.week_start if request and request.week_start else date.today())


@router.post("/weekly-review/setup-next-week", response_model=WeeklyReviewSetupSummary)
def setup_next_week_endpoint(request: WeeklyReviewSetupRequest | None = None, session: Session = Depends(get_session)) -> WeeklyReviewSetupSummary:
    base_week = request.week_start if request and request.week_start else date.today()
    return setup_next_week(session, base_week + timedelta(days=7))
