"""Does the child end the session? Closing types, not phrases.

A child closes in a few ways: leaving or going somewhere, going to sleep, going to eat, being
called by a parent, "see you" / "à demain", "bye" / "au revoir", or stopping the lesson. Each type
is a short list of patterns per language (content/locales/voice_guards.yaml, closing_types),
written over normalized text:
- folded (lower case, no accents), apostrophes removed ("i'm" and "im" are both "im", "j'ai" is
  "jai"), anything but letters and digits a space;
- letters said three times or more once ("byeee" is "bye", "sooo" is "so");
- a spelling slip in a closing keyword (closing_keywords, 6 letters or more) mended: one letter
  off, or two for a keyword of 7 or more ("tomoro" is "tomorrow", "aurevoire" is "aurevoir").
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from gi_engine.text import fold

LONG_KEYWORD = 7  # keywords this long may be two letters off; shorter ones one
_APOSTROPHES = re.compile(r"['’`]")
_NOT_WORD = re.compile(r"[^a-z0-9]+")
_REPEATS = re.compile(r"([a-z])\1{2,}")


def _distance(a: str, b: str, limit: int) -> int:
    """Edit distance, stopping early above limit."""
    if abs(len(a) - len(b)) > limit:
        return limit + 1
    prev = list(range(len(b) + 1))
    for i, ca in enumerate(a, 1):
        cur = [i]
        for j, cb in enumerate(b, 1):
            cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (ca != cb)))
        if min(cur) > limit:
            return limit + 1
        prev = cur
    return prev[-1]


@dataclass(frozen=True)
class Closing:
    types: dict[str, dict[str, tuple[re.Pattern[str], ...]]]  # lang -> type -> patterns
    keywords: dict[str, tuple[str, ...]]  # lang -> keywords mended from slips

    def normalize(self, text: str, language: str) -> str:
        text = _APOSTROPHES.sub("", fold(text))
        text = _REPEATS.sub(r"\1", _NOT_WORD.sub(" ", text))
        keywords = self.keywords.get(language, ())
        return " ".join(self._mend(t, keywords) for t in text.split())

    @staticmethod
    def _mend(token: str, keywords: tuple[str, ...]) -> str:
        if token in keywords or len(token) < 5:
            return token
        for k in keywords:
            limit = 2 if len(k) >= LONG_KEYWORD else 1
            if _distance(token, k, limit) <= limit:
                return k
        return token

    def kind(self, text: str, language: str) -> str | None:
        """The closing type of what the child said, or None when it does not close."""
        said = self.normalize(text, language)
        for name, patterns in self.types.get(language, {}).items():
            if any(p.search(said) for p in patterns):
                return name
        return None


def closing(data: dict) -> Closing:
    """From the locale's closing_types and closing_keywords sections."""
    types: dict[str, dict[str, tuple[re.Pattern[str], ...]]] = {}
    for name, by_lang in (data.get("closing_types") or {}).items():
        for lang, patterns in (by_lang or {}).items():
            types.setdefault(lang, {})[name] = tuple(re.compile(p) for p in patterns or [])
    keywords = {
        lang: tuple(fold(w) for w in words or [])
        for lang, words in (data.get("closing_keywords") or {}).items()
    }
    return Closing(types, keywords)
