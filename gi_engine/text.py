"""Language-neutral text helpers shared by retrieval, the reteach check and the verifier."""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable

_WORD = re.compile(r"[0-9]+(?:[/.,][0-9]+)*|[^\W\d_]+", re.UNICODE)
_MIN_STEM_LEN = 4


def fold(text: str) -> str:
    """Lowercase and strip accents, so "lumière" matches "lumiere"."""
    decomposed = unicodedata.normalize("NFKD", text.lower())
    return "".join(ch for ch in decomposed if not unicodedata.combining(ch))


def words(text: str) -> list[str]:
    """Word and number tokens, accent-folded. Fractions like 3/4 stay one token."""
    return _WORD.findall(fold(text))


def stem(token: str) -> str:
    """A deliberately tiny plural stripper that works the same for English and French."""
    if len(token) >= _MIN_STEM_LEN and token[-1] in "sx" and token[-2:] != "ss":
        return token[:-1]
    return token


def content_tokens(text: str, stopwords: Iterable[str] = ()) -> list[str]:
    stop = {fold(s) for s in stopwords}
    return [stem(t) for t in words(text) if t not in stop]


def jaccard(a: Iterable[str], b: Iterable[str]) -> float:
    sa, sb = set(a), set(b)
    if not sa and not sb:
        return 0.0
    return len(sa & sb) / len(sa | sb)
