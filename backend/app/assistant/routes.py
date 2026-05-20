from __future__ import annotations

from datetime import date

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlmodel import Session, select

from ..core.audit_log import record_audit_log
from ..core.feature_flags import is_feature_enabled
from ..database import get_session
from ..models import (
    AssistantActionLog,
    AssistantActionLogRead,
    AssistantConversation,
    AssistantConversationCreate,
    AssistantConversationDetail,
    AssistantConversationRead,
    AssistantMessageCreate,
    AssistantProposal,
    AssistantProposalParameterPatch,
    AssistantProposalRead,
    AssistantResponse,
    CommandRegistryItemRead,
    CommandRunRequest,
    CommandRunResult,
    utc_now,
)
from .assistant_console import (
    archive_conversation,
    clear_history,
    conversation_detail,
    create_conversation,
    delete_conversation,
    handle_message,
    list_conversations,
    patch_proposal_parameters,
    proposals_for_status,
)
from .command_registry import list_commands, search_commands
from .command_service import run_command
from .context_builder import context_preview
from .proposal_executor import approve_and_apply_proposal
from .proposal_validator import validate_proposal


router = APIRouter(prefix="/assistant", tags=["assistant"])


def require_command_palette(session: Session) -> None:
    if not is_feature_enabled(session, "command_palette_enabled", default=True):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Command Palette is disabled.")


def require_assistant_console(session: Session) -> None:
    if not is_feature_enabled(session, "assistant_console_enabled", default=True):
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Assistant Console is disabled.")


def get_conversation_or_404(session: Session, conversation_id: int) -> AssistantConversation:
    conversation = session.get(AssistantConversation, conversation_id)
    if conversation is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assistant conversation not found.")
    return conversation


def get_proposal_or_404(session: Session, proposal_id: int) -> AssistantProposal:
    proposal = session.get(AssistantProposal, proposal_id)
    if proposal is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Assistant proposal not found.")
    return proposal


@router.get("/commands", response_model=list[CommandRegistryItemRead])
def commands(session: Session = Depends(get_session)) -> list[CommandRegistryItemRead]:
    require_command_palette(session)
    return list_commands(session)


@router.get("/commands/search", response_model=list[CommandRegistryItemRead])
def command_search(q: str = Query(default=""), session: Session = Depends(get_session)) -> list[CommandRegistryItemRead]:
    require_command_palette(session)
    return search_commands(session, q)


@router.post("/commands/{command_key}/run", response_model=CommandRunResult)
def command_run(command_key: str, request: CommandRunRequest | None = None, session: Session = Depends(get_session)) -> CommandRunResult:
    require_command_palette(session)
    return run_command(session, command_key, request or CommandRunRequest())


@router.get("/conversations", response_model=list[AssistantConversationRead])
def conversations(session: Session = Depends(get_session)) -> list[AssistantConversation]:
    require_assistant_console(session)
    return list_conversations(session)


@router.post("/conversations", response_model=AssistantConversationRead, status_code=status.HTTP_201_CREATED)
def new_conversation(request: AssistantConversationCreate | None = None, session: Session = Depends(get_session)) -> AssistantConversation:
    require_assistant_console(session)
    return create_conversation(session, request)


@router.get("/conversations/{conversation_id}", response_model=AssistantConversationDetail)
def get_conversation(conversation_id: int, session: Session = Depends(get_session)) -> AssistantConversationDetail:
    require_assistant_console(session)
    return conversation_detail(session, get_conversation_or_404(session, conversation_id))


@router.post("/conversations/{conversation_id}/messages", response_model=AssistantResponse)
def post_message(conversation_id: int, message: AssistantMessageCreate, session: Session = Depends(get_session)) -> AssistantResponse:
    require_assistant_console(session)
    return handle_message(session, get_conversation_or_404(session, conversation_id), message)


@router.post("/conversations/{conversation_id}/archive", response_model=AssistantConversationRead)
def archive(conversation_id: int, session: Session = Depends(get_session)) -> AssistantConversation:
    require_assistant_console(session)
    conversation = archive_conversation(session, get_conversation_or_404(session, conversation_id))
    record_audit_log(session, actor="user", module="assistant", action="archive_conversation", object_type="assistant_conversation", object_id=conversation.id)
    return conversation


@router.delete("/conversations/{conversation_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete(conversation_id: int, session: Session = Depends(get_session)) -> Response:
    require_assistant_console(session)
    conversation = get_conversation_or_404(session, conversation_id)
    conversation_id_value = conversation.id
    delete_conversation(session, conversation)
    record_audit_log(session, actor="user", module="assistant", action="delete_conversation", object_type="assistant_conversation", object_id=conversation_id_value)
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.post("/history/clear")
def clear_assistant_history(session: Session = Depends(get_session)) -> dict[str, int]:
    require_assistant_console(session)
    return {"deleted_conversations": clear_history(session)}


@router.get("/proposals", response_model=list[AssistantProposalRead])
def list_proposals(status_filter: str | None = Query(default=None, alias="status"), session: Session = Depends(get_session)) -> list[AssistantProposal]:
    return proposals_for_status(session, status_filter)


@router.get("/proposals/{proposal_id}", response_model=AssistantProposalRead)
def get_proposal(proposal_id: int, session: Session = Depends(get_session)) -> AssistantProposal:
    require_assistant_console(session)
    return get_proposal_or_404(session, proposal_id)


@router.post("/proposals/{proposal_id}/validate", response_model=AssistantProposalRead)
def validate(proposal_id: int, session: Session = Depends(get_session)) -> AssistantProposal:
    require_assistant_console(session)
    proposal = get_proposal_or_404(session, proposal_id)
    validate_proposal(session, proposal)
    session.refresh(proposal)
    return proposal


@router.patch("/proposals/{proposal_id}/parameters", response_model=AssistantProposalRead)
def patch_parameters(proposal_id: int, request: AssistantProposalParameterPatch, session: Session = Depends(get_session)) -> AssistantProposal:
    require_assistant_console(session)
    proposal = get_proposal_or_404(session, proposal_id)
    try:
        return patch_proposal_parameters(session, proposal, request.parameters)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc


@router.post("/proposals/{proposal_id}/approve", response_model=AssistantProposalRead)
def approve(proposal_id: int, session: Session = Depends(get_session)) -> AssistantProposal:
    require_assistant_console(session)
    proposal = get_proposal_or_404(session, proposal_id)
    return approve_and_apply_proposal(session, proposal)


@router.post("/proposals/{proposal_id}/reject", response_model=AssistantProposalRead)
def reject(proposal_id: int, session: Session = Depends(get_session)) -> AssistantProposal:
    require_assistant_console(session)
    proposal = get_proposal_or_404(session, proposal_id)
    proposal.status = "rejected"
    proposal.updated_at = utc_now()
    session.add(proposal)
    session.commit()
    session.refresh(proposal)
    record_audit_log(session, actor="user", module="assistant", action="reject_assistant_proposal", object_type="assistant_proposal", object_id=proposal.id)
    return proposal


@router.post("/proposals/{proposal_id}/cancel", response_model=AssistantProposalRead)
def cancel(proposal_id: int, session: Session = Depends(get_session)) -> AssistantProposal:
    require_assistant_console(session)
    proposal = get_proposal_or_404(session, proposal_id)
    proposal.status = "cancelled"
    proposal.updated_at = utc_now()
    session.add(proposal)
    session.commit()
    session.refresh(proposal)
    record_audit_log(session, actor="user", module="assistant", action="cancel_assistant_proposal", object_type="assistant_proposal", object_id=proposal.id)
    return proposal


@router.get("/action-logs", response_model=list[AssistantActionLogRead])
def action_logs(session: Session = Depends(get_session)) -> list[AssistantActionLog]:
    return list(session.exec(select(AssistantActionLog).order_by(AssistantActionLog.created_at.desc())).all())


@router.post("/context/preview")
def preview_context(
    target_date: date | None = Query(default=None),
    mode: str = Query(default="standard"),
    session: Session = Depends(get_session),
):
    require_assistant_console(session)
    return context_preview(session, target_date=target_date, mode=mode)
