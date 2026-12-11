"""Child-safety filter: drop passages with violent, frightening, romantic or adult content."""

from __future__ import annotations

from pathlib import Path

import yaml

from models.voice.data.text import strip_accents, words


class SafetyFilter:
    def __init__(self, lexicon_path: Path, languages: list[str]):
        data = yaml.safe_load(lexicon_path.read_text(encoding="utf-8"))["categories"]
        # per language: category -> (exact words, prefixes, phrases)
        self._rules: dict[str, dict[str, tuple[set[str], tuple[str, ...], list[str]]]] = {}
        for lang in languages:
            rules = {}
            for cat, by_lang in data.items():
                exact, prefixes, phrases = set(), [], []
                for term in by_lang.get(lang, []):
                    t = strip_accents(str(term).casefold()).replace("-", " ")
                    if " " in t or "'" in t:
                        phrases.append(t)
                    elif t.endswith("*"):
                        prefixes.append(t[:-1])
                    else:
                        exact.add(t)
                rules[cat] = (exact, tuple(prefixes), phrases)
            self._rules[lang] = rules

    def hits(self, text: str, lang: str) -> list[str]:
        """Categories hit by this passage, empty if it is safe."""
        toks = words(text)
        joined = " " + " ".join(toks) + " "
        flat = strip_accents(text.casefold())
        found = []
        for cat, (exact, prefixes, phrases) in self._rules[lang].items():
            if any(t in exact or t.startswith(prefixes) for t in toks) or any(
                f" {p} " in joined or p in flat for p in phrases
            ):
                found.append(cat)
        return found
