"""The line asking again for a number that went fuzzy. It names the fuzzy item's topic (the
memory item's claim with each number replaced by the locale's gap word), never the number.
Built the same way by the local backend (its fallback) and by the verifier, which treats
exactly this line as meta: its words are all the item's or GI's own."""

from __future__ import annotations

from collections.abc import Iterable

from gi_engine.locales import Locales
from gi_engine.memory.models import Language, RecalledItem
from gi_engine.text import fold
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
        self._vowel_template = {
            lang: locales.text(lang.value, config.FUZZY_NUMBER_TOPIC_VOWEL_KEY)
            for lang in Language
        }
        self._gap = {lang: locales.text(lang.value, config.FUZZY_GAP_KEY) for lang in Language}
        self._common = {fold(w) for w in locales.stopwords()}

    def topic(self, recalled: RecalledItem, language: Language) -> str | None:
        """The item's claim without its numbers, as a clause; None when nothing else is left."""
        text = recalled.item.claim
        spans = self._numbers.spans(text)
        if not spans:
            return None
        for start, end, _ in reversed(spans):
            text = f"{text[:start]}{self._gap[language]}{text[end:]}"
        topic = " ".join(text.split()).strip(_TRIM)
        first = topic.split(" ", 1)[0]
        if fold(first) in self._common:  # "The zoo bus..." -> "the zoo bus..."; names keep case
            topic = topic[:1].lower() + topic[1:]
        if self._numbers.spoken(topic) or not topic.replace(self._gap[language], "").strip(_TRIM):
            return None
        return topic

    def _line(self, recalled: RecalledItem, language: Language) -> str | None:
        topic = self.topic(recalled, language)
        if not topic:
            return None
        vowel = fold(topic[:1]) in config.VOWEL_LETTERS
        template = self._vowel_template if vowel else self._template
        return template[language].format(topic=topic)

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
