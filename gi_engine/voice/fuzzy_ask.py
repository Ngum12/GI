"""The line asking again for a number that went fuzzy. It names the fuzzy item's topic in the
child's own words (the item's child_words with each number replaced by the locale's gap word),
never the number. Built the same way by the local backend (its fallback) and by the verifier,
which treats exactly this line as meta: its words are all the child's or GI's own."""

from __future__ import annotations

from collections.abc import Iterable

from gi_engine.locales import Locales
from gi_engine.memory.models import Language, RecalledItem
from gi_engine.voice import config
from gi_engine.voice.models import VoiceRequest

_TRIM = " .,;:!?"


class FuzzyAsk:
    def __init__(self, locales: Locales) -> None:
        self._numbers = locales.number_words()
        self._generic = {
            lang: locales.text(lang.value, config.FUZZY_NUMBER_KEY) for lang in Language
        }
        self._template = {
            lang: locales.text(lang.value, config.FUZZY_NUMBER_TOPIC_KEY) for lang in Language
        }
        self._gap = {lang: locales.text(lang.value, config.FUZZY_GAP_KEY) for lang in Language}

    def topic(self, recalled: RecalledItem, language: Language) -> str | None:
        """The item's child_words without their numbers; None when nothing else is left."""
        text = recalled.item.child_words
        spans = self._numbers.spans(text)
        if not spans:
            return None
        for start, end, _ in reversed(spans):
            text = f"{text[:start]}{self._gap[language]}{text[end:]}"
        topic = " ".join(text.split()).strip(_TRIM)
        if self._numbers.spoken(topic) or not topic.replace(self._gap[language], "").strip(_TRIM):
            return None
        return topic

    def _line(self, recalled: RecalledItem, language: Language) -> str | None:
        topic = self.topic(recalled, language)
        return self._template[language].format(topic=topic) if topic else None

    def line(self, req: VoiceRequest, found: Iterable[str]) -> str:
        """For the first fuzzy item holding a number the reply stated; else the generic line."""
        found = set(found)
        for r in req.recalled:
            spoken = self._numbers.spoken(f"{r.item.claim} {r.item.child_words}")
            if r.fuzzy and spoken & found:
                line = self._line(r, req.language)
                if line:
                    return line
        return self._generic[req.language]

    def lines(self, req: VoiceRequest) -> list[str]:
        """Every line the backend could build for this request: the verifier's meta phrases."""
        out = [self._line(r, req.language) for r in req.recalled if r.fuzzy]
        return [line for line in out if line]
