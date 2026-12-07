"""Candidate search for recall. BM25 in phase 1; embeddings can implement the same interface."""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import Protocol

from rank_bm25 import BM25Okapi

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
