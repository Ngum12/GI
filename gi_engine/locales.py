"""Locale strings (child-facing text) and stop-word lists, loaded from content/locales."""

from __future__ import annotations

from functools import cache
from pathlib import Path

import yaml

DEFAULT_LOCALES_DIR = Path(__file__).resolve().parents[1] / "content" / "locales"
STOPWORDS_FILE = "stopwords.yaml"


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

    def stopwords(self) -> frozenset[str]:
        """Every language's stop words together: children mix languages in one sentence."""
        data = _load_yaml(self.root / STOPWORDS_FILE)
        return frozenset(str(w) for words in data.values() for w in (words or []))
