"""Matching extracted claims to a script's gold claims, for extraction and judge metrics.
Deterministic only, never a model: words are folded, number words become digits and
irregular plurals become singular (locale data), then compared."""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping

from gi_engine.sim import config
from gi_engine.text import fold, stem, words

_DIGIT = re.compile(r"\d")
_PREFIX = 4


class Matcher:
    def __init__(self, stopwords: Iterable[str], normalization: Mapping[str, str]) -> None:
        self._stop = {fold(w) for w in stopwords}
        self._norm = dict(normalization)

    def tokens(self, text: str) -> list[str]:
        out = []
        for w in words(text):
            w = self._norm.get(w, w)
            out.append(w.replace(",", ".") if _DIGIT.search(w) else stem(w))
        return out

    def _content(self, text: str) -> list[str]:
        return [t for t in self.tokens(text) if t not in self._stop]

    def _numbers(self, text: str) -> list[str]:
        return [t for t in self.tokens(text) if _DIGIT.search(t)]

    @staticmethod
    def _coverage(a: list[str], b: list[str]) -> float:
        if not a:
            return 0.0
        bs = set(b)
        prefixes = {t[:_PREFIX] for t in bs if len(t) >= _PREFIX}
        hits = sum(1 for t in a if t in bs or (len(t) >= _PREFIX and t[:_PREFIX] in prefixes))
        return hits / len(a)

    def similarity(self, a: str, b: str) -> float:
        """The smaller of the two directional content-word coverages. Claims whose numbers
        differ or come in a different order ("1/2 > 1/4" vs "1/4 > 1/2") never match."""
        if self._numbers(a) != self._numbers(b):
            return 0.0
        ca, cb = self._content(a), self._content(b)
        return min(self._coverage(ca, cb), self._coverage(cb, ca))

    def match(self, gold: list[str], extracted: list[str]) -> list[tuple[int, int]]:
        """One-to-one (gold index, extracted index) pairs, best similarity first."""
        scored = sorted(
            (
                (self.similarity(g, e), gi, ei)
                for gi, g in enumerate(gold)
                for ei, e in enumerate(extracted)
            ),
            key=lambda t: (-t[0], t[1], t[2]),
        )
        used_g: set[int] = set()
        used_e: set[int] = set()
        pairs = []
        for score, gi, ei in scored:
            if score < config.EXTRACTION_MATCH_MIN:
                break
            if gi in used_g or ei in used_e:
                continue
            used_g.add(gi)
            used_e.add(ei)
            pairs.append((gi, ei))
        return sorted(pairs)
