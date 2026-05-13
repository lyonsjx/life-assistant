from __future__ import annotations

import json
from typing import Any

from sqlmodel import Session

from ..models import AuditLog


def json_payload(value: Any) -> str | None:
    if value is None:
        return None
    return json.dumps(value, default=str, sort_keys=True)


def record_audit_log(
    session: Session,
    *,
    actor: str,
    module: str,
    action: str,
    object_type: str,
    object_id: int | None = None,
    before: Any = None,
    after: Any = None,
) -> AuditLog:
    entry = AuditLog(
        actor=actor,
        module=module,
        action=action,
        object_type=object_type,
        object_id=object_id,
        before_json=json_payload(before),
        after_json=json_payload(after),
    )
    session.add(entry)
    session.commit()
    session.refresh(entry)
    return entry

