from __future__ import annotations

import json
import tempfile
import zipfile
from pathlib import Path
from typing import Any

from sqlalchemy import select as sa_select
from sqlmodel import SQLModel, Session, select

from ..models import ExportRun, utc_now
from .audit_log import record_audit_log
from .backups import backup_folder_for, backup_filename
from .file_manifest import sha256_file, write_manifest
from .review_queue import create_review_item
from .system_log import record_system_log


SECRET_FIELD_PARTS = {"token", "secret", "encrypted", "key", "password", "cookie", "mfa"}
EXCLUDED_TABLES = {"calendarsyncmapping"}


def safe_row(row: Any) -> dict[str, Any]:
    data = dict(row._mapping) if hasattr(row, "_mapping") else dict(row)
    return {
        key: value
        for key, value in data.items()
        if not any(part in key.lower() for part in SECRET_FIELD_PARTS)
    }


def exportable_tables() -> list:
    return [
        table
        for table in sorted(SQLModel.metadata.tables.values(), key=lambda item: item.name)
        if table.name not in EXCLUDED_TABLES
    ]


def create_json_export(session: Session) -> ExportRun:
    run = ExportRun(status="running", export_type="json", started_at=utc_now(), created_at=utc_now())
    session.add(run)
    session.commit()
    session.refresh(run)
    try:
        backup_folder = backup_folder_for(session=session)
        target = backup_folder / backup_filename("export_json")
        included_modules: list[str] = []
        with tempfile.TemporaryDirectory(prefix="life-assistant-export-") as temp_name:
            staging = Path(temp_name)
            data: dict[str, list[dict[str, Any]]] = {}
            connection = session.connection()
            for table in exportable_tables():
                rows = connection.execute(sa_select(table)).all()
                data[table.name] = [safe_row(row) for row in rows]
                included_modules.append(table.name)
            (staging / "life-assistant-export.json").write_text(json.dumps(data, indent=2, sort_keys=True, default=str))
            write_manifest(
                staging / "manifest.json",
                {
                    "backup_type": "export_json",
                    "export_type": "json",
                    "included_modules": included_modules,
                    "excludes": ["OAuth tokens", "client secrets", "raw encryption keys", ".env values"],
                },
            )
            with zipfile.ZipFile(target, "w", compression=zipfile.ZIP_DEFLATED) as archive:
                for file_path in staging.rglob("*"):
                    if file_path.is_file():
                        archive.write(file_path, str(file_path.relative_to(staging)))
        run.status = "completed"
        run.file_path = str(target)
        run.file_size_bytes = target.stat().st_size
        run.checksum_sha256 = sha256_file(target)
        run.included_modules_json = json.dumps(included_modules, sort_keys=True)
        run.finished_at = utc_now()
        run.updated_at = utc_now()
        session.add(run)
        session.commit()
        session.refresh(run)
        record_audit_log(session, actor="user", module="core", action="create_json_export", object_type="export_run", object_id=run.id, after=run.model_dump())
        record_system_log(session, level="info", module="core", message="JSON export completed", details={"export_run_id": run.id, "file_path": run.file_path})
        return run
    except Exception as exc:
        run.status = "failed"
        run.error_message = str(exc)
        run.finished_at = utc_now()
        run.updated_at = utc_now()
        session.add(run)
        session.commit()
        session.refresh(run)
        record_system_log(session, level="error", module="core", message="JSON export failed", details={"error": str(exc)})
        create_review_item(session, source_module="core", source_object_type="export_run", source_object_id=run.id, title="JSON export failed", description=str(exc), severity="important", action_url="/system")
        return run


def list_exports(session: Session) -> list[ExportRun]:
    return list(session.exec(select(ExportRun).order_by(ExportRun.started_at.desc())).all())

