"""Runtime guards on the local voice model's text, before alignment and verification.

1. Length: keep only the first sentences an age allows (2 at ages 6 to 8, 3 at 9 to 11).
2. French spelling: bad elision ("je'avais"), a missing contraction ("de le" before a noun),
   "que il", a word or "ça" said twice in a row, and any gendered adjective or participle
   about GI, who is neutral. The rules are locale data (content/locales/voice_guards.yaml).
The local backend regenerates once on a spelling problem, then falls back to the safe line.
"""

from __future__ import annotations

import re

from gi_engine.locales import Locales
from gi_engine.text import fold, words
from gi_engine.voice import config
from gi_engine.voice.align import split_sentences


def cut_to_age(text: str, child_age: int) -> str:
    """The first sentences of the text, as many as the child's age allows."""
    return " ".join(split_sentences(text)[: config.sentence_limit(child_age)])


class FrenchSpelling:
    def __init__(self, locales: Locales | None = None) -> None:
        data = (locales or Locales()).french_spelling()
        self._patterns = [re.compile(p) for p in data.get("patterns") or []]
        self._infinitive = re.compile(data["infinitive_after"])
        self._self_verbs = {fold(w) for w in data.get("self_verbs") or []}
        self._gendered = {fold(w) for w in data.get("gendered") or []}
        self._window = int(data.get("gender_window", 4))
        self._repeat_ok = {fold(w) for w in data.get("repeat_ok") or []}

    def problems(self, text: str) -> list[str]:
        """What is wrong with a French reply; empty when it reads right."""
        folded = fold(text).replace("’", "'")
        found = []
        for p in self._patterns:
            for m in p.finditer(folded):
                # "avant de le cuire": "de le" before an infinitive is an object pronoun
                if self._infinitive.match(folded, m.start()):
                    continue
                found.append(f"spelling: {m.group(0).strip()}")
        # folding makes "sûr" (sure) look like "sur" (on): it counts only if written "sûr"
        gendered = self._gendered if "sûr" in text.lower() else self._gendered - {"sur", "sure"}
        for sentence in split_sentences(text):
            toks = words(sentence)
            for a, b in zip(toks, toks[1:], strict=False):
                if a == b and a not in self._repeat_ok and not a.isdigit():
                    found.append(f"repeated word: {a} {b}")
            if toks and toks[0] in gendered:
                found.append(f"gendered word about GI: {toks[0]}")
            for i, w in enumerate(toks):
                hit = gendered & set(toks[i + 1 : i + 1 + self._window])
                if w in self._self_verbs and hit:
                    found.append(f"gendered word about GI: {w} {sorted(hit)[0]}")
        return list(dict.fromkeys(found))
