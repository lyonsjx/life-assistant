from __future__ import annotations

from datetime import datetime
from io import BytesIO
import hashlib
from pathlib import Path
import re

try:
    from PIL import Image
except Exception:  # pragma: no cover - Pillow is optional at runtime.
    Image = None


SUPPORTED_PHOTO_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp"}
SENSITIVE_HINTS = {
    "bank",
    "bill",
    "card",
    "document",
    "id",
    "license",
    "mail",
    "passport",
    "password",
    "screen",
    "statement",
    "tax",
}


def photo_storage_base(path_value: str) -> Path:
    return Path(path_value).expanduser().resolve()


def ensure_photo_storage(path_value: str) -> Path:
    base = photo_storage_base(path_value)
    for child in [base, base / "thumbnails", base / "archive", base / "deleted"]:
        child.mkdir(parents=True, exist_ok=True)
    return base


def compute_file_hash(contents: bytes) -> str:
    return hashlib.sha256(contents).hexdigest()


def sanitize_filename(filename: str) -> str:
    name = Path(filename).name
    stem = re.sub(r"[^A-Za-z0-9._-]+", "-", Path(name).stem).strip("-") or "photo"
    suffix = Path(name).suffix.lower()
    return f"{stem[:120]}{suffix}"


def supported_photo_filename(filename: str) -> bool:
    suffix = Path(filename).suffix.lower()
    return suffix in SUPPORTED_PHOTO_EXTENSIONS


def privacy_warning_for(filename: str, notes: str | None) -> str | None:
    haystack = f"{filename} {notes or ''}".lower()
    matched = sorted(hint for hint in SENSITIVE_HINTS if hint in haystack)
    if not matched:
        return None
    return "This filename or note may refer to sensitive content. Review or crop the photo before analysis."


def build_stored_paths(base: Path, original_filename: str, file_hash: str) -> tuple[Path, Path | None]:
    safe_name = sanitize_filename(original_filename)
    suffix = Path(safe_name).suffix.lower()
    timestamp = datetime.now().strftime("%Y%m%d%H%M%S")
    stored_filename = f"{timestamp}_{file_hash[:12]}_{safe_name}"
    stored_path = base / stored_filename
    thumb_suffix = ".jpg" if suffix == ".webp" else suffix
    thumbnail_path = base / "thumbnails" / f"{Path(stored_filename).stem}_thumb{thumb_suffix}"
    return stored_path, thumbnail_path


def create_thumbnail(contents: bytes, thumbnail_path: Path) -> Path | None:
    if Image is None:
        return None
    try:
        with Image.open(BytesIO(contents)) as image:
            image.thumbnail((512, 512))
            save_image = image.convert("RGB") if thumbnail_path.suffix.lower() in {".jpg", ".jpeg"} else image
            save_image.save(thumbnail_path)
            return thumbnail_path
    except Exception:
        return None


def store_photo(contents: bytes, original_filename: str, storage_folder: str) -> tuple[Path, Path | None, str]:
    base = ensure_photo_storage(storage_folder)
    file_hash = compute_file_hash(contents)
    stored_path, thumbnail_path = build_stored_paths(base, original_filename, file_hash)
    stored_path.write_bytes(contents)
    created_thumbnail = create_thumbnail(contents, thumbnail_path)
    return stored_path, created_thumbnail, file_hash

