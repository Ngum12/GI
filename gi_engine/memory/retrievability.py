from __future__ import annotations

from collections.abc import Mapping
from datetime import datetime

from gi_engine.memory import config
from gi_engine.memory.fsrs_adapter import Fsrs
from gi_engine.memory.models import MemoryItem, Status


def link_support(
    item: MemoryItem, items: Mapping[str, MemoryItem], fsrs: Fsrs, now: datetime
) -> float:
    """L = 1 - product over linked active items j of (1 - w_kind * R_j).

    Uses the linked items' raw R (not R_eff) so support does not feed back on itself.
    """
    remaining = 1.0
    for link in item.links:
        other = items.get(link.target_id)
        if other is None or other.status != Status.ACTIVE:
            continue
        remaining *= 1.0 - config.LINK_WEIGHTS[link.kind.value] * fsrs.retrievability(
            other.card, now
        )
    return 1.0 - remaining


def effective_retrievability(
    item: MemoryItem, items: Mapping[str, MemoryItem], fsrs: Fsrs, now: datetime
) -> float:
    r = fsrs.retrievability(item.card, now)
    return r + (1.0 - r) * config.ALPHA * link_support(item, items, fsrs, now)


def active_link_count(item: MemoryItem, items: Mapping[str, MemoryItem]) -> int:
    return sum(
        1
        for link in item.links
        if (other := items.get(link.target_id)) is not None and other.status == Status.ACTIVE
    )
