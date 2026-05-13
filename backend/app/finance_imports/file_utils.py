from __future__ import annotations

import hashlib
import shutil
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from ..config import finance_import_dir


SUPPORTED_EXTENSIONS = {".csv", ".ofx", ".qfx", ".pdf"}
INCOMPLETE_SUFFIXES = (".tmp", ".part", ".crdownload", ".download")


@dataclass(frozen=True)
class ImportFolders:
    base: Path
    inbox: Path
    processing: Path
    archive: Path
    duplicates: Path
    failed: Path


def default_base_folder() -> Path:
    return finance_import_dir()


def expand_folder(folder: str | Path | None = None) -> Path:
    return Path(folder).expanduser() if folder else default_base_folder()


def ensure_import_folders(base_folder: str | Path | None = None) -> ImportFolders:
    base = expand_folder(base_folder)
    folders = ImportFolders(
        base=base,
        inbox=base / "inbox",
        processing=base / "processing",
        archive=base / "archive",
        duplicates=base / "archive" / "duplicates",
        failed=base / "failed",
    )
    for folder in [folders.inbox, folders.processing, folders.archive, folders.duplicates, folders.failed]:
        folder.mkdir(parents=True, exist_ok=True)
    return folders


def is_incomplete_download(path: Path) -> bool:
    name = path.name.lower()
    return name.startswith(".") or name in {".ds_store"} or name.endswith(INCOMPLETE_SUFFIXES)


def is_supported_file(path: Path) -> bool:
    return path.is_file() and not is_incomplete_download(path) and path.suffix.lower() in SUPPORTED_EXTENSIONS


def wait_until_stable(path: Path, stable_seconds: int = 10, poll_interval: float = 1.0) -> bool:
    if stable_seconds <= 0:
        return path.exists() and path.is_file()

    stable_for = 0.0
    last_size = -1
    while stable_for < stable_seconds:
        if not path.exists() or not path.is_file():
            return False
        current_size = path.stat().st_size
        if current_size == last_size and current_size > 0:
            stable_for += poll_interval
        else:
            stable_for = 0.0
            last_size = current_size
        time.sleep(poll_interval)
    return True


def sha256_file(path: Path) -> str:
    hasher = hashlib.sha256()
    with path.open("rb") as file:
        for chunk in iter(lambda: file.read(1024 * 1024), b""):
            hasher.update(chunk)
    return hasher.hexdigest()


def unique_destination(folder: Path, filename: str) -> Path:
    target = folder / filename
    if not target.exists():
        return target
    stem = target.stem
    suffix = target.suffix
    counter = 2
    while True:
        candidate = folder / f"{stem}-{counter}{suffix}"
        if not candidate.exists():
            return candidate
        counter += 1


def dated_archive_folder(root: Path, now: datetime | None = None) -> Path:
    value = now or datetime.now()
    folder = root / f"{value.year:04d}" / f"{value.month:02d}"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def move_to_processing(path: Path, folders: ImportFolders) -> Path:
    target = unique_destination(folders.processing, path.name)
    shutil.move(str(path), str(target))
    return target


def move_to_archive(path: Path, folders: ImportFolders, duplicate: bool = False) -> Path:
    root = folders.duplicates if duplicate else folders.archive
    target_folder = dated_archive_folder(root)
    target = unique_destination(target_folder, path.name)
    shutil.move(str(path), str(target))
    return target


def move_to_failed(path: Path, folders: ImportFolders) -> Path:
    target_folder = dated_archive_folder(folders.failed)
    target = unique_destination(target_folder, path.name)
    if path.exists():
        shutil.move(str(path), str(target))
    return target
