"""The goodbye recap, built from today's taught items without a model: up to
config.RECAP_MAX_ITEMS items, newest first, each said back word for word in a locale frame
("Today you taught me that ...", "You also taught me that ..."). Wrong facts are said as they
were taught (faithful, not correct). Nothing taught today: a short fixed line."""

from __future__ import annotations

from collections.abc import Sequence

from gi_engine.locales import Locales
from gi_engine.memory.models import MemoryItem
from gi_engine.voice import config
from gi_engine.voice.models import Sentence, SentenceType
from gi_engine.voice.restate import framed, names_in


def recap(
    items: Sequence[MemoryItem], language: str, locales: Locales, known: Sequence[MemoryItem] = ()
) -> list[Sentence]:
    """items: today's items, in the order they were taught; known: every item of the GI (the
    names the child wrote, kept capitalised)."""
    own = [i for i in items if i.language.value == language] or list(items)
    order = sorted(enumerate(own), key=lambda x: (x[1].created_at, x[0]), reverse=True)
    newest = [item for _, item in order[: config.RECAP_MAX_ITEMS]]
    if not newest:
        text = locales.text(language, config.RECAP_NONE_KEY)
        return [Sentence(text=text, type=SentenceType.META, memory_ids=[])]
    names = names_in(t for i in (*known, *items) for t in (i.claim, i.child_words))
    out = []
    for n, item in enumerate(newest):
        key, vowel = (
            (config.RECAP_FIRST_KEY, config.RECAP_FIRST_VOWEL_KEY)
            if n == 0
            else (config.RECAP_MORE_KEY, config.RECAP_MORE_VOWEL_KEY)
        )
        text = framed(locales, language, key, vowel, item.claim, names)
        out.append(Sentence(text=text, type=SentenceType.CLAIM, memory_ids=[item.id]))
    return out
