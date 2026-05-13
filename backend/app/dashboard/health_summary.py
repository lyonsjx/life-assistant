from __future__ import annotations

from datetime import timedelta

from sqlmodel import Session, select

from ..models import BackupRun, FinanceImportRun, ReviewItem, ScheduleConflict, ScheduleRequest, SystemHealthSummary, TimeBlock, utc_now


def get_system_health_summary(session: Session) -> SystemHealthSummary:
    stale_cutoff = utc_now() - timedelta(days=14)
    failed_imports = len(list(session.exec(select(FinanceImportRun).where(FinanceImportRun.status == "failed")).all()))
    critical_reviews = len(
        list(
            session.exec(
                select(ReviewItem).where(
                    ReviewItem.status == "open",
                    ReviewItem.severity.in_(["important", "critical"]),
                )
            ).all()
        )
    )
    calendar_sync_errors = len(
        list(
            session.exec(
                select(TimeBlock).where(
                    TimeBlock.google_sync_status == "error",
                    TimeBlock.status != "cancelled",
                )
            ).all()
        )
    )
    latest_backup = session.exec(select(BackupRun).order_by(BackupRun.started_at.desc())).first()
    stale_requests = [
        request
        for request in session.exec(select(ScheduleRequest).where(ScheduleRequest.status == "pending")).all()
        if (request.created_at.replace(tzinfo=stale_cutoff.tzinfo) if request.created_at.tzinfo is None else request.created_at) < stale_cutoff
    ]
    critical_conflicts = len(
        list(
            session.exec(
                select(ScheduleConflict).where(
                    ScheduleConflict.status == "open",
                    ScheduleConflict.severity == "critical",
                )
            ).all()
        )
    )
    return SystemHealthSummary(
        failed_imports_count=failed_imports,
        open_critical_review_items=critical_reviews,
        calendar_sync_errors=calendar_sync_errors,
        backup_status=latest_backup.status if latest_backup else None,
        stale_pending_schedule_requests=len(stale_requests),
        open_critical_schedule_conflicts=critical_conflicts,
    )

