#!/usr/bin/env python3
from __future__ import annotations

import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys
import tempfile
import time
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


USERNAME = "smoke"
PASSWORD = "SmokeTestPass!2026"


def backend_dir() -> Path:
    return Path(__file__).resolve().parents[1]


def repo_root() -> Path:
    return backend_dir().parent


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.bind(("127.0.0.1", 0))
        return int(sock.getsockname()[1])


def backend_python() -> str:
    venv_python = backend_dir() / ".venv" / "bin" / "python"
    if venv_python.exists():
        return str(venv_python)
    return sys.executable


def request_json(url: str, *, method: str = "GET", payload: dict[str, Any] | None = None, timeout: float = 2.0) -> dict[str, Any]:
    body = None if payload is None else json.dumps(payload).encode("utf-8")
    request = Request(url, data=body, method=method)
    request.add_header("Content-Type", "application/json")
    with urlopen(request, timeout=timeout) as response:
        text = response.read().decode("utf-8")
    return json.loads(text) if text else {}


def wait_for_backend(base_url: str, process: subprocess.Popen[bytes], timeout_seconds: float = 45.0) -> None:
    deadline = time.monotonic() + timeout_seconds
    last_error: str | None = None
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(f"Backend exited before becoming healthy with code {process.returncode}")
        try:
            request_json(f"{base_url}/health", timeout=1.0)
            return
        except (HTTPError, URLError, TimeoutError, json.JSONDecodeError, RuntimeError) as exc:
            last_error = str(exc)
            time.sleep(0.25)
    raise RuntimeError(f"Backend did not become healthy in time. Last error: {last_error or 'none'}")


def setup_smoke_user(base_url: str) -> None:
    payload = {
        "username": USERNAME,
        "password": PASSWORD,
        "display_name": "Smoke Test User",
        "device_name": "Browser smoke harness",
    }
    request_json(f"{base_url}/auth/setup", method="POST", payload=payload, timeout=10.0)


def terminate_process(process: subprocess.Popen[bytes]) -> None:
    if process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=10)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=10)


def main() -> int:
    port = free_port()
    base_url = f"http://127.0.0.1:{port}"
    temp_dir = tempfile.TemporaryDirectory(prefix="life-assistant-smoke-")
    root = Path(temp_dir.name)
    data_dir = root / "data"
    database_path = root / "life_assistant_smoke.db"
    env = os.environ.copy()
    env.update(
        {
            "APP_ENV": "local",
            "AUTH_REQUIRED": "true",
            "DATABASE_URL": f"sqlite:///{database_path}",
            "LIFE_ASSISTANT_DATA_DIR": str(data_dir),
            "FINANCE_IMPORT_DIR": str(data_dir / "finance-imports"),
            "HOUSEWORK_PHOTO_DIR": str(data_dir / "housework" / "photos"),
            "HOUSEWORK_THUMBNAIL_DIR": str(data_dir / "housework" / "thumbnails"),
            "BACKUP_DIR": str(data_dir / "backups"),
            "RECIPE_IMPORT_DIR": str(data_dir / "recipe-imports"),
            "LOCAL_FILE_WATCHER_ENABLED": "false",
            "FINANCE_FILE_WATCHER_ENABLED": "false",
            "SCHEDULER_ENABLED": "false",
            "SECRET_KEY": "smoke-secret-key",
            "AUTH_TOKEN_SECRET": "smoke-auth-token-secret",
            "ENCRYPTION_KEY": "smoke-encryption-key",
            "PYTHONUNBUFFERED": "1",
        }
    )

    command = [
        backend_python(),
        "-m",
        "uvicorn",
        "app.main:app",
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
        "--log-level",
        "warning",
    ]
    process = subprocess.Popen(command, cwd=backend_dir(), env=env, stdout=sys.stderr, stderr=sys.stderr)

    def shutdown(signum: int, _frame: object) -> None:
        print(f"Smoke backend received signal {signum}; shutting down.", file=sys.stderr)
        terminate_process(process)
        temp_dir.cleanup()
        raise SystemExit(0)

    signal.signal(signal.SIGTERM, shutdown)
    signal.signal(signal.SIGINT, shutdown)

    try:
        wait_for_backend(base_url, process)
        setup_smoke_user(base_url)
        print(
            json.dumps(
                {
                    "backend_url": base_url,
                    "username": USERNAME,
                    "password": PASSWORD,
                    "database_path": str(database_path),
                    "data_dir": str(data_dir),
                }
            ),
            flush=True,
        )
        while process.poll() is None:
            time.sleep(0.5)
        return int(process.returncode or 1)
    finally:
        terminate_process(process)
        temp_dir.cleanup()


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"Smoke backend failed: {type(exc).__name__}: {exc}", file=sys.stderr)
        raise SystemExit(1)
