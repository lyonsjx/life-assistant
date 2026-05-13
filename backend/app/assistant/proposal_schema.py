from __future__ import annotations

import json
from typing import Any

from ..models import AssistantProposal, AssistantProposalCreate
from .safety import safe_json


def parse_actions(value: str | None) -> list[dict[str, Any]]:
    if not value:
        return []
    try:
        loaded = json.loads(value)
    except json.JSONDecodeError:
        return []
    if isinstance(loaded, list):
        return [item for item in loaded if isinstance(item, dict)]
    return []


def proposal_from_json(data: dict[str, Any], *, conversation_id: int | None = None, user_message_id: int | None = None, assistant_message_id: int | None = None) -> AssistantProposalCreate:
    actions = data.get("actions") or data.get("proposed_actions") or []
    return AssistantProposalCreate(
        conversation_id=conversation_id,
        user_message_id=user_message_id,
        assistant_message_id=assistant_message_id,
        title=str(data.get("title") or "Assistant proposal")[:220],
        description=data.get("description"),
        proposal_type=str(data.get("proposal_type") or "other"),
        status="proposed",
        proposed_actions_json=safe_json(actions if isinstance(actions, list) else []),
        validation_errors_json=None,
        risk_level=str(data.get("risk_level") or "low"),
        requires_approval=bool(data.get("requires_approval", True)),
    )


def action_summary(proposal: AssistantProposal) -> list[str]:
    rows: list[str] = []
    for action in parse_actions(proposal.proposed_actions_json):
        rows.append(str(action.get("action_type") or "unknown action"))
    return rows
