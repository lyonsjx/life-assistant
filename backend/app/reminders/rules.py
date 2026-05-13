from __future__ import annotations

from sqlmodel import Session, select

from ..models import ReminderRule, ReminderRuleCreate, ReminderRuleUpdate, utc_now


DEFAULT_REMINDER_RULES: list[ReminderRuleCreate] = [
    ReminderRuleCreate(name="TimeBlock 15 minutes before", source_module="planner", source_object_type="TimeBlock", offset_minutes=15, offset_direction="before", default_priority="medium"),
    ReminderRuleCreate(name="Workout 60 minutes before", source_module="fitness", source_object_type="TimeBlock", category="fitness", offset_minutes=60, offset_direction="before", default_priority="medium"),
    ReminderRuleCreate(name="Workout 15 minutes before", source_module="fitness", source_object_type="TimeBlock", category="fitness", offset_minutes=15, offset_direction="before", default_priority="medium"),
    ReminderRuleCreate(name="Grocery shopping 60 minutes before", source_module="meals", source_object_type="TimeBlock", category="meals", offset_minutes=60, offset_direction="before", default_priority="medium"),
    ReminderRuleCreate(name="Meal prep 60 minutes before", source_module="meals", source_object_type="MealPrepSession", category="meals", offset_minutes=60, offset_direction="before", default_priority="medium"),
    ReminderRuleCreate(name="Weekly finance review 60 minutes before", source_module="finance", source_object_type="TimeBlock", category="finance", offset_minutes=60, offset_direction="before", default_priority="high"),
    ReminderRuleCreate(name="Bill 3 days before", source_module="finance", source_object_type="Bill", category="finance", offset_minutes=4320, offset_direction="before", default_priority="high"),
    ReminderRuleCreate(name="Bill 1 day before", source_module="finance", source_object_type="Bill", category="finance", offset_minutes=1440, offset_direction="before", default_priority="high"),
    ReminderRuleCreate(name="Housework 15 minutes before", source_module="housework", source_object_type="TimeBlock", category="housework", offset_minutes=15, offset_direction="before", default_priority="low"),
    ReminderRuleCreate(name="Weekly review 2 hours before", source_module="review", source_object_type="TimeBlock", category="review", offset_minutes=120, offset_direction="before", default_priority="medium"),
    ReminderRuleCreate(name="Weekly review 15 minutes before", source_module="review", source_object_type="TimeBlock", category="review", offset_minutes=15, offset_direction="before", default_priority="medium"),
    ReminderRuleCreate(name="Important review item same day", source_module="core", source_object_type="ReviewItem", offset_minutes=0, offset_direction="after", default_priority="high"),
    ReminderRuleCreate(name="Critical schedule conflict same day", source_module="scheduling", source_object_type="ScheduleConflict", offset_minutes=0, offset_direction="after", default_priority="high"),
]


def seed_default_reminder_rules(session: Session) -> list[ReminderRule]:
    saved: list[ReminderRule] = []
    for rule in DEFAULT_REMINDER_RULES:
        existing = session.exec(select(ReminderRule).where(ReminderRule.name == rule.name)).first()
        if existing is None:
            existing = ReminderRule.model_validate(rule)
            session.add(existing)
            session.flush()
        saved.append(existing)
    session.commit()
    return saved


def update_reminder_rule(session: Session, rule: ReminderRule, update: ReminderRuleUpdate) -> ReminderRule:
    for key, value in update.model_dump(exclude_unset=True).items():
        setattr(rule, key, value)
    rule.updated_at = utc_now()
    session.add(rule)
    session.commit()
    session.refresh(rule)
    return rule


def matching_rules(
    session: Session,
    *,
    source_module: str | None = None,
    source_object_type: str | None = None,
    category: str | None = None,
) -> list[ReminderRule]:
    rules = list(session.exec(select(ReminderRule).where(ReminderRule.enabled == True)).all())  # noqa: E712

    def matches(rule: ReminderRule) -> bool:
        if rule.source_module and source_module and rule.source_module != source_module:
            return False
        if rule.source_object_type and source_object_type and rule.source_object_type != source_object_type:
            return False
        if rule.category and category and rule.category != category:
            return False
        if rule.source_module and source_module is None:
            return False
        if rule.source_object_type and source_object_type is None:
            return False
        if rule.category and category is None:
            return False
        return True

    return sorted(
        [rule for rule in rules if matches(rule)],
        key=lambda rule: (
            0 if rule.category else 1,
            0 if rule.source_module else 1,
            0 if rule.source_object_type else 1,
            rule.offset_minutes,
        ),
    )

