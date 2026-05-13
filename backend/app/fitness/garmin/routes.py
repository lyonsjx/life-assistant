from __future__ import annotations

from datetime import date, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlmodel import Session, select

from ...core.feature_flags import is_feature_enabled
from ...database import get_session
from ...models import (
    GarminActivityImport,
    GarminActivityImportRead,
    GarminBodyBatteryMetric,
    GarminBodyBatteryMetricRead,
    GarminBodyMetric,
    GarminBodyMetricRead,
    GarminConnectRequest,
    GarminDailyHealthMetric,
    GarminDailyHealthMetricRead,
    GarminDailyStepMetric,
    GarminDailyStepMetricRead,
    GarminDeviceSummary,
    GarminDeviceSummaryRead,
    GarminHRVMetric,
    GarminHRVMetricRead,
    GarminIntegrationRead,
    GarminRecoveryMetric,
    GarminRecoveryMetricRead,
    GarminSleepMetric,
    GarminSleepMetricRead,
    GarminStatus,
    GarminStressMetric,
    GarminStressMetricRead,
    GarminSummary,
    GarminSyncRun,
    GarminSyncRunRead,
    GarminVO2MaxMetric,
    GarminVO2MaxMetricRead,
)
from .client import GarminAuthError, GarminClientError, package_available
from .sync import (
    clear_garmin_session,
    connect_garmin,
    disconnect_garmin,
    garmin_summary,
    get_or_create_integration,
    sync_category,
)


router = APIRouter(prefix="/garmin", tags=["fitness-garmin"])


def require_garmin_feature(session: Session) -> None:
    if not is_feature_enabled(session, "garmin_connect_import_enabled", default=False):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Garmin Connect import is disabled. Enable garmin_connect_import_enabled in Feature Flags first.",
        )


@router.get("/status", response_model=GarminStatus)
def garmin_status(session: Session = Depends(get_session)) -> GarminStatus:
    integration = get_or_create_integration(session)
    last_run = session.exec(select(GarminSyncRun).order_by(GarminSyncRun.created_at.desc())).first()
    return GarminStatus(
        integration=integration,
        feature_enabled=is_feature_enabled(session, "garmin_connect_import_enabled", default=False),
        package_available=package_available(),
        last_sync_run=last_run,
    )


@router.post("/connect", response_model=GarminIntegrationRead)
def connect(request: GarminConnectRequest | None = None, session: Session = Depends(get_session)):
    require_garmin_feature(session)
    try:
        return connect_garmin(
            session,
            email=request.email if request else None,
            password=request.password if request else None,
            store_session=request.store_session if request else True,
        )
    except (GarminAuthError, GarminClientError) as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/disconnect", response_model=GarminIntegrationRead)
def disconnect(session: Session = Depends(get_session)):
    return disconnect_garmin(session)


@router.post("/clear-session", response_model=GarminIntegrationRead)
def clear_session(session: Session = Depends(get_session)):
    return clear_garmin_session(session)


def sync_endpoint(sync_type: str, request: GarminConnectRequest | None, session: Session) -> GarminSyncRun:
    require_garmin_feature(session)
    return sync_category(session, sync_type, email=request.email if request else None, password=request.password if request else None)


@router.post("/sync", response_model=GarminSyncRunRead)
def sync_all(request: GarminConnectRequest | None = None, session: Session = Depends(get_session)) -> GarminSyncRun:
    return sync_endpoint("all", request, session)


@router.post("/sync/activities", response_model=GarminSyncRunRead)
def sync_activities(request: GarminConnectRequest | None = None, session: Session = Depends(get_session)) -> GarminSyncRun:
    return sync_endpoint("activities", request, session)


@router.post("/sync/daily-steps", response_model=GarminSyncRunRead)
def sync_daily_steps(request: GarminConnectRequest | None = None, session: Session = Depends(get_session)) -> GarminSyncRun:
    return sync_endpoint("daily_steps", request, session)


@router.post("/sync/daily-health", response_model=GarminSyncRunRead)
def sync_daily_health(request: GarminConnectRequest | None = None, session: Session = Depends(get_session)) -> GarminSyncRun:
    return sync_endpoint("daily_health", request, session)


@router.post("/sync/sleep", response_model=GarminSyncRunRead)
def sync_sleep(request: GarminConnectRequest | None = None, session: Session = Depends(get_session)) -> GarminSyncRun:
    return sync_endpoint("sleep", request, session)


@router.post("/sync/recovery", response_model=GarminSyncRunRead)
def sync_recovery(request: GarminConnectRequest | None = None, session: Session = Depends(get_session)) -> GarminSyncRun:
    return sync_endpoint("recovery", request, session)


@router.post("/sync/hrv", response_model=GarminSyncRunRead)
def sync_hrv(request: GarminConnectRequest | None = None, session: Session = Depends(get_session)) -> GarminSyncRun:
    return sync_endpoint("hrv", request, session)


@router.post("/sync/body-battery", response_model=GarminSyncRunRead)
def sync_body_battery(request: GarminConnectRequest | None = None, session: Session = Depends(get_session)) -> GarminSyncRun:
    return sync_endpoint("body_battery", request, session)


@router.post("/sync/stress", response_model=GarminSyncRunRead)
def sync_stress(request: GarminConnectRequest | None = None, session: Session = Depends(get_session)) -> GarminSyncRun:
    return sync_endpoint("stress", request, session)


@router.post("/sync/body", response_model=GarminSyncRunRead)
def sync_body(request: GarminConnectRequest | None = None, session: Session = Depends(get_session)) -> GarminSyncRun:
    return sync_endpoint("body", request, session)


@router.post("/sync/vo2max", response_model=GarminSyncRunRead)
def sync_vo2max(request: GarminConnectRequest | None = None, session: Session = Depends(get_session)) -> GarminSyncRun:
    return sync_endpoint("vo2max", request, session)


@router.get("/sync-runs", response_model=list[GarminSyncRunRead])
def list_sync_runs(session: Session = Depends(get_session)) -> list[GarminSyncRun]:
    return list(session.exec(select(GarminSyncRun).order_by(GarminSyncRun.created_at.desc()).limit(50)).all())


@router.get("/activities", response_model=list[GarminActivityImportRead])
def list_activities(session: Session = Depends(get_session)) -> list[GarminActivityImport]:
    return list(session.exec(select(GarminActivityImport).order_by(GarminActivityImport.start_time.desc()).limit(100)).all())


@router.get("/daily-steps", response_model=list[GarminDailyStepMetricRead])
def list_daily_steps(session: Session = Depends(get_session)) -> list[GarminDailyStepMetric]:
    return list(session.exec(select(GarminDailyStepMetric).order_by(GarminDailyStepMetric.date.desc()).limit(120)).all())


@router.get("/daily-health", response_model=list[GarminDailyHealthMetricRead])
def list_daily_health(session: Session = Depends(get_session)) -> list[GarminDailyHealthMetric]:
    return list(session.exec(select(GarminDailyHealthMetric).order_by(GarminDailyHealthMetric.date.desc()).limit(120)).all())


@router.get("/sleep", response_model=list[GarminSleepMetricRead])
def list_sleep(session: Session = Depends(get_session)) -> list[GarminSleepMetric]:
    return list(session.exec(select(GarminSleepMetric).order_by(GarminSleepMetric.sleep_date.desc()).limit(120)).all())


@router.get("/recovery", response_model=list[GarminRecoveryMetricRead])
def list_recovery(session: Session = Depends(get_session)) -> list[GarminRecoveryMetric]:
    return list(session.exec(select(GarminRecoveryMetric).order_by(GarminRecoveryMetric.date.desc()).limit(120)).all())


@router.get("/hrv", response_model=list[GarminHRVMetricRead])
def list_hrv(session: Session = Depends(get_session)) -> list[GarminHRVMetric]:
    return list(session.exec(select(GarminHRVMetric).order_by(GarminHRVMetric.date.desc()).limit(120)).all())


@router.get("/body-battery", response_model=list[GarminBodyBatteryMetricRead])
def list_body_battery(session: Session = Depends(get_session)) -> list[GarminBodyBatteryMetric]:
    return list(session.exec(select(GarminBodyBatteryMetric).order_by(GarminBodyBatteryMetric.date.desc()).limit(120)).all())


@router.get("/stress", response_model=list[GarminStressMetricRead])
def list_stress(session: Session = Depends(get_session)) -> list[GarminStressMetric]:
    return list(session.exec(select(GarminStressMetric).order_by(GarminStressMetric.date.desc()).limit(120)).all())


@router.get("/body", response_model=list[GarminBodyMetricRead])
def list_body(session: Session = Depends(get_session)) -> list[GarminBodyMetric]:
    return list(session.exec(select(GarminBodyMetric).order_by(GarminBodyMetric.date.desc()).limit(120)).all())


@router.get("/devices", response_model=list[GarminDeviceSummaryRead])
def list_devices(session: Session = Depends(get_session)) -> list[GarminDeviceSummary]:
    return list(session.exec(select(GarminDeviceSummary).order_by(GarminDeviceSummary.updated_at.desc(), GarminDeviceSummary.created_at.desc())).all())


@router.get("/vo2max", response_model=list[GarminVO2MaxMetricRead])
def list_vo2max(session: Session = Depends(get_session)) -> list[GarminVO2MaxMetric]:
    return list(session.exec(select(GarminVO2MaxMetric).order_by(GarminVO2MaxMetric.date.desc(), GarminVO2MaxMetric.created_at.desc()).limit(120)).all())


@router.get("/summary", response_model=GarminSummary)
def summary(
    start_date: date | None = Query(default=None),
    end_date: date | None = Query(default=None),
    session: Session = Depends(get_session),
) -> GarminSummary:
    end = end_date or date.today()
    start = start_date or (end - timedelta(days=6))
    return garmin_summary(session, start, end)

