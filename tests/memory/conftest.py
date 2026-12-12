from __future__ import annotations

from collections.abc import Callable, Iterable
from typing import Any

import pytest

from gi_engine.clock import FakeClock
from gi_engine.events import EventLog
from gi_engine.locales import Locales
from gi_engine.memory import (
    BM25Retriever,
    ClaimLink,
    ItemKind,
    Language,
    LinkKind,
    MemoryEngine,
    NewClaim,
)
from gi_engine.rng import IdFactory, make_rng
from gi_engine.store import InMemoryStore

AGENT = "gi_test"


class FixedRng:
    """An rng whose draws are scripted, for exact CLEAR / FUZZY / failed outcomes."""

    def __init__(self, values: Iterable[float]) -> None:
        self._values = list(values)

    def random(self) -> float:
        return self._values.pop(0)


def build_engine(clock: FakeClock, seed: int = 7, **options: object) -> MemoryEngine:
    store = InMemoryStore()
    events = EventLog(store, clock, IdFactory(make_rng(seed, "event_ids")))
    stopwords = Locales().stopwords()
    ids = IdFactory(make_rng(seed, "ids"))
    retriever = BM25Retriever(stopwords)
    return MemoryEngine(store, events, ids, clock, retriever, stopwords, **options)  # type: ignore[arg-type]


@pytest.fixture
def engine(clock: FakeClock) -> MemoryEngine:
    return build_engine(clock)


def claim(
    text: str,
    *,
    reason: bool = False,
    example: bool = False,
    links: list[ClaimLink] | None = None,
    correction_of: str | None = None,
    reteach_of: str | None = None,
    language: Language = Language.EN,
    **kw: Any,
) -> NewClaim:
    return NewClaim(
        claim=text,
        child_words=kw.pop("child_words", text),
        language=language,
        kind=kw.pop("kind", ItemKind.FACT),
        has_reason=reason,
        has_example=example,
        links=links or [],
        correction_of_memory_id=correction_of,
        reteach_of_memory_id=reteach_of,
    )


def link_to(index: int, kind: LinkKind = LinkKind.BECAUSE) -> ClaimLink:
    return ClaimLink(kind=kind, to_claim_index=index)


TeachFn = Callable[..., str]


@pytest.fixture
def teach_one(engine: MemoryEngine) -> TeachFn:
    def _teach(text: str, **kw: Any) -> str:
        return engine.teach(AGENT, [claim(text, **kw)])[0].item_id

    return _teach
