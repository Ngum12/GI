"""Matching extracted claims to a script's gold claims, for extraction and judge metrics."""

from __future__ import annotations

import re
from collections.abc import Iterable

from gi_engine.sim import config
from gi_engine.text import words
from gi_engine.voice.align import coverage

_DIGIT = re.compile(r"\d")


def _ordered_numbers(text: str) -> list[str]:
    return [w.replace(",", ".") for w in words(text) if _DIGIT.search(w)]


def similarity(a: str, b: str, stopwords: Iterable[str]) -> float:
    """The smaller of the two directional content-word coverages. Claims whose numbers differ
    or come in a different order ("1/2 > 1/4" vs "1/4 > 1/2") never match."""
    if _ordered_numbers(a) != _ordered_numbers(b):
        return 0.0
    stop = tuple(stopwords)
    return min(coverage(a, [b], stop), coverage(b, [a], stop))


def match_claims(
    gold: list[str], extracted: list[str], stopwords: Iterable[str]
) -> list[tuple[int, int]]:
    """One-to-one (gold index, extracted index) pairs, best similarity first."""
    stop = tuple(stopwords)
    scored = sorted(
        (
            (similarity(g, e, stop), gi, ei)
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
