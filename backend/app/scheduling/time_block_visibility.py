"""Display rules for Planner blocks that are no longer actionable."""

from __future__ import annotations

from ..models import TimeBlock


HIDDEN_TIME_BLOCK_STATUSES = frozenset({"cancelled", "skipped", "archived"})


def is_visible_in_schedule(block: TimeBlock) -> bool:
    """Keep completed lifting sessions visible as history without reactivating them."""
    status = (block.status or "").casefold()
    if status in HIDDEN_TIME_BLOCK_STATUSES:
        return False
    return status != "completed" or (block.source_type or "").casefold() == "liftingworkout"
