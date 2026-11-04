"""Display rules for Planner blocks that are no longer actionable."""

from __future__ import annotations

from ..models import TimeBlock


HIDDEN_TIME_BLOCK_STATUSES = frozenset({"cancelled", "skipped", "archived"})


def is_visible_in_schedule(block: TimeBlock) -> bool:
    """Keep completed lifting sessions visible as history without reactivating them."""
    status = (block.status or "").casefold()
    if status in HIDDEN_TIME_BLOCK_STATUSES:
        return False
    title = (block.title or "").strip().casefold()
    source_type = (block.source_type or "").casefold()
    if source_type == "google_calendar" and (title == "private event" or title.startswith("private event:")):
        return False
    return status != "completed" or source_type == "liftingworkout"
