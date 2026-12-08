"""Encoding repair, passage splitting and de-duplication."""

from __future__ import annotations

import hashlib
import re
import unicodedata
from collections.abc import Iterable, Iterator

import ftfy

from models.voice.data.text import word_count, words

CONTROL_RE = re.compile(r"[\u0000-\u0008\u000b\u000c\u000e-\u001f\u007f-\u009f]")
MARKUP_RE = re.compile(r"\[(?:Illustration|Footnote|Sidenote)[^\]]*\]|_|\*", re.IGNORECASE)
REPLACEMENT_CHAR = "\ufffd"


def fix_text(text: str) -> str:
    text = ftfy.fix_text(text)
    text = unicodedata.normalize("NFC", text)
    text = CONTROL_RE.sub("", text)
    return MARKUP_RE.sub("", text)


def is_heading(par: str) -> bool:
    letters = [c for c in par if c.isalpha()]
    if len(par.split()) > 8:
        return False
    return not letters or sum(c.isupper() for c in letters) / len(letters) > 0.6


def encoding_ok(text: str, max_non_letter_ratio: float) -> bool:
    if REPLACEMENT_CHAR in text:
        return False
    visible = [c for c in text if not c.isspace()]
    if not visible:
        return False
    non_letter = sum(1 for c in visible if not (c.isalpha() or c in ".,;:!?'’\"«»“”-—()…"))
    return non_letter / len(visible) <= max_non_letter_ratio


def passages(book_text: str, min_words: int, max_words: int) -> Iterator[str]:
    """Group paragraphs into passages of min..max words, never splitting a paragraph."""
    buf: list[str] = []
    n = 0
    for raw in re.split(r"\n\s*\n", book_text):
        par = " ".join(raw.split())
        if not par:
            continue
        if is_heading(par):
            if n >= min_words:
                yield "\n".join(buf)
            buf, n = [], 0
            continue
        w = word_count(par)
        if n + w > max_words and n >= min_words:
            yield "\n".join(buf)
            buf, n = [], 0
        if w > max_words:
            continue
        buf.append(par)
        n += w
    if n >= min_words:
        yield "\n".join(buf)


def dedupe_key(text: str) -> str:
    return hashlib.sha1(" ".join(words(text)).encode("utf-8")).hexdigest()


def dedupe(items: Iterable[dict], seen: set[str]) -> Iterator[dict]:
    """Drop passages whose normalised word sequence was already seen (exact duplicates)."""
    for item in items:
        key = dedupe_key(item["text"])
        if key in seen:
            continue
        seen.add(key)
        yield item
