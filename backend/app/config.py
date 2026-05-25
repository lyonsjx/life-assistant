from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path


def env(name: str, default: str | None = None) -> str | None:
    value = os.getenv(name)
    if value is None or value == "":
        return default
    return value


def app_env() -> str:
    return (env("APP_ENV", "local") or "local").lower()


def is_production() -> bool:
    return app_env() == "production"


def bool_env(name: str, default: bool = False) -> bool:
    value = env(name)
    if value is None:
        return default
    return value.lower() in {"1", "true", "yes", "on"}


def normalize_database_url(value: str) -> str:
    if value.startswith("postgres://"):
        return "postgresql+psycopg://" + value.removeprefix("postgres://")
    if value.startswith("postgresql://") and "+psycopg" not in value:
        return "postgresql+psycopg://" + value.removeprefix("postgresql://")
    return value


def database_url() -> str:
    configured = env("DATABASE_URL")
    if configured:
        return normalize_database_url(configured)
    if is_production():
        if bool_env("ALLOW_SQLITE_IN_PRODUCTION", False):
            return f"sqlite:///{data_dir() / 'life_assistant.db'}"
        raise RuntimeError("DATABASE_URL is required when APP_ENV=production. Set it to the Railway Postgres DATABASE_URL.")
    return "sqlite:///./life_assistant.db"


def database_type() -> str:
    return "postgres" if database_url().startswith("postgresql") else "sqlite"


def data_dir() -> Path:
    default = "/data/life-assistant" if is_production() else "~/Documents/LifeAssistant"
    return Path(env("LIFE_ASSISTANT_DATA_DIR", default) or default).expanduser()


def finance_import_dir() -> Path:
    return Path(env("FINANCE_IMPORT_DIR", str(data_dir() / "finance-imports")) or str(data_dir() / "finance-imports")).expanduser()


def housework_photo_dir() -> Path:
    return Path(env("HOUSEWORK_PHOTO_DIR", str(data_dir() / "housework" / "photos")) or str(data_dir() / "housework" / "photos")).expanduser()


def housework_thumbnail_dir() -> Path:
    return Path(env("HOUSEWORK_THUMBNAIL_DIR", str(data_dir() / "housework" / "thumbnails")) or str(data_dir() / "housework" / "thumbnails")).expanduser()


def backup_dir() -> Path:
    return Path(env("BACKUP_DIR", str(data_dir() / "backups")) or str(data_dir() / "backups")).expanduser()


def recipe_import_dir() -> Path:
    return Path(env("RECIPE_IMPORT_DIR", str(data_dir() / "recipe-imports")) or str(data_dir() / "recipe-imports")).expanduser()


def static_dir() -> Path:
    return Path(env("STATIC_DIR", str(data_dir() / "static")) or str(data_dir() / "static")).expanduser()


def recipe_image_dir() -> Path:
    return Path(env("RECIPE_IMAGE_DIR", str(static_dir() / "recipe_images")) or str(static_dir() / "recipe_images")).expanduser()


def scheduler_enabled() -> bool:
    return bool_env("SCHEDULER_ENABLED", True)


def auth_required() -> bool:
    return bool_env("AUTH_REQUIRED", is_production())


def login_password_reset_code() -> str | None:
    return env("LOGIN_PASSWORD_RESET_CODE") or env("LIFE_ASSISTANT_PASSWORD_RESET_CODE")


def login_password_reset_available() -> bool:
    if login_password_reset_code():
        return True
    return not is_production() and bool_env("LOGIN_PASSWORD_RESET_ALLOW_LOCAL_NO_CODE", True)


def local_file_watcher_enabled() -> bool:
    return bool_env("LOCAL_FILE_WATCHER_ENABLED", not is_production())


def finance_file_watcher_enabled() -> bool:
    return bool_env("FINANCE_FILE_WATCHER_ENABLED", local_file_watcher_enabled())


def frontend_public_url() -> str | None:
    return env("FRONTEND_PUBLIC_URL")


def backend_public_url() -> str | None:
    return env("BACKEND_PUBLIC_URL")


def cors_allowed_origins() -> set[str]:
    values: set[str] = set()
    raw = env("CORS_ALLOWED_ORIGINS", "")
    if raw:
        values.update(item.strip().rstrip("/") for item in raw.split(",") if item.strip())
    if frontend_public_url():
        values.add(frontend_public_url().rstrip("/"))  # type: ignore[union-attr]
    return values


def google_calendar_configured() -> bool:
    return bool(env("GOOGLE_CLIENT_ID") and env("GOOGLE_CLIENT_SECRET"))


def google_redirect_uri() -> str | None:
    return env("GOOGLE_REDIRECT_URI")


def garmin_configured() -> bool:
    return bool(env("GARMIN_EMAIL") or env("GARMIN_AUTH_STORAGE_MODE") == "encrypted_session")


def string_path(path: Path) -> str:
    return str(path.expanduser())


@dataclass(frozen=True)
class StoragePaths:
    data_dir: Path
    finance_imports: Path
    finance_inbox: Path
    finance_processing: Path
    finance_archive: Path
    finance_duplicates: Path
    finance_failed: Path
    housework_photos: Path
    housework_thumbnails: Path
    backups: Path
    recipe_imports: Path
    static_files: Path
    recipe_images: Path


def storage_paths() -> StoragePaths:
    finance_base = finance_import_dir()
    return StoragePaths(
        data_dir=data_dir(),
        finance_imports=finance_base,
        finance_inbox=finance_base / "inbox",
        finance_processing=finance_base / "processing",
        finance_archive=finance_base / "archive",
        finance_duplicates=finance_base / "archive" / "duplicates",
        finance_failed=finance_base / "failed",
        housework_photos=housework_photo_dir(),
        housework_thumbnails=housework_thumbnail_dir(),
        backups=backup_dir(),
        recipe_imports=recipe_import_dir(),
        static_files=static_dir(),
        recipe_images=recipe_image_dir(),
    )


def ensure_storage_dirs() -> StoragePaths:
    paths = storage_paths()
    for folder in [
        paths.data_dir,
        paths.finance_inbox,
        paths.finance_processing,
        paths.finance_archive,
        paths.finance_duplicates,
        paths.finance_failed,
        paths.housework_photos,
        paths.housework_thumbnails,
        paths.backups,
        paths.recipe_imports,
        paths.static_files,
        paths.recipe_images,
    ]:
        folder.mkdir(parents=True, exist_ok=True)
    return paths


def folder_is_writable(path: Path) -> bool:
    try:
        path.mkdir(parents=True, exist_ok=True)
        probe = path / ".life-assistant-write-test"
        probe.write_text("ok")
        probe.unlink(missing_ok=True)
        return True
    except Exception:
        return False
