from __future__ import annotations

from sqlmodel import Session

from .energy_profiles import seed_default_energy_profiles
from .load_limits import seed_default_load_limits


def seed_default_scheduling_data(session: Session) -> None:
    seed_default_energy_profiles(session)
    seed_default_load_limits(session)

