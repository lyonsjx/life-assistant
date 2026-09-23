from __future__ import annotations

from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass

from sqlalchemy import func
from sqlmodel import Session, select

from ..models import LiftingSetLog


def normalized_lifting_exercise_name(value: str) -> str:
    """Normalize the part of a logged-set identity users can type."""
    return value.strip().lower()


def lifting_set_identity(log: LiftingSetLog) -> tuple[int, str, int] | None:
    """Return the one-set-per-exercise identity for workout-backed logs."""
    if log.lifting_workout_id is None:
        return None
    return (
        log.lifting_workout_id,
        normalized_lifting_exercise_name(log.exercise_name),
        log.set_number,
    )


def canonical_lifting_set_logs(logs: Iterable[LiftingSetLog]) -> list[LiftingSetLog]:
    """Keep the earliest saved record for each workout/exercise/set slot.

    A phone can lose the response after the server has already committed a
    set.  The later retry is not a second completed set, so the earliest
    record is the safest canonical value to show and use in calculations.
    Logs without a workout stay untouched because they have no stable slot.
    """
    selected: list[LiftingSetLog] = []
    seen: set[tuple[int, str, int]] = set()
    for log in sorted(logs, key=lambda item: (item.created_at, item.id or 0)):
        identity = lifting_set_identity(log)
        if identity is not None and identity in seen:
            continue
        if identity is not None:
            seen.add(identity)
        selected.append(log)
    return selected


@dataclass(frozen=True)
class DuplicateLiftingSetLogGroup:
    lifting_workout_id: int
    exercise_name: str
    set_number: int
    canonical_log: LiftingSetLog
    duplicate_logs: tuple[LiftingSetLog, ...]


def duplicate_lifting_set_log_groups(logs: Iterable[LiftingSetLog]) -> list[DuplicateLiftingSetLogGroup]:
    grouped: dict[tuple[int, str, int], list[LiftingSetLog]] = defaultdict(list)
    for log in logs:
        identity = lifting_set_identity(log)
        if identity is not None:
            grouped[identity].append(log)

    duplicates: list[DuplicateLiftingSetLogGroup] = []
    for identity, group in grouped.items():
        ordered = sorted(group, key=lambda item: (item.created_at, item.id or 0))
        if len(ordered) > 1:
            duplicates.append(
                DuplicateLiftingSetLogGroup(
                    lifting_workout_id=identity[0],
                    exercise_name=ordered[0].exercise_name,
                    set_number=identity[2],
                    canonical_log=ordered[0],
                    duplicate_logs=tuple(ordered[1:]),
                )
            )
    return sorted(
        duplicates,
        key=lambda item: (
            item.canonical_log.created_at,
            item.lifting_workout_id,
            item.exercise_name,
            item.set_number,
        ),
    )


def find_existing_lifting_set_log(
    session: Session,
    *,
    lifting_workout_id: int,
    exercise_name: str,
    set_number: int,
) -> LiftingSetLog | None:
    """Find the original saved set for an idempotent logger retry."""
    return session.exec(
        select(LiftingSetLog)
        .where(
            LiftingSetLog.lifting_workout_id == lifting_workout_id,
            func.lower(func.trim(LiftingSetLog.exercise_name)) == normalized_lifting_exercise_name(exercise_name),
            LiftingSetLog.set_number == set_number,
        )
        .order_by(LiftingSetLog.created_at, LiftingSetLog.id)
    ).first()
