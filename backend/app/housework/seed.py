from __future__ import annotations

from datetime import time

from sqlmodel import Session, select

from ..config import housework_photo_dir
from ..models import CleaningTemplate, HomeRoom, HouseworkSettings, Routine


DEFAULT_ROOMS = [
    ("Kitchen", "kitchen", "high"),
    ("Bathroom", "bathroom", "high"),
    ("Bedroom", "bedroom", "medium"),
    ("Living Room", "living_room", "medium"),
    ("Entryway", "entryway", "medium"),
    ("Desk / Workspace", "workspace", "medium"),
    ("Laundry", "laundry", "medium"),
    ("Floors", "general", "medium"),
    ("Garbage / Recycling", "general", "high"),
    ("General", "general", "medium"),
]


DEFAULT_TEMPLATES = [
    ("Wipe counters and stove", "kitchen", "kitchen", "Clear counter clutter, then wipe counters and stovetop.", 15, "every 2 days", "high"),
    ("Take out garbage/recycling", "kitchen", "garbage", "Empty kitchen garbage and recycling.", 10, "weekly or as needed", "high"),
    ("Sweep kitchen floor", "kitchen", "floors", "Sweep visible kitchen floor.", 10, "weekly", "medium"),
    ("Mop kitchen floor", "kitchen", "floors", "Mop kitchen floor after sweeping.", 20, "weekly", "medium"),
    ("Wipe sink and mirror", "bathroom", "bathroom", "Wipe sink, faucet, and mirror.", 10, "weekly", "medium"),
    ("Clean toilet", "bathroom", "bathroom", "Clean toilet bowl and visible surfaces.", 10, "weekly", "high"),
    ("Clean shower/tub", "bathroom", "bathroom", "Clean shower or tub surfaces.", 20, "every 2 weeks", "medium"),
    ("Replace towels", "bathroom", "laundry", "Swap towels and place used towels in laundry.", 5, "weekly", "low"),
    ("Change sheets", "bedroom", "laundry", "Strip bed and put on clean sheets.", 15, "weekly", "medium"),
    ("Put away laundry", "bedroom", "laundry", "Put clean laundry into drawers or closet.", 15, "weekly", "medium"),
    ("Clear bedroom surfaces", "bedroom", "tidy", "Clear nightstand, dresser, and desk surfaces.", 10, "weekly", "medium"),
    ("Vacuum bedroom", "bedroom", "floors", "Vacuum visible bedroom floor.", 15, "weekly", "medium"),
    ("Clear living room surfaces", "living_room", "tidy", "Reset coffee table and visible surfaces.", 10, "weekly", "medium"),
    ("Vacuum living room", "living_room", "floors", "Vacuum living room floor.", 15, "weekly", "medium"),
    ("Reset couch/blankets", "living_room", "tidy", "Fold blankets and reset couch cushions.", 5, "weekly", "low"),
    ("Laundry load", "laundry", "laundry", "Start one laundry load or move one load forward.", 10, "weekly", "medium"),
    ("Fold laundry", "laundry", "laundry", "Fold one basket of laundry.", 20, "weekly", "medium"),
    ("Garbage/recycling out", "general", "garbage", "Take garbage or recycling out.", 10, "weekly", "high"),
    ("Quick apartment reset", "general", "tidy", "Put visible out-of-place items back where they belong.", 15, "daily or every 2 days", "medium"),
]


def seed_default_housework_data(session: Session) -> None:
    settings = session.exec(select(HouseworkSettings)).first()
    if settings is None:
        session.add(HouseworkSettings(photo_storage_folder=str(housework_photo_dir())))

    for name, room_type, priority in DEFAULT_ROOMS:
        existing = session.exec(select(HomeRoom).where(HomeRoom.name == name)).first()
        if existing is None:
            session.add(HomeRoom(name=name, room_type=room_type, priority=priority, active=True))

    for title, room_type, job_type, description, minutes, recurrence, priority in DEFAULT_TEMPLATES:
        existing = session.exec(select(CleaningTemplate).where(CleaningTemplate.title == title)).first()
        if existing is None:
            session.add(
                CleaningTemplate(
                    title=title,
                    room_type=room_type,
                    job_type=job_type,
                    description=description,
                    default_estimated_minutes=minutes,
                    default_recurrence_rule=recurrence,
                    default_priority=priority,
                    active=True,
                )
            )

    default_routines = [
        Routine(
            title="Weekly Apartment Reset",
            category="housework",
            day_of_week=6,
            start_time=time(18, 0),
            end_time=time(18, 30),
            estimated_minutes=30,
            priority="medium",
            rigidity="anchored",
            recurrence="weekly",
            status="active",
        ),
        Routine(
            title="Daily Tiny Reset",
            category="housework",
            day_of_week=None,
            start_time=None,
            end_time=None,
            estimated_minutes=10,
            priority="low",
            rigidity="flexible",
            recurrence="daily",
            status="disabled",
        ),
    ]
    for routine in default_routines:
        existing = session.exec(select(Routine).where(Routine.title == routine.title, Routine.category == "housework")).first()
        if existing is None:
            session.add(routine)

    session.commit()
