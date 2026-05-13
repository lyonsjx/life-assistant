from __future__ import annotations

from datetime import datetime, timedelta
from pathlib import Path

from .file_utils import ensure_import_folders


def cleanup_archives(
    base_folder: str | Path,
    *,
    archive_retention_days: int,
    pdf_retention_days: int,
    duplicate_retention_days: int,
) -> int:
    folders = ensure_import_folders(base_folder)
    now = datetime.now()
    deleted = 0

    def delete_old_files(root: Path, retention_days: int, include_pdf: bool = True, skip_root: Path | None = None) -> int:
        count = 0
        if not root.exists():
            return count
        cutoff = now - timedelta(days=retention_days)
        for path in root.rglob("*"):
            if not path.is_file():
                continue
            if skip_root is not None:
                try:
                    path.relative_to(skip_root)
                    continue
                except ValueError:
                    pass
            if path.suffix.lower() == ".pdf" and not include_pdf:
                continue
            if datetime.fromtimestamp(path.stat().st_mtime) < cutoff:
                path.unlink()
                count += 1
        return count

    deleted += delete_old_files(folders.archive, archive_retention_days, include_pdf=False, skip_root=folders.duplicates)
    deleted += delete_old_files(folders.archive, pdf_retention_days, include_pdf=True, skip_root=folders.duplicates)
    deleted += delete_old_files(folders.duplicates, duplicate_retention_days, include_pdf=True)
    return deleted
