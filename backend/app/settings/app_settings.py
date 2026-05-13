from __future__ import annotations

import json
from typing import Any

from sqlmodel import Session, select

from ..core.audit_log import record_audit_log
from ..models import AppSetting, AppSettingCreate, AppSettingUpdate, utc_now


def list_settings(session: Session, category: str | None = None) -> list[AppSetting]:
    statement = select(AppSetting)
    if category:
        statement = statement.where(AppSetting.category == category)
    return list(session.exec(statement.order_by(AppSetting.category, AppSetting.key)).all())


def get_setting(session: Session, key: str) -> AppSetting | None:
    return session.exec(select(AppSetting).where(AppSetting.key == key)).first()


def create_or_update_setting(session: Session, setting: AppSettingCreate) -> AppSetting:
    existing = get_setting(session, setting.key)
    if existing is None:
        db_setting = AppSetting.model_validate(setting)
        session.add(db_setting)
        session.commit()
        session.refresh(db_setting)
        record_audit_log(session, actor="user", module="settings", action="create_setting", object_type="app_setting", object_id=db_setting.id, after=db_setting.model_dump())
        return db_setting
    return update_setting(session, existing, AppSettingUpdate(value_json=setting.value_json, value_type=setting.value_type, category=setting.category, description=setting.description))


def set_setting_value(session: Session, key: str, value: Any, *, category: str = "general", description: str | None = None) -> AppSetting:
    value_type = "json"
    if isinstance(value, bool):
        value_type = "boolean"
    elif isinstance(value, (int, float)):
        value_type = "number"
    elif isinstance(value, str):
        value_type = "string"
    return create_or_update_setting(
        session,
        AppSettingCreate(key=key, value_json=json.dumps(value), value_type=value_type, category=category, description=description),
    )


def update_setting(session: Session, setting: AppSetting, update: AppSettingUpdate) -> AppSetting:
    before = setting.model_dump()
    for key, value in update.model_dump(exclude_unset=True).items():
        setattr(setting, key, value)
    setting.updated_at = utc_now()
    session.add(setting)
    session.commit()
    session.refresh(setting)
    record_audit_log(session, actor="user", module="settings", action="update_setting", object_type="app_setting", object_id=setting.id, before=before, after=setting.model_dump())
    return setting


def bulk_update_settings(session: Session, settings: list[AppSettingCreate]) -> list[AppSetting]:
    return [create_or_update_setting(session, setting) for setting in settings]
