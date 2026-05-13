from __future__ import annotations

from sqlmodel import Session, select

from ..core.audit_log import record_audit_log
from ..models import UserProfile, UserProfileUpdate, utc_now


def get_or_create_profile(session: Session) -> UserProfile:
    profile = session.exec(select(UserProfile).order_by(UserProfile.id)).first()
    if profile is None:
        profile = UserProfile()
        session.add(profile)
        session.commit()
        session.refresh(profile)
    return profile


def update_profile(session: Session, update: UserProfileUpdate) -> UserProfile:
    profile = get_or_create_profile(session)
    before = profile.model_dump()
    for key, value in update.model_dump(exclude_unset=True).items():
        setattr(profile, key, value)
    profile.updated_at = utc_now()
    session.add(profile)
    session.commit()
    session.refresh(profile)
    record_audit_log(session, actor="user", module="settings", action="update_profile", object_type="user_profile", object_id=profile.id, before=before, after=profile.model_dump())
    return profile
