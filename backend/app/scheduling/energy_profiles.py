from __future__ import annotations

from datetime import time

from sqlmodel import Session, select

from ..models import EnergyProfile, EnergyProfileCreate, EnergyProfileUpdate, utc_now


DEFAULT_ENERGY_PROFILES: list[EnergyProfileCreate] = []

for day in [0, 1, 2]:
    DEFAULT_ENERGY_PROFILES.extend(
        [
            EnergyProfileCreate(day_of_week=day, start_time=time(10, 0), end_time=time(12, 0), energy_level="medium"),
            EnergyProfileCreate(day_of_week=day, start_time=time(13, 0), end_time=time(17, 0), energy_level="high"),
            EnergyProfileCreate(day_of_week=day, start_time=time(19, 0), end_time=time(21, 0), energy_level="medium"),
        ]
    )

for day in [3, 4, 5]:
    DEFAULT_ENERGY_PROFILES.extend(
        [
            EnergyProfileCreate(day_of_week=day, start_time=time(12, 0), end_time=time(14, 0), energy_level="low"),
            EnergyProfileCreate(day_of_week=day, start_time=time(14, 0), end_time=time(18, 0), energy_level="medium"),
        ]
    )

DEFAULT_ENERGY_PROFILES.extend(
    [
        EnergyProfileCreate(day_of_week=6, start_time=time(12, 0), end_time=time(16, 0), energy_level="medium"),
        EnergyProfileCreate(day_of_week=6, start_time=time(17, 0), end_time=time(20, 0), energy_level="medium"),
    ]
)


def seed_default_energy_profiles(session: Session) -> None:
    for profile in DEFAULT_ENERGY_PROFILES:
        existing_profiles = list(
            session.exec(
                select(EnergyProfile)
                .where(
                    EnergyProfile.day_of_week == profile.day_of_week,
                    EnergyProfile.start_time == profile.start_time,
                    EnergyProfile.end_time == profile.end_time,
                    EnergyProfile.energy_level == profile.energy_level,
                )
                .order_by(EnergyProfile.id)
            ).all()
        )
        if not existing_profiles:
            session.add(EnergyProfile.model_validate(profile))
            continue
        existing = existing_profiles[0]
        if existing.notes is None and profile.notes:
            existing.notes = profile.notes
            session.add(existing)
        for duplicate in existing_profiles[1:]:
            session.delete(duplicate)
    session.commit()


def update_energy_profile(session: Session, profile: EnergyProfile, update: EnergyProfileUpdate) -> EnergyProfile:
    for key, value in update.model_dump(exclude_unset=True).items():
        setattr(profile, key, value)
    profile.updated_at = utc_now()
    session.add(profile)
    session.commit()
    session.refresh(profile)
    return profile
