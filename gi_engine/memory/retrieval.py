"""Candidate search for recall, behind the Retriever interface: BM25, and hybrid BM25 plus
local multilingual embeddings (BGE-M3 on CPU)."""

from __future__ import annotations

import os
from collections.abc import Iterable, Sequence
from typing import Any, Protocol

from rank_bm25 import BM25Okapi

from gi_engine.memory import config
from gi_engine.memory.models import MemoryItem
from gi_engine.text import content_tokens


class Retriever(Protocol):
    def search(self, cue: str, items: Sequence[MemoryItem], k: int) -> list[MemoryItem]: ...


class BM25Retriever:
    """Ranks items sharing at least one content token with the cue, by BM25 score.

    Items are indexed by claim plus child_words. Ties keep creation order, so results are
    deterministic.
    """

    def __init__(self, stopwords: Iterable[str] = ()) -> None:
        self._stopwords = tuple(stopwords)

    def _tokens(self, text: str) -> list[str]:
        return content_tokens(text, self._stopwords)

    def search(self, cue: str, items: Sequence[MemoryItem], k: int) -> list[MemoryItem]:
        if not items:
            return []
        query = self._tokens(cue)
        if not query:
            return []
        docs = [self._tokens(f"{i.claim} {i.child_words}") for i in items]
        scores = BM25Okapi([d or ["_"] for d in docs]).get_scores(query)
        query_set = set(query)
        ranked = [
            (float(scores[n]), len(query_set & set(doc)), n)
            for n, doc in enumerate(docs)
            if query_set & set(doc)
        ]
        ranked.sort(key=lambda t: (-t[0], -t[1], t[2]))
        return [items[n] for _, _, n in ranked[:k]]


# ---------------------------------------------------------------------------- hybrid


class Embedder(Protocol):
    """Text to unit-length vectors (cosine similarity = dot product)."""

    model_name: str

    def embed(self, texts: Sequence[str]) -> list[list[float]]: ...


class LocalEmbedder:
    """A local sentence-embedding model (BGE-M3 by default), on CPU, loaded on first use.
    Needs the optional `embeddings` dependencies (sentence-transformers, torch)."""

    def __init__(
        self,
        model_name: str = config.EMBEDDING_MODEL,
        device: str = config.EMBEDDING_DEVICE,
        batch_size: int = config.EMBEDDING_BATCH_SIZE,
    ) -> None:
        self.model_name = model_name
        self._device = device
        self._batch_size = batch_size
        self._model: Any = None

    def embed(self, texts: Sequence[str]) -> list[list[float]]:
        if self._model is None:
            from sentence_transformers import SentenceTransformer

            self._model = SentenceTransformer(self.model_name, device=self._device)
        vectors = self._model.encode(
            list(texts),
            batch_size=self._batch_size,
            normalize_embeddings=True,
            convert_to_numpy=True,
            show_progress_bar=False,
        )
        return [[float(x) for x in v] for v in vectors]


class HybridRetriever:
    """BM25 plus dense embeddings, fused by reciprocal rank.

    Lexical candidates are items sharing a content word with the cue (as BM25Retriever).
    Dense candidates are items whose cosine similarity to the cue reaches
    HYBRID_DENSE_MIN_SIMILARITY, so a reworded question still finds its memory while an
    unrelated one finds nothing. Embeddings are cached by text. Ties keep creation order.
    """

    def __init__(
        self,
        embedder: Embedder,
        stopwords: Iterable[str] = (),
        dense_min_similarity: float = config.HYBRID_DENSE_MIN_SIMILARITY,
        rrf_k: int = config.HYBRID_RRF_K,
    ) -> None:
        self._embedder = embedder
        self._bm25 = BM25Retriever(stopwords)
        self._min = dense_min_similarity
        self._rrf_k = rrf_k
        self._cache: dict[str, list[float]] = {}

    @staticmethod
    def _text(item: MemoryItem) -> str:
        return f"{item.claim} {item.child_words}"

    def _vectors(self, texts: Sequence[str]) -> list[list[float]]:
        missing = list(dict.fromkeys(t for t in texts if t not in self._cache))
        if missing:
            self._cache.update(zip(missing, self._embedder.embed(missing), strict=True))
        return [self._cache[t] for t in texts]

    def similarities(self, cue: str, items: Sequence[MemoryItem]) -> list[float]:
        query, *docs = self._vectors([cue, *(self._text(i) for i in items)])
        return [sum(a * b for a, b in zip(query, d, strict=True)) for d in docs]

    def search(self, cue: str, items: Sequence[MemoryItem], k: int) -> list[MemoryItem]:
        if not items or not cue.strip():
            return []
        position = {id(item): n for n, item in enumerate(items)}
        lexical = [position[id(i)] for i in self._bm25.search(cue, items, len(items))]
        sims = self.similarities(cue, items)
        dense = sorted(
            (n for n, s in enumerate(sims) if s >= self._min), key=lambda n: (-sims[n], n)
        )
        score: dict[int, float] = {}
        for ranking in (lexical, dense):
            for rank, n in enumerate(ranking, start=1):
                score[n] = score.get(n, 0.0) + 1.0 / (self._rrf_k + rank)
        ranked = sorted(score, key=lambda n: (-score[n], n))
        return [items[n] for n in ranked[:k]]


def build_retriever(
    stopwords: Iterable[str],
    kind: str | None = None,
    embedder: Embedder | None = None,
) -> Retriever:
    """bm25 | hybrid, from the argument or the GI_RETRIEVER env var (default hybrid)."""
    kind = (kind or os.environ.get(config.RETRIEVER_ENV) or config.DEFAULT_RETRIEVER).lower()
    if kind == "bm25":
        return BM25Retriever(stopwords)
    if kind == "hybrid":
        return HybridRetriever(embedder or LocalEmbedder(), stopwords)
    raise ValueError(f"unknown retriever {kind!r}; use bm25 or hybrid")
