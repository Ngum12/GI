"""Code-level checks under the extraction model. They remove; they never rewrite."""

from __future__ import annotations

import re
from collections.abc import Iterable

from gi_engine.extraction import config
from gi_engine.text import content_tokens, fold, words

_PHONE = re.compile(config.PHONE_PATTERN)
_DIGITS = re.compile(r"\d")


def looks_like_personal_data(text: str) -> bool:
    return bool(_PHONE.search(text))


def numbers(text: str) -> set[str]:
    """Number tokens, with decimal commas and points treated alike (0,5 == 0.5)."""
    return {w.replace(",", ".") for w in words(text) if _DIGITS.search(w)}


def invented_numbers(claim: str, sources: Iterable[str]) -> set[str]:
    found: set[str] = set()
    for source in sources:
        found |= numbers(source)
    return numbers(claim) - found


def unsupported_terms(claim: str, sources: Iterable[str], stopwords: Iterable[str]) -> set[str]:
    """Content words of the claim that no source word supports, allowing simple rewording
    (shared prefix of SHARED_PREFIX_LEN letters). A measurement for tests and sim-eval;
    rewording across languages is legitimate, so this is not used to drop claims."""
    stop = tuple(stopwords)
    source_tokens = {t for s in sources for t in content_tokens(s, stop)}
    prefixes = {t[: config.SHARED_PREFIX_LEN] for t in source_tokens}
    missing = set()
    for token in content_tokens(claim, stop):
        if token in source_tokens or _DIGITS.search(token):
            continue
        if len(token) >= config.SHARED_PREFIX_LEN and token[: config.SHARED_PREFIX_LEN] in prefixes:
            continue
        missing.add(fold(token))
    return missing
