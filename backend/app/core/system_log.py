from __future__ import annotations

from typing import Any

from sqlmodel import Session

from ..models import SystemLog
from .audit_log import json_payload


def record_system_log(
    session: Session,
    *,
    level: str,
    module: str,
    message: str,
    details: Any = None,
) -> SystemLog:
    entry = SystemLog(
        level=level,
        module=module,
        message=message,
        details_json=json_payload(details),
    )
    session.add(entry)
    session.commit()
    session.refresh(entry)
    return entry

