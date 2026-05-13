from __future__ import annotations

from pathlib import Path
from typing import Any

from sqlmodel import Session, select

from ..config import finance_file_watcher_enabled, is_production
from ..core.review_queue import create_review_item
from ..core.system_log import record_system_log
from ..models import FinanceImportSettings, FinanceImportStatus, ReviewItem
from .file_utils import ensure_import_folders, is_supported_file
from .import_service import PROCESSING_PATHS, get_import_settings, process_file


_observer: Any | None = None
_watcher_error: str | None = None


def start_finance_watcher(engine) -> None:
    global _observer, _watcher_error
    if _observer is not None:
        return
    if is_production() or not finance_file_watcher_enabled():
        with Session(engine) as session:
            existing_settings = session.exec(select(FinanceImportSettings).order_by(FinanceImportSettings.id)).first()
            if existing_settings and existing_settings.watcher_enabled:
                existing_review = session.exec(
                    select(ReviewItem).where(
                        ReviewItem.source_module == "finance",
                        ReviewItem.source_object_type == "finance_file_watcher",
                        ReviewItem.status == "open",
                    )
                ).first()
                if existing_review is None:
                    create_review_item(
                        session,
                        source_module="finance",
                        source_object_type="finance_file_watcher",
                        source_object_id=0,
                        title="Finance file watcher is disabled in production",
                        description="Railway cannot watch your Mac's local folders. Upload finance files through the app instead.",
                        severity="important",
                        action_url="/finance",
                    )
            record_system_log(
                session,
                level="info",
                module="finance",
                message="Finance file watcher skipped",
                details={"app_env": "production" if is_production() else "local", "finance_file_watcher_enabled": finance_file_watcher_enabled()},
            )
        return
    try:
        from watchdog.events import FileSystemEventHandler
        from watchdog.observers import Observer
    except Exception as exc:  # pragma: no cover - only exercised when dependency is absent
        _watcher_error = str(exc)
        return

    with Session(engine) as session:
        settings = get_import_settings(session)
        if not settings.watcher_enabled:
            return
        folders = ensure_import_folders(settings.default_watch_folder)

    class FinanceImportHandler(FileSystemEventHandler):
        def on_created(self, event) -> None:  # type: ignore[no-untyped-def]
            self._process(event.src_path, event.is_directory)

        def on_moved(self, event) -> None:  # type: ignore[no-untyped-def]
            self._process(event.dest_path, event.is_directory)

        def _process(self, src_path: str, is_directory: bool) -> None:
            if is_directory:
                return
            path = Path(src_path)
            if not is_supported_file(path):
                return
            try:
                with Session(engine) as session:
                    process_file(session, path)
            except Exception as exc:
                global _watcher_error
                _watcher_error = str(exc)

    observer = Observer()
    observer.schedule(FinanceImportHandler(), str(folders.inbox), recursive=False)
    observer.daemon = True
    observer.start()
    _observer = observer


def stop_finance_watcher() -> None:
    global _observer
    if _observer is None:
        return
    _observer.stop()
    _observer.join(timeout=2)
    _observer = None


def watcher_running() -> bool:
    return bool(_observer and _observer.is_alive())


def watcher_error() -> str | None:
    return _watcher_error


def build_import_status(session: Session) -> FinanceImportStatus:
    settings = get_import_settings(session)
    folders = ensure_import_folders(settings.default_watch_folder)
    pending_files = [path for path in folders.inbox.iterdir() if is_supported_file(path)]
    return FinanceImportStatus(
        default_watch_folder=str(folders.base),
        inbox_folder=str(folders.inbox),
        processing_folder=str(folders.processing),
        archive_folder=str(folders.archive),
        duplicates_folder=str(folders.duplicates),
        failed_folder=str(folders.failed),
        watcher_enabled=settings.watcher_enabled,
        watcher_running=watcher_running(),
        processing_count=len(PROCESSING_PATHS),
        pending_inbox_files=len(pending_files),
    )
