"""Pip's recent audio, kept in memory only (never written to disk): Pip often says the same
verified sentence again (a recall said back), and that audio is then not made twice. Only Pip's
own synthesised speech is kept here; no audio from the child ever is."""

from __future__ import annotations

import threading
from collections import OrderedDict
from typing import Any

from gi_engine.playground import config

Key = tuple[str, str, str]


class RecentAudio:
    def __init__(self, size: int = config.TTS_RECENT_AUDIO) -> None:
        self._size = size
        self._lock = threading.Lock()
        self._kept: OrderedDict[Key, dict[str, Any]] = OrderedDict()

    def get(self, text: str, lang: str, voice: str) -> dict[str, Any] | None:
        with self._lock:
            made = self._kept.get((text, lang, voice))
            if made is not None:
                self._kept.move_to_end((text, lang, voice))
            return made

    def has(self, text: str, lang: str, voice: str) -> bool:
        with self._lock:
            return (text, lang, voice) in self._kept

    def keep(self, text: str, lang: str, voice: str, made: dict[str, Any]) -> None:
        with self._lock:
            self._kept[(text, lang, voice)] = made
            self._kept.move_to_end((text, lang, voice))
            while len(self._kept) > self._size:
                self._kept.popitem(last=False)
