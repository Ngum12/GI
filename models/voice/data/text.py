"""Language-neutral text helpers shared by the corpus filters."""

from __future__ import annotations

import re
import unicodedata

WORD_RE = re.compile(r"[^\W\d_]+(?:['’][^\W\d_]+)*", re.UNICODE)
SENTENCE_RE = re.compile(r"(?<=[.!?…»\"”])\s+|\n+")


def strip_accents(s: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def words(text: str) -> list[str]:
    """Lower-cased, accent-free word tokens. French elisions (l', d', qu') are split off."""
    out: list[str] = []
    for w in WORD_RE.findall(text):
        for part in re.split(r"['’]", w):
            if part:
                out.append(strip_accents(part.casefold()))
    return out


def sentences(text: str) -> list[str]:
    return [s.strip() for s in SENTENCE_RE.split(text) if s and s.strip()]


def word_count(text: str) -> int:
    return len(text.split())


class Stemmer:
    """Suffix stripping driven by the locale `endings` table, so inflected forms meet their base."""

    def __init__(self, endings: list[list[str]]):
        self._endings = sorted(((e[0], e[1]) for e in endings), key=lambda p: -len(p[0]))

    def variants(self, word: str) -> set[str]:
        out = {word}
        for suffix, repl in self._endings:
            if word.endswith(suffix) and len(word) - len(suffix) >= 3:
                out.add(word[: -len(suffix)] + repl)
        return out

    def base(self, word: str) -> str:
        """A deterministic canonical form: the shortest variant, ties broken alphabetically."""
        return min(self.variants(word), key=lambda v: (len(v), v))
