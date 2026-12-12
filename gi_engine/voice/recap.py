"""The goodbye recap, built from today's teaching without a model: one line per teaching turn
(the child's turn that taught something), up to config.RECAP_MAX_TURNS, newest first. A turn
that became several items says them in one line, in the order taught ("You also taught me
that the sun gives plants light and that plants use light to make their food."). Every item
is said back word for word: wrong facts are said as they were taught (faithful, not correct).
Nothing taught today: a short fixed line."""

from __future__ import annotations

from collections.abc import Sequence

from gi_engine.locales import Locales
from gi_engine.memory.models import MemoryItem
from gi_engine.text import fold
from gi_engine.voice import config
from gi_engine.voice.models import Sentence, SentenceType
from gi_engine.voice.restate import clause, names_in


def turns(items: Sequence[MemoryItem]) -> list[list[MemoryItem]]:
    """Items grouped by the teaching turn they came from (source event and time; an item
    without a source event is its own turn), oldest turn first, items in teaching order."""
    groups: dict[tuple[str, object], list[MemoryItem]] = {}
    for item in items:
        key = (item.source_event_id or item.id, item.created_at)
        groups.setdefault(key, []).append(item)
    order = sorted(enumerate(groups.values()), key=lambda x: (x[1][0].created_at, x[0]))
    return [group for _, group in order]


def _vowel(text: str) -> bool:
    return fold(text[:1]) in config.VOWEL_LETTERS


def recap(
    items: Sequence[MemoryItem], language: str, locales: Locales, known: Sequence[MemoryItem] = ()
) -> list[Sentence]:
    """items: today's items, in the order they were taught; known: every item of the GI (the
    names the child wrote, kept capitalised)."""
    own = [i for i in items if i.language.value == language] or list(items)
    newest = list(reversed(turns(own)))[: config.RECAP_MAX_TURNS]
    if not newest:
        text = locales.text(language, config.RECAP_NONE_KEY)
        return [Sentence(text=text, type=SentenceType.META, memory_ids=[])]
    names = names_in(t for i in (*known, *items) for t in (i.claim, i.child_words))
    out = []
    for n, group in enumerate(newest):
        key, vowel_key = (
            (config.RECAP_FIRST_KEY, config.RECAP_FIRST_VOWEL_KEY)
            if n == 0
            else (config.RECAP_MORE_KEY, config.RECAP_MORE_VOWEL_KEY)
        )
        first, *more = [clause(i.claim, names) for i in group]
        joined = first + "".join(
            locales.text(
                language, config.RECAP_JOIN_VOWEL_KEY if _vowel(c) else config.RECAP_JOIN_KEY
            ).format(claim=c)
            for c in more
        )
        frame = locales.text(language, vowel_key if _vowel(first) else key)
        out.append(
            Sentence(
                text=frame.format(claim=joined),
                type=SentenceType.CLAIM,
                memory_ids=[i.id for i in group],
            )
        )
    return out
