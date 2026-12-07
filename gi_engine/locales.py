"""Locale strings (child-facing text) and stop-word lists, loaded from content/locales."""

from __future__ import annotations

import re
from functools import cache
from pathlib import Path

import yaml

DEFAULT_LOCALES_DIR = Path(__file__).resolve().parents[1] / "content" / "locales"
STOPWORDS_FILE = "stopwords.yaml"
HEDGES_FILE = "hedges.yaml"
DEPENDENCY_FILE = "dependency.yaml"


class MissingLocaleString(KeyError):
    pass


@cache
def _load_yaml(path: Path) -> dict[str, object]:
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


class Locales:
    def __init__(self, root: str | Path = DEFAULT_LOCALES_DIR) -> None:
        self.root = Path(root)

    def strings(self, language: str) -> dict[str, str]:
        return {str(k): str(v) for k, v in _load_yaml(self.root / f"{language}.yaml").items()}

    def text(self, language: str, key: str) -> str:
        strings = self.strings(language)
        if key not in strings:
            raise MissingLocaleString(f"{language}.yaml has no {key!r}")
        return strings[key]

    def hedges(self, language: str) -> tuple[str, ...]:
        """Hedging phrases for FUZZY memories, lowercase."""
        data = _load_yaml(self.root / HEDGES_FILE)
        return tuple(str(h).lower() for h in (data.get(language) or []))

    def dependency_markers(self, language: str) -> tuple[tuple[str, ...], tuple[str, ...]]:
        """(openers, back_references) that tie a sentence to the one before it."""
        data = _load_yaml(self.root / DEPENDENCY_FILE).get(language) or {}
        return (
            tuple(str(w) for w in data.get("openers") or []),
            tuple(str(w) for w in data.get("back_references") or []),
        )

    def hedge_words(self) -> frozenset[str]:
        """Every word of every hedge phrase, all languages: wording, never content."""
        data = _load_yaml(self.root / HEDGES_FILE)
        phrases = [str(h) for items in data.values() for h in (items or [])]
        return frozenset(w for p in phrases for w in re.findall(r"[^\W\d_]+", p.lower()))

    def stopwords(self) -> frozenset[str]:
        """Every language's stop words together: children mix languages in one sentence."""
        data = _load_yaml(self.root / STOPWORDS_FILE)
        return frozenset(str(w) for words in data.values() for w in (words or []))
