from __future__ import annotations

from fastapi import Depends, HTTPException, Request, status
from sqlmodel import Session

from ..database import get_session
from ..models import AuthSession, UserAuth
from .sessions import validate_access_token


def bearer_token_from_request(request: Request) -> str:
    header = request.headers.get("authorization", "")
    scheme, _, token = header.partition(" ")
    if scheme.lower() != "bearer" or not token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Authentication required")
    return token


def get_current_auth(request: Request, session: Session = Depends(get_session)) -> tuple[UserAuth, AuthSession]:
    state_user = getattr(request.state, "auth_user", None)
    state_session = getattr(request.state, "auth_session", None)
    if state_user is not None and state_session is not None:
        return state_user, state_session
    return validate_access_token(session, bearer_token_from_request(request))

