"""Locale strings (child-facing text) and stop-word lists, loaded from content/locales."""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import yaml

from gi_engine.text import fold

DEFAULT_LOCALES_DIR = Path(__file__).resolve().parents[1] / "content" / "locales"
STOPWORDS_FILE = "stopwords.yaml"
HEDGES_FILE = "hedges.yaml"
DEPENDENCY_FILE = "dependency.yaml"
NORMALIZE_FILE = "normalize.yaml"
VOCABULARY_FILE = "vocabulary_{language}.yaml"
VOCABULARY_LANGUAGES = ("en", "fr")
MIN_BASE_LEN = 3  # an ending is stripped only if 3 letters remain ("six" is not "si" + x)


class MissingLocaleString(KeyError):
    pass


@dataclass(frozen=True)
class Vocabulary:
    """Common child words. Inflected forms match through the listed endings."""

    words: frozenset[str]
    endings: tuple[tuple[str, str], ...]

    def knows(self, token: str) -> bool:
        t = fold(token)
        if t in self.words:
            return True
        for suffix, replacement in self.endings:
            base = t[: -len(suffix)] + replacement
            if len(t) - len(suffix) >= MIN_BASE_LEN and t.endswith(suffix) and base in self.words:
                return True
        return False


@cache
def _load_vocabulary(path: Path) -> tuple[frozenset[str], tuple[tuple[str, str], ...]]:
    # BaseLoader keeps every scalar a string: "yes", "no", "on" stay words.
    data = yaml.load(path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader) or {}
    words = frozenset(fold(w) for w in data.get("words") or [])
    endings = tuple((fold(a), fold(b)) for a, b in data.get("endings") or [])
    return words, endings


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

    def vocabulary(self, languages: tuple[str, ...] = VOCABULARY_LANGUAGES) -> Vocabulary:
        """Common child words of every language together: children code-switch."""
        words: set[str] = set()
        endings: list[tuple[str, str]] = []
        for lang in languages:
            w, e = _load_vocabulary(self.root / VOCABULARY_FILE.format(language=lang))
            words |= w
            endings += [x for x in e if x not in endings]
        return Vocabulary(frozenset(words), tuple(endings))

    def normalization(self) -> dict[str, str]:
        """Folded word -> normal form (number words to digits, irregular plurals to
        singular), every language together."""
        data = (
            yaml.load(
                (self.root / NORMALIZE_FILE).read_text(encoding="utf-8"), Loader=yaml.BaseLoader
            )
            or {}
        )
        table: dict[str, str] = {}
        for section in ("number_words", "plurals"):
            for mapping in (data.get(section) or {}).values():
                table.update({fold(k): fold(v) for k, v in mapping.items()})
        return table

    def hedge_words(self) -> frozenset[str]:
        """Every word of every hedge phrase, all languages: wording, never content."""
        data = _load_yaml(self.root / HEDGES_FILE)
        phrases = [str(h) for items in data.values() for h in (items or [])]
        return frozenset(w for p in phrases for w in re.findall(r"[^\W\d_]+", p.lower()))

    def stopwords(self) -> frozenset[str]:
        """Every language's stop words together: children mix languages in one sentence."""
        data = _load_yaml(self.root / STOPWORDS_FILE)
        return frozenset(str(w) for words in data.values() for w in (words or []))
