from __future__ import annotations

import pytest

from gi_engine.memory import MemorySession, config
from gi_engine.memory.engine import ClaimLink
from gi_engine.memory.links import link_candidates, with_links
from gi_engine.memory.models import Link, LinkKind, Status

from .conftest import FixedRng, build_engine, claim
from .test_retrieval import item

A = item(0, "Plants need light.")
B = item(1, "A mat blocks the light.")
C = item(2, "Grass goes yellow in the dark.")
D = item(3, "Roots drink water.")


def linked(*pairs: tuple[int, int, LinkKind]) -> dict:
    items = [item(n, x.claim) for n, x in enumerate((A, B, C, D))]
    for src, dst, kind in pairs:
        items[src].links.append(Link(target_id=f"m{dst}", kind=kind))
    return {i.id: i for i in items}


def r_of(values: dict[str, float]):  # noqa: ANN201
    return lambda i: values[i.id]


def test_one_hop_both_directions_scored_by_weight_times_r_eff() -> None:
    items = linked((0, 1, LinkKind.BECAUSE), (2, 0, LinkKind.RELATED), (1, 3, LinkKind.BECAUSE))
    got = link_candidates([items["m0"]], items, r_of({"m1": 0.5, "m2": 1.0, "m3": 1.0}))
    w = config.LINK_WEIGHTS
    assert [(i.id, round(s, 4)) for i, s in got] == [
        ("m2", round(w["related"] * 1.0, 4)),  # incoming link
        ("m1", round(w["because"] * 0.5, 4)),  # outgoing link
    ]  # m3 is two hops away: never followed


def test_best_link_counts_and_found_or_unrecallable_items_are_skipped() -> None:
    items = linked(
        (0, 1, LinkKind.CONTRASTS), (1, 0, LinkKind.BECAUSE), (0, 2, LinkKind.EXAMPLE_OF)
    )
    items["m2"].status = Status.SUPERSEDED
    got = link_candidates([items["m0"]], items, r_of({"m1": 1.0}))
    assert [(i.id, s) for i, s in got] == [("m1", config.LINK_WEIGHTS["because"])]
    assert link_candidates([items["m0"], items["m1"]], items, r_of({})) == []


def test_linked_items_only_fill_free_places() -> None:
    items = linked((0, 1, LinkKind.BECAUSE), (0, 2, LinkKind.RELATED))
    r = r_of({"m1": 1.0, "m2": 1.0})
    assert [i.id for i in with_links([items["m0"]], items, r, k=2)] == ["m0", "m1"]
    full = [items["m0"], items["m3"]]
    assert [i.id for i in with_links(full, items, r, k=2)] == ["m0", "m3"]
    assert with_links([], items, r, k=8) == []  # nothing found, nothing to follow


@pytest.mark.parametrize("follow", [False, True])
def test_recall_follows_links_only_when_enabled(clock, follow: bool) -> None:  # noqa: ANN001
    engine = build_engine(clock)
    engine.follow_links = follow
    first = engine.teach("gi", [claim("Plants need light to stay green.")])
    light = first[0].item_id
    engine.teach(
        "gi",
        [
            claim(
                "Under a mat the grass goes yellow.",
                links=[ClaimLink(kind=LinkKind.BECAUSE, to_memory_id=light)],
            )
        ],
    )
    session = MemorySession("gi", "s1")
    recalled = engine.recall(
        "gi", "Why is grass yellow?", rng=FixedRng([0.0, 0.0]), session=session
    )
    got = [r.item.claim for r in recalled]
    if follow:
        assert got == ["Under a mat the grass goes yellow.", "Plants need light to stay green."]
        attempt = engine._events.all()[-1].payload["attempts"][1]
        assert attempt["via"] == "link"
    else:
        assert got == ["Under a mat the grass goes yellow."]


def test_follow_links_is_on_by_default_with_its_reason() -> None:
    assert config.RECALL_FOLLOW_LINKS is True
    assert "design grounds" in config.RECALL_FOLLOW_LINKS_REASON
