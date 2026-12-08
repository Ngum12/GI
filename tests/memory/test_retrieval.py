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
from gi_engine.memory.rewrite import QueryRewriter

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


# ---------------------------------------------------------------- explain and query rewriting

FRAMING = Locales().query_framing()


def test_explain_agrees_with_search() -> None:
    cue = "Why must the halves be equal and the bottom number?"
    for retriever in (BM25Retriever(STOP), HybridRetriever(FakeEmbedder(), STOP)):
        found = ids(retriever.search(cue, ITEMS, 8))
        ranked = sorted(
            (r for r in retriever.explain(cue, ITEMS) if r.rank is not None),
            key=lambda r: r.rank,
        )
        assert [r.item_id for r in ranked] == found


def test_explain_reports_similarity_and_misses() -> None:
    rows = {r.item_id: r for r in HybridRetriever(FakeEmbedder(), STOP).explain("sun", ITEMS)}
    assert rows["m2"].rank == 1 and rows["m2"].dense_rank == 1
    assert rows["m2"].similarity == pytest.approx(1.0)
    assert rows["m0"].rank is None and rows["m0"].lexical_rank is None
    assert rows["m0"].similarity == pytest.approx(0.0)


def test_rewrite_none_is_the_default_and_unchanged() -> None:
    rewriter = QueryRewriter(STOP, FRAMING)
    cue = "When we make halves, what must be true about the two pieces?"
    plain = HybridRetriever(FakeEmbedder(), STOP)
    off = HybridRetriever(FakeEmbedder(), STOP, rewriter=rewriter, rewrite="none")
    assert config.HYBRID_QUERY_REWRITE in config.QUERY_REWRITE_MODES
    assert off.cues(cue) == (cue, cue)
    assert ids(plain.search(cue, ITEMS, 8)) == ids(off.search(cue, ITEMS, 8))


def test_rewrite_modes_choose_which_side_sees_the_rewritten_cue() -> None:
    rewriter = QueryRewriter(STOP, FRAMING)
    cue = "What does Amina's plant need in the dark?"
    rewritten = rewriter.rewrite(cue)
    dense = HybridRetriever(FakeEmbedder(), STOP, rewriter=rewriter, rewrite="dense")
    both = HybridRetriever(FakeEmbedder(), STOP, rewriter=rewriter, rewrite="both")
    assert dense.cues(cue) == (cue, rewritten)
    assert both.cues(cue) == (rewritten, rewritten)


def test_rewrite_mode_is_checked() -> None:
    with pytest.raises(ValueError):
        HybridRetriever(FakeEmbedder(), STOP, rewrite="sometimes")
    with pytest.raises(ValueError):
        HybridRetriever(FakeEmbedder(), STOP, rewrite="dense")  # no rewriter


@pytest.mark.parametrize(
    ("cue", "expected"),
    [
        ("If Amina takes 3/8 of the cake, how much is left?", "takes 3/8 cake left"),
        (
            "What happens to a plant kept in the dark for a week?",
            "plant kept dark week",
        ),
        ("Pourquoi la plante de Moussa devient-elle jaune ?", "plante jaune"),
        ("Est-ce que 1/2 est plus grand que 1/4 ?", "1/2 plus grand 1/4"),
    ],
)
def test_rewriter_drops_framing_and_names_keeps_numbers_and_nouns(cue: str, expected: str) -> None:
    assert QueryRewriter(STOP, FRAMING).rewrite(cue) == expected


def test_rewriter_never_returns_an_empty_cue() -> None:
    assert QueryRewriter(STOP, FRAMING).rewrite("What is it?") == "What is it?"


# ---------------------------------------------------------------- reranking


class FakeReranker:
    """Scores a text by how many of the query's axis words it shares (deterministic)."""

    model_name = "fake-reranker"

    def __init__(self, scores: dict[str, float]) -> None:
        self.scores = scores
        self.calls = 0

    def score(self, query: str, texts: Sequence[str]) -> list[float]:
        self.calls += 1
        return [next((v for k, v in self.scores.items() if k in t), 0.0) for t in texts]


def test_reranker_reorders_and_drops_low_scores() -> None:
    cue = "Why must the halves be equal and the bottom number?"
    plain = ids(HybridRetriever(FakeEmbedder(), STOP).search(cue, ITEMS, 8))
    assert set(plain) == {"m0", "m1"}
    reranker = FakeReranker({"bottom": 0.9, "same size": 0.3})
    r = HybridRetriever(FakeEmbedder(), STOP, reranker=reranker, rerank_min=0.5)
    assert ids(r.search(cue, ITEMS, 8)) == ["m1"]  # m0 scored 0.3, below 0.5
    low = HybridRetriever(FakeEmbedder(), STOP, reranker=reranker, rerank_min=0.2)
    assert ids(low.search(cue, ITEMS, 8)) == ["m1", "m0"]
    rows = {x.item_id: x for x in low.explain(cue, ITEMS)}
    assert rows["m0"].rerank_score == 0.3 and rows["m2"].rerank_score is None


def test_reranker_scores_are_cached_by_cue_and_text() -> None:
    reranker = FakeReranker({"bottom": 0.9})
    r = HybridRetriever(FakeEmbedder(), STOP, reranker=reranker, rerank_min=0.5)
    for _ in range(3):
        r.search("the bottom number", ITEMS, 8)
    assert reranker.calls == 1


def test_build_retriever_with_rerank_uses_the_lower_floor() -> None:
    r = build_retriever(STOP, "hybrid", FakeEmbedder(), reranker=FakeReranker({}), rerank=True)
    assert isinstance(r, HybridRetriever)
    assert r._min == config.RERANK_DENSE_MIN_SIMILARITY and r._reranker is not None
    plain = build_retriever(STOP, "hybrid", FakeEmbedder())
    assert plain._min == config.HYBRID_DENSE_MIN_SIMILARITY and plain._reranker is None
