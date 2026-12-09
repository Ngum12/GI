"""Sentence alignment for the local voice backend, which returns plain text without ids.

Split into sentences, classify each, and cite recalled items for each claim sentence by
lexical overlap. Classification fails closed: anything with content words that is not a
pure question becomes a claim, so it must align to memory or be blocked by the verifier. A
sentence ending in "?" is a pure question only when locale data says it asserts nothing (no
tag ending like "..., was it?", no hedge like "I think X?"); see QuestionMarkers.
A sentence that only says GI was not taught something ("Nobody has taught me that yet.",
locale patterns in voice_guards.yaml) is meta; the verifier still checks its topic words.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence

from gi_engine.locales import QuestionMarkers
from gi_engine.memory.models import RecalledItem
from gi_engine.text import content_tokens, fold
from gi_engine.voice import config
from gi_engine.voice.models import Sentence, SentenceType

# Split after . ! ? or an ellipsis, allowing French spacing before ! and ?.
_SENTENCE_END = re.compile(r"(?<=[.!?…])\s+(?=\S)")


def split_sentences(text: str) -> list[str]:
    text = re.sub(r"\s+([!?;:])", r" \1", text.strip())  # keep "Keyoŋe !" together
    parts = [p.replace(" ", " ").strip() for p in _SENTENCE_END.split(text)]
    return [p for p in parts if p]


def says_not_taught(sentence: str, patterns: Sequence[re.Pattern[str]]) -> bool:
    """A statement saying only that GI was not taught something (not a question)."""
    if sentence.rstrip().endswith("?"):
        return False
    folded = fold(sentence).replace("’", "'")
    return any(p.search(folded) for p in patterns)


def classify(
    sentence: str,
    stopwords: Iterable[str],
    meta_phrases: Iterable[str],
    questions: QuestionMarkers,
    not_taught: Sequence[re.Pattern[str]] = (),
) -> SentenceType:
    folded = fold(sentence)
    if any(fold(p) in folded for p in meta_phrases if p) or says_not_taught(sentence, not_taught):
        return SentenceType.META
    if questions.is_pure_question(sentence):
        return SentenceType.QUESTION
    if not content_tokens(sentence, stopwords):
        return SentenceType.FEELING
    return SentenceType.CLAIM


def _covered(tokens: set[str], sources: Iterable[str], stop: tuple[str, ...]) -> set[str]:
    source_tokens = {t for s in sources for t in content_tokens(s, stop)}
    prefixes = {t[:4] for t in source_tokens if len(t) >= 4}
    return {t for t in tokens if t in source_tokens or (len(t) >= 4 and t[:4] in prefixes)}


def coverage(sentence: str, sources: Iterable[str], stopwords: Iterable[str]) -> float:
    stop = tuple(stopwords)
    tokens = set(content_tokens(sentence, stop))
    if not tokens:
        return 0.0
    return len(_covered(tokens, sources, stop)) / len(tokens)


def cite(sentence: str, recalled: list[RecalledItem], stopwords: Iterable[str]) -> list[str]:
    """Greedy cover: the fewest recalled items that explain the sentence's content words.
    Returns no ids when together they cover less than ALIGN_MIN_COVERAGE of them."""
    stop = tuple(stopwords)
    tokens = set(content_tokens(sentence, stop))
    if not tokens:
        return []
    cover = {
        r.item.id: _covered(tokens, [r.item.claim, r.item.child_words], stop) for r in recalled
    }
    chosen: list[str] = []
    covered: set[str] = set()
    while True:
        best = max(
            (i for i in cover if i not in chosen),
            key=lambda i: (len(cover[i] - covered), -list(cover).index(i)),
            default=None,
        )
        if best is None or not cover[best] - covered:
            break
        chosen.append(best)
        covered |= cover[best]
    return chosen if len(covered) / len(tokens) >= config.ALIGN_MIN_COVERAGE else []


def align(
    text: str,
    recalled: list[RecalledItem],
    stopwords: Iterable[str],
    meta_phrases: Iterable[str],
    questions: QuestionMarkers,
    not_taught: Sequence[re.Pattern[str]] = (),
) -> list[Sentence]:
    stop, meta = tuple(stopwords), tuple(meta_phrases)
    sentences = []
    for part in split_sentences(text):
        kind = classify(part, stop, meta, questions, not_taught)
        ids = cite(part, recalled, stop) if kind == SentenceType.CLAIM else []
        sentences.append(Sentence(text=part, type=kind, memory_ids=ids))
    return sentences


def normalize(
    sentences: list[Sentence],
    recalled: list[RecalledItem],
    stopwords: Iterable[str],
    meta_phrases: Iterable[str],
    questions: QuestionMarkers,
    not_taught: Sequence[re.Pattern[str]] = (),
) -> list[Sentence]:
    """One sentence per entry, typed by our code, never by the voice model's label (the same
    rules for both backends). Pure questions, meta lines and contentless exclamations are
    settled here; every other sentence, including one ending in "?" that asserts something,
    comes back as a CLAIM candidate citing the entry's memory ids
    (given by the anthropic backend, or by alignment for the local one). The verifier then
    asks the verify model whether each candidate is a statement or a feeling."""
    stop, meta = tuple(stopwords), tuple(meta_phrases)
    out = []
    for s in sentences:
        for part in split_sentences(s.text) or [s.text]:
            kind = classify(part, stop, meta, questions, not_taught)
            ids: list[str] = []
            if kind == SentenceType.CLAIM:
                ids = list(s.memory_ids)
            out.append(Sentence(text=part, type=kind, memory_ids=ids))
    return out
