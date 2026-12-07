from __future__ import annotations

import math
from collections.abc import Sequence
from datetime import UTC, datetime

import pytest

from gi_engine.locales import Locales
from gi_engine.memory import config
from gi_engine.memory.models import CardState, ItemKind, Language, MemoryItem
from gi_engine.memory.retrieval import (
    BM25Retriever,
    HybridRetriever,
    LocalEmbedder,
    build_retriever,
)

T0 = datetime(2026, 1, 5, tzinfo=UTC)
STOP = Locales().stopwords()

# Meaning axes for the fake embedder: a text's vector counts the axis words it contains.
AXES = [
    ("equal", ("same size", "equal", "halves", "half", "moitié", "pareil")),
    ("bottom", ("bottom", "below", "under the line", "denominator", "du bas")),
    ("light", ("light", "sun", "lumière", "window", "dark")),
    ("food", ("food", "eat", "nourriture")),
]


class FakeEmbedder:
    """Deterministic stand-in for BGE-M3: similar meaning, similar vector."""

    model_name = "fake"

    def __init__(self) -> None:
        self.calls: list[str] = []

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        self.calls += list(texts)
        out = []
        for text in texts:
            low = text.lower()
            v = [float(sum(low.count(w) for w in words)) for _, words in AXES]
            norm = math.sqrt(sum(x * x for x in v))
            out.append([x / norm for x in v] if norm else [0.0] * len(v))
        return out


def item(n: int, claim: str) -> MemoryItem:
    return MemoryItem(
        id=f"m{n}",
        agent_id="gi",
        created_at=T0,
        claim=claim,
        child_words=claim.lower(),
        language=Language.EN,
        kind=ItemKind.FACT,
        card=CardState(state=2, stability=1.0, difficulty=5.0, due=T0, last_review=T0),
    )


ITEMS = [
    item(0, "The parts must be the same size."),
    item(1, "The bottom number says how many parts you cut."),
    item(2, "Plants need light."),
]


def ids(found: list[MemoryItem]) -> list[str]:
    return [i.id for i in found]


def test_reworded_question_is_found_by_meaning() -> None:
    cue = "When we make halves, what must be true about the two pieces?"
    assert ids(BM25Retriever(STOP).search(cue, ITEMS, 8)) == []  # no shared word
    assert ids(HybridRetriever(FakeEmbedder(), STOP).search(cue, ITEMS, 8)) == ["m0"]


def test_unrelated_question_finds_nothing() -> None:
    cue = "What is the capital of France?"
    assert HybridRetriever(FakeEmbedder(), STOP).search(cue, ITEMS, 8) == []


def test_lexical_match_is_kept_below_the_dense_floor() -> None:
    cue = "How many parts?"  # shares "parts" with m0 and m1; no meaning axis at all
    found = ids(HybridRetriever(FakeEmbedder(), STOP).search(cue, ITEMS, 8))
    assert set(found) == {"m0", "m1"}


def test_item_found_both_ways_ranks_first() -> None:
    cue = "Do plants need sun and light?"
    found = ids(HybridRetriever(FakeEmbedder(), STOP).search(cue, ITEMS, 8))
    assert found[0] == "m2"


def test_top_k_and_deterministic_ties() -> None:
    same = [item(n, "The parts must be equal.") for n in range(5)]
    retriever = HybridRetriever(FakeEmbedder(), STOP)
    first = ids(retriever.search("Are the parts equal?", same, 3))
    assert first == ["m0", "m1", "m2"]
    assert ids(retriever.search("Are the parts equal?", same, 3)) == first


def test_embeddings_are_cached_by_text() -> None:
    embedder = FakeEmbedder()
    retriever = HybridRetriever(embedder, STOP)
    retriever.search("Do plants need light?", ITEMS, 8)
    retriever.search("Do plants need light?", ITEMS, 8)
    assert len(embedder.calls) == len(set(embedder.calls)) == len(ITEMS) + 1


def test_dense_floor_is_configurable() -> None:
    cue = "When we make halves, what must be true about the two pieces?"
    strict = HybridRetriever(FakeEmbedder(), STOP, dense_min_similarity=1.01)
    assert strict.search(cue, ITEMS, 8) == []


def test_build_retriever_by_name_and_env(monkeypatch: pytest.MonkeyPatch) -> None:
    assert isinstance(build_retriever(STOP, "bm25"), BM25Retriever)
    assert isinstance(build_retriever(STOP, "hybrid", FakeEmbedder()), HybridRetriever)
    monkeypatch.setenv(config.RETRIEVER_ENV, "bm25")
    assert isinstance(build_retriever(STOP), BM25Retriever)
    monkeypatch.delenv(config.RETRIEVER_ENV)
    assert config.DEFAULT_RETRIEVER == "hybrid"
    with pytest.raises(ValueError, match="unknown retriever"):
        build_retriever(STOP, "magic")


def test_local_embedder_loads_lazily() -> None:
    embedder = LocalEmbedder()
    assert embedder.model_name == config.EMBEDDING_MODEL and embedder._model is None


def test_memory_engine_recalls_through_hybrid_search(clock) -> None:  # noqa: ANN001
    from gi_engine.events import EventLog
    from gi_engine.memory import MemoryEngine, MemorySession
    from gi_engine.rng import IdFactory, make_rng
    from gi_engine.store import InMemoryStore

    from .conftest import FixedRng, claim

    store = InMemoryStore()
    events = EventLog(store, clock, IdFactory(make_rng(7, "e")))
    engine = MemoryEngine(
        store,
        events,
        IdFactory(make_rng(7, "i")),
        clock,
        HybridRetriever(FakeEmbedder(), STOP),
        STOP,
    )
    engine.teach("gi", [claim("The parts must be the same size.")])
    session = MemorySession("gi", "s1")
    recalled = engine.recall(
        "gi", "When we make halves, what is true?", rng=FixedRng([0.0]), session=session
    )
    assert [r.item.claim for r in recalled] == ["The parts must be the same size."]


def test_retrieval_eval_labels_cover_every_gold_claim_and_bm25_scores() -> None:
    from gi_engine.sim.retrieval_eval import evaluate, load_cases

    cases = load_cases()
    assert {c.language for c in cases} == {"en", "fr"}
    scores = evaluate(BM25Retriever(STOP), cases, config.RECALL_TOP_K)
    assert scores.queries > 30 and 0.0 <= scores.hit_at_k <= 1.0
    hybrid = evaluate(HybridRetriever(FakeEmbedder(), STOP), cases, config.RECALL_TOP_K)
    assert hybrid.queries == scores.queries
