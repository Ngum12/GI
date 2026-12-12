"""A memory item's claim said back word for word inside a locale frame ("You said {claim}.",
"Today you taught me that {claim}."). Nothing in the claim is changed but its first letter,
lowered unless the word is a name, and its end mark: wrong facts stay wrong (faithful)."""

from __future__ import annotations

import re
from collections.abc import Collection, Iterable

from gi_engine.locales import Locales
from gi_engine.text import fold
from gi_engine.voice import config

_END = " .!;:"
_WORD = re.compile(r"[^\W\d_][\w'’-]*")
_SENTENCE_START = re.compile(r"(?:^|[.!?…]\s+)$")


def names_in(texts: Iterable[str]) -> frozenset[str]:
    """Words the child wrote with a capital in the middle of a sentence: names (folded)."""
    found: set[str] = set()
    for text in texts:
        for m in _WORD.finditer(text):
            word = m.group()
            if word[:1].isupper() and not _SENTENCE_START.search(text[: m.start()]):
                found.add(fold(word))
    return frozenset(found)


def clause(claim: str, names: Collection[str] = ()) -> str:
    text = claim.strip().rstrip(_END)
    first = text.split(" ", 1)[0].strip(",")
    keep = (
        (first.isupper() and len(first) > 1)  # an acronym
        or first == "I"
        or first.startswith(("I'", "I’"))
        or fold(first) in names
    )
    return text if keep or not text else text[:1].lower() + text[1:]


def framed(
    locales: Locales,
    language: str,
    key: str,
    vowel_key: str,
    claim: str,
    names: Collection[str] = (),
) -> str:
    said = clause(claim, names)
    vowel = fold(said[:1]) in config.VOWEL_LETTERS
    return locales.text(language, vowel_key if vowel else key).format(claim=said)
