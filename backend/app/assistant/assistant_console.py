from __future__ import annotations

import json
from datetime import timedelta
from typing import Any

from sqlmodel import Session, select

from ..core.audit_log import record_audit_log
from ..core.feature_flags import is_feature_enabled
from ..core.review_queue import create_review_item
from ..core.system_log import record_system_log
from ..models import (
    AssistantConversation,
    AssistantConversationCreate,
    AssistantConversationDetail,
    AssistantMessage,
    AssistantMessageCreate,
    AssistantMessageRead,
    AssistantProposal,
    AssistantProposalRead,
    AssistantResponse,
    utc_now,
)
from .context_builder import build_context, deterministic_summary, suggested_prompt_response
from .command_registry import list_commands
from .conversational import deterministic_conversational_proposal, proposal_payload_from_intent
from .openai_client import ai_assistant_available, generate_ai_intent_response
from .proposal_schema import human_preview_for_actions, parse_actions, proposal_from_json
from .proposal_validator import validate_proposal
from .safety import safe_json, scrub_secrets


def list_conversations(session: Session) -> list[AssistantConversation]:
    return list(session.exec(select(AssistantConversation).order_by(AssistantConversation.updated_at.desc(), AssistantConversation.created_at.desc())).all())


def create_conversation(session: Session, request: AssistantConversationCreate | None = None) -> AssistantConversation:
    conversation = AssistantConversation(title=(request.title if request and request.title else "New conversation"))
    session.add(conversation)
    session.commit()
    session.refresh(conversation)
    record_audit_log(session, actor="user", module="assistant", action="create_conversation", object_type="assistant_conversation", object_id=conversation.id, after=conversation.model_dump())
    return conversation


def conversation_detail(session: Session, conversation: AssistantConversation) -> AssistantConversationDetail:
    messages = list(session.exec(select(AssistantMessage).where(AssistantMessage.conversation_id == conversation.id).order_by(AssistantMessage.created_at, AssistantMessage.id)).all())
    proposals = list(session.exec(select(AssistantProposal).where(AssistantProposal.conversation_id == conversation.id).order_by(AssistantProposal.created_at.desc())).all())
    return AssistantConversationDetail(
        **conversation.model_dump(),
        messages=[AssistantMessageRead.model_validate(message) for message in messages],
        proposals=[AssistantProposalRead.model_validate(proposal) for proposal in proposals],
    )


def archive_conversation(session: Session, conversation: AssistantConversation) -> AssistantConversation:
    conversation.status = "archived"
    conversation.updated_at = utc_now()
    session.add(conversation)
    session.commit()
    session.refresh(conversation)
    return conversation


def delete_conversation(session: Session, conversation: AssistantConversation) -> None:
    proposals = list(session.exec(select(AssistantProposal).where(AssistantProposal.conversation_id == conversation.id)).all())
    for proposal in proposals:
        from ..models import AssistantActionLog

        for log in session.exec(select(AssistantActionLog).where(AssistantActionLog.proposal_id == proposal.id)).all():
            session.delete(log)
        session.delete(proposal)
    for message in session.exec(select(AssistantMessage).where(AssistantMessage.conversation_id == conversation.id)).all():
        session.delete(message)
    session.delete(conversation)
    session.commit()


def clear_history(session: Session) -> int:
    conversations = list(session.exec(select(AssistantConversation)).all())
    count = len(conversations)
    for conversation in conversations:
        delete_conversation(session, conversation)
    record_audit_log(session, actor="user", module="assistant", action="clear_history", object_type="assistant_history", after={"deleted_conversations": count})
    return count


def _save_message(session: Session, *, conversation_id: int, role: str, content: str, structured: Any = None) -> AssistantMessage:
    message = AssistantMessage(
        conversation_id=conversation_id,
        role=role,
        content=content,
        structured_json=safe_json(structured) if structured is not None else None,
    )
    session.add(message)
    session.commit()
    session.refresh(message)
    return message


def _deterministic_proposals(text: str, conversation_id: int, user_message_id: int, assistant_message_id: int | None = None) -> list[dict[str, Any]]:
    lower = text.lower()
    if "create action" in lower or "add action" in lower:
        title = text.split(":", 1)[-1].strip() if ":" in text else text.replace("create action", "").replace("add action", "").strip()
        title = title or "Review assistant suggestion"
        return [
            {
                "title": f"Create action: {title[:120]}",
                "description": "Create a suggested ActionItem from the assistant conversation.",
                "proposal_type": "create_action",
                "risk_level": "low",
                "requires_approval": True,
                "actions": [
                    {
                        "action_type": "create_action_item",
                        "target_module": "core",
                        "input": {
                            "title": title[:200],
                            "description": "Created from an Assistant Console proposal.",
                            "source_module": "assistant",
                            "status": "suggested",
                            "priority": "medium",
                        },
                    }
                ],
            }
        ]
    return []


def _recent_ai_response_exists(session: Session, conversation_id: int) -> bool:
    latest = session.exec(
        select(AssistantMessage)
        .where(AssistantMessage.conversation_id == conversation_id, AssistantMessage.role == "assistant")
        .order_by(AssistantMessage.created_at.desc())
    ).first()
    if latest is None or latest.structured_json is None:
        return False
    latest_created = latest.created_at if latest.created_at.tzinfo else latest.created_at.replace(tzinfo=utc_now().tzinfo)
    if latest_created < utc_now() - timedelta(seconds=30):
        return False
    return '"mode": "ai_intent"' in latest.structured_json or '"mode":"ai_intent"' in latest.structured_json


def _store_proposals(
    session: Session,
    *,
    conversation_id: int,
    user_message_id: int,
    assistant_message_id: int,
    proposal_payloads: list[dict[str, Any]],
) -> list[AssistantProposal]:
    stored: list[AssistantProposal] = []
    for payload in proposal_payloads:
        proposal_create = proposal_from_json(
            payload,
            conversation_id=conversation_id,
            user_message_id=user_message_id,
            assistant_message_id=assistant_message_id,
        )
        proposal = AssistantProposal.model_validate(proposal_create)
        session.add(proposal)
        session.commit()
        session.refresh(proposal)
        errors = validate_proposal(session, proposal)
        if errors:
            record_system_log(session, level="warning", module="assistant", message="Assistant proposal has validation errors", details={"proposal_id": proposal.id, "errors": errors})
        record_audit_log(session, actor="assistant", module="assistant", action="create_assistant_proposal", object_type="assistant_proposal", object_id=proposal.id, after=proposal.model_dump())
        stored.append(proposal)
    return stored


def _proposal_payloads_from_ai_intent(session: Session, *, user_text: str, structured: dict[str, Any]) -> list[dict[str, Any]]:
    intent = structured.get("intent") if isinstance(structured.get("intent"), dict) else None
    if not intent:
        return []
    command_key = intent.get("command_key")
    parameters = intent.get("parameters") if isinstance(intent.get("parameters"), dict) else {}
    payload = proposal_payload_from_intent(session, command_key=command_key, parameters=parameters, user_text=user_text)
    return [payload] if payload else []


def patch_proposal_parameters(session: Session, proposal: AssistantProposal, parameters: dict[str, Any]) -> AssistantProposal:
    actions = parse_actions(proposal.proposed_actions_json)
    if not actions:
        raise ValueError("Proposal has no editable actions.")
    first = actions[0]
    payload = first.get("input") if isinstance(first.get("input"), dict) else {}
    payload.update(parameters)
    first["input"] = payload
    proposal.proposed_actions_json = safe_json(actions)
    proposal.human_preview = human_preview_for_actions(actions, fallback=proposal.description or proposal.title)
    proposal.validation_errors_json = None
    proposal.updated_at = utc_now()
    session.add(proposal)
    session.commit()
    session.refresh(proposal)
    validate_proposal(session, proposal)
    record_audit_log(session, actor="user", module="assistant", action="patch_assistant_proposal_parameters", object_type="assistant_proposal", object_id=proposal.id, after={"parameters": parameters})
    session.refresh(proposal)
    return proposal


def handle_message(session: Session, conversation: AssistantConversation, message: AssistantMessageCreate) -> AssistantResponse:
    user_message = _save_message(session, conversation_id=conversation.id, role="user", content=message.content)
    context = build_context(session)
    use_ai = (
        message.mode == "ai"
        or (message.mode is None and is_feature_enabled(session, "ai_assistant_enabled", default=False))
    )
    proposals_payload: list[dict[str, Any]] = []
    structured: dict[str, Any] = {}
    if use_ai and is_feature_enabled(session, "ai_assistant_enabled", default=False):
        if ai_assistant_available():
            try:
                if _recent_ai_response_exists(session, conversation.id):
                    assistant_text, context = suggested_prompt_response(session, message.content)
                    structured = {"mode": "deterministic_fallback", "reason": "AI assistant calls are limited to once every 30 seconds per conversation."}
                else:
                    commands = [command.model_dump() for command in list_commands(session) if command.available]
                    structured = generate_ai_intent_response(user_text=message.content, context=context, commands=commands)
                    structured["mode"] = "ai_intent"
                assistant_text = str(structured.get("summary") or deterministic_summary(context))
                proposals_payload.extend(_proposal_payloads_from_ai_intent(session, user_text=message.content, structured=structured))
                raw_proposals = structured.get("proposals") or []
                proposals_payload = [item for item in raw_proposals if isinstance(item, dict)]
                if not proposals_payload:
                    proposals_payload.extend(_proposal_payloads_from_ai_intent(session, user_text=message.content, structured=structured))
            except Exception as exc:  # noqa: BLE001 - AI mode must gracefully fall back.
                record_system_log(session, level="warning", module="assistant", message="AI assistant failed; using deterministic response", details={"error": str(exc)})
                create_review_item(session, source_module="assistant", source_object_type="ai_assistant", source_object_id=0, title="Assistant AI response failed", description=str(exc), severity="warning", action_url="/assistant")
                assistant_text, context = suggested_prompt_response(session, message.content)
                structured = {"mode": "deterministic_fallback"}
        else:
            assistant_text, context = suggested_prompt_response(session, message.content)
            structured = {"mode": "deterministic_fallback", "reason": "OPENAI_API_KEY is not configured"}
    else:
        assistant_text, context = suggested_prompt_response(session, message.content)
        structured = {"mode": "deterministic", "context_summary": scrub_secrets({"date": context.get("date"), "queues": context.get("queues")})}

    proposals_payload.extend(_deterministic_proposals(message.content, conversation.id, user_message.id))
    if not proposals_payload:
        deterministic_payload = deterministic_conversational_proposal(session, message.content)
        if deterministic_payload:
            proposals_payload.append(deterministic_payload)
    assistant_message = _save_message(
        session,
        conversation_id=conversation.id,
        role="assistant",
        content=assistant_text,
        structured=scrub_secrets(structured),
    )
    proposals = _store_proposals(
        session,
        conversation_id=conversation.id,
        user_message_id=user_message.id,
        assistant_message_id=assistant_message.id,
        proposal_payloads=proposals_payload,
    )
    conversation.updated_at = utc_now()
    if conversation.title == "New conversation":
        conversation.title = message.content[:80]
    session.add(conversation)
    session.commit()
    session.refresh(conversation)
    return AssistantResponse(
        conversation=conversation,
        user_message=user_message,
        assistant_message=assistant_message,
        proposals=[AssistantProposalRead.model_validate(proposal) for proposal in proposals],
    )


def proposals_for_status(session: Session, status: str | None = None) -> list[AssistantProposal]:
    statement = select(AssistantProposal).order_by(AssistantProposal.created_at.desc())
    if status:
        statement = statement.where(AssistantProposal.status == status)
    return list(session.exec(statement).all())
