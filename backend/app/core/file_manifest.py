from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path
from typing import Any

from ..models import utc_now
from ..config import backup_dir, data_dir


APP_STORAGE_ROOT = data_dir()
DEFAULT_BACKUP_FOLDER = backup_dir()
EXCLUDED_PATH_PARTS = {".env", "node_modules", ".venv", "venv", "__pycache__", ".pytest_cache"}


def ensure_backup_folder(path: str | None = None) -> Path:
    folder = Path(path).expanduser() if path else DEFAULT_BACKUP_FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def safe_storage_folders(*, include_housework_photos: bool = True, include_failed_import_files: bool = True) -> list[Path]:
    folders = [
        APP_STORAGE_ROOT / "finance-imports" / "archive",
        APP_STORAGE_ROOT / "finance-imports" / "archive" / "duplicates",
        APP_STORAGE_ROOT / "recipe" / "imports",
        APP_STORAGE_ROOT / "recipes" / "imports",
    ]
    if include_failed_import_files:
        folders.append(APP_STORAGE_ROOT / "finance-imports" / "failed")
    if include_housework_photos:
        folders.extend([APP_STORAGE_ROOT / "housework" / "photos", APP_STORAGE_ROOT / "housework" / "thumbnails"])
    return folders


def should_skip_path(path: Path) -> bool:
    return any(part in EXCLUDED_PATH_PARTS or part.startswith(".env") for part in path.parts)


def copy_tree_safely(source: Path, destination: Path) -> list[str]:
    copied: list[str] = []
    if not source.exists():
        return copied
    for item in source.rglob("*"):
        if should_skip_path(item) or not item.is_file():
            continue
        relative = item.relative_to(source)
        target = destination / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(item, target)
        copied.append(str(relative))
    return copied


def write_manifest(path: Path, manifest: dict[str, Any]) -> None:
    manifest["created_at"] = manifest.get("created_at") or utc_now().isoformat()
    path.write_text(json.dumps(manifest, indent=2, sort_keys=True, default=str))
