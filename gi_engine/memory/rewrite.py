"""Query rewriting for recall search: a question becomes a short cue of its numbers and key
words. Quiz framing (question words, auxiliaries, filler) and proper names are dropped, so
the dense side compares meaning, not story framing. Deterministic, locale data only."""

from __future__ import annotations

import re
from collections.abc import Iterable

from gi_engine.text import fold, words

_DIGIT = re.compile(r"\d")
_TOKEN = re.compile(r"[0-9]+(?:[/.,][0-9]+)*|[^\W\d_]+(?:['’-][^\W\d_]+)*", re.UNICODE)
_SENTENCE_START = re.compile(r"(?:^|[.!?…]\s+)([^\W\d_][\w'’-]*)", re.UNICODE)


class QueryRewriter:
    def __init__(self, stopwords: Iterable[str], framing: Iterable[str]) -> None:
        self._drop = {fold(w) for w in (*stopwords, *framing)}

    @staticmethod
    def _names(cue: str) -> set[str]:
        """Capitalised words that do not start a sentence: names like Kofi or Amina."""
        starts = {m.start(1) for m in _SENTENCE_START.finditer(cue)}
        return {
            fold(m.group(0))
            for m in _TOKEN.finditer(cue)
            if m.group(0)[0].isupper() and m.start() not in starts
        }

    def rewrite(self, cue: str) -> str:
        names = self._names(cue)
        kept = []
        for m in _TOKEN.finditer(cue):
            surface = m.group(0)
            parts = words(surface)  # "arrive-t-il" -> arrive, t, il
            framing = fold(surface) in self._drop or all(
                w in self._drop or len(w) <= 1 for w in parts
            )
            if _DIGIT.search(surface) or not (framing or fold(surface) in names):
                kept.append(surface.lower())
        return " ".join(kept) or cue
