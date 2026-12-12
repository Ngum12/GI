"""Audio for Pip's fixed lines (the not-taught line, the fuzzy-number line's fixed parts, wake
and tap lines), made once per voice setting and language and kept on disk. Each file is named
by a hash of everything that shapes the sound: the text, the language, the voice setting and
the Kokoro settings. A changed line or voice therefore gets a new name and is made again at the
next start; files no line needs any more are removed. Only Pip's own synthetic voice is stored.
"""

from __future__ import annotations

import hashlib
import json
import threading
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from gi_engine.locales import Locales
from gi_engine.playground import config
from gi_engine.playground import tts as pip_tts
from gi_engine.playground.early_speech import parts

Speak = Callable[[str, str, str], dict[str, Any]]


def _texts(value: Any) -> list[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, list):
        return [v for v in value if isinstance(v, str)]
    return []


def fixed_parts(
    locales: Locales, cues: Mapping[str, Any], extra: Mapping[str, list[str]] | None = None
) -> dict[str, list[str]]:
    """Per language: every part of a fixed line, split as the page splits it for /tts. A part
    with a placeholder ({topic}, {nickname}) changes and is left out. extra: more fixed lines
    per language (the child app's)."""
    out: dict[str, list[str]] = {}
    for lang in config.TTS_VOICES:
        lines: list[str] = []
        strings = locales.strings(lang)
        for key in config.LINE_AUDIO_LOCALE_KEYS:
            lines += _texts(strings.get(key))
        for key in config.LINE_AUDIO_CUE_KEYS:
            lines += _texts((cues.get(key) or {}).get(lang))
        lines += list((extra or {}).get(lang, []))
        found: list[str] = []
        for line in lines:
            found += [p for p in parts(line) if "{" not in p and p not in found]
        out[lang] = found
    return out


def file_key(text: str, lang: str, voice: str) -> str:
    material = {
        "format": config.LINE_AUDIO_FORMAT,
        "text": text,
        "lang": lang,
        "setting": pip_tts.setting(lang, voice),
        "repo": config.TTS_REPO,
        "onnx": [config.TTS_ONNX_REPO, config.TTS_ONNX_FILE],
        "gap": config.TTS_CHUNK_GAP,
    }
    blob = json.dumps(material, sort_keys=True, ensure_ascii=False).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()[:32]


class LineAudio:
    """The fixed lines' audio folder. prepare() makes what is missing and removes what is no
    longer needed; get() serves an exact text match only."""

    def __init__(self, folder: Path, wanted: Mapping[str, list[str]]) -> None:
        self.folder = folder
        self.ready = threading.Event()
        # Each language's first voice setting first: it is the one the child app speaks with.
        rank = [
            (rank, lang, s["id"])
            for lang in wanted
            for rank, s in enumerate(config.TTS_VOICES.get(lang, ()))
        ]
        self._files = {
            (text, lang, voice): folder / f"{file_key(text, lang, voice)}.json"
            for _, lang, voice in sorted(rank, key=lambda r: r[0])
            for text in wanted[lang]
        }

    def prepare(
        self, speak: Speak, before_each: Callable[[], None] = lambda: None
    ) -> dict[str, int]:
        """Makes the missing lines in order. before_each: called before each one is made (the
        speak gate's wait is inside speak itself)."""
        self.folder.mkdir(parents=True, exist_ok=True)
        made = 0
        try:
            for (text, lang, voice), path in self._files.items():
                if path.is_file():
                    continue
                before_each()
                speech = speak(text, lang, voice)
                tmp = path.with_suffix(".tmp")
                tmp.write_text(json.dumps(speech), encoding="utf-8")
                tmp.replace(path)
                made += 1
            keep = set(self._files.values())
            removed = 0
            for old in self.folder.glob("*.json"):
                if old not in keep:
                    old.unlink()
                    removed += 1
        finally:
            self.ready.set()
        return {"lines": len(self._files), "made": made, "removed": removed}

    def has(self, text: str, lang: str, voice: str) -> bool:
        path = self._files.get((text, lang, voice))
        return path is not None and path.is_file()

    def get(self, text: str, lang: str, voice: str) -> dict[str, Any] | None:
        path = self._files.get((text, lang, voice))
        if path is None or not path.is_file():
            return None
        return json.loads(path.read_text(encoding="utf-8"))
