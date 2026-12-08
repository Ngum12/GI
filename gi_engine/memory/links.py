"""Link-following recall: the items a search found bring their linked items as candidates.

One hop only: links of linked items are never followed. A link counts in both directions
(the child linked the two ideas, whichever was taught first). A linked item scores link
weight (LINK_WEIGHTS by kind) x its own R_eff; with several links to it, the best one counts.
Linked candidates only fill places the search left free, up to the recall limit, so they
never push out an item the search found.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence

from gi_engine.memory import config
from gi_engine.memory.models import MemoryItem


def link_candidates(
    found: Sequence[MemoryItem],
    items: Mapping[str, MemoryItem],
    r_eff: Callable[[MemoryItem], float],
) -> list[tuple[MemoryItem, float]]:
    """(item, score) for recallable items one link away from `found`, best first. Ties keep
    the order of `items`."""
    found_ids = {i.id for i in found}
    weight: dict[str, float] = {}

    def offer(other_id: str, kind: str) -> None:
        other = items.get(other_id)
        if other is None or other.id in found_ids or not other.recallable:
            return
        weight[other.id] = max(weight.get(other.id, 0.0), config.LINK_WEIGHTS[kind])

    for item in found:
        for link in item.links:  # outgoing
            offer(link.target_id, link.kind.value)
    for other in items.values():  # incoming
        for link in other.links:
            if link.target_id in found_ids:
                offer(other.id, link.kind.value)
    order = {item_id: n for n, item_id in enumerate(items)}
    scored = [(items[i], w * r_eff(items[i])) for i, w in weight.items()]
    scored = [(i, s) for i, s in scored if s > 0.0]
    return sorted(scored, key=lambda t: (-t[1], order[t[0].id]))


def with_links(
    found: Sequence[MemoryItem],
    items: Mapping[str, MemoryItem],
    r_eff: Callable[[MemoryItem], float],
    k: int = config.RECALL_TOP_K,
) -> list[MemoryItem]:
    """The search's items, then linked candidates in the places left, up to k."""
    extra = link_candidates(found, items, r_eff)
    return [*found, *(i for i, _ in extra)][: max(k, len(found))]
