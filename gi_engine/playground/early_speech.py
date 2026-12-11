"""Early speech: while the verifier checks a draft reply, Kokoro already makes the audio of the
draft's first spoken part. Nothing is played from here. The page asks /tts for the parts of the
reply that passed verification, and only an exact match gets the early audio. When the turn
ends, every early entry that does not start the verified reply is thrown away.
"""

from __future__ import annotations

import re
import threading
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor
from typing import Any

from gi_engine.playground import config

# The page's own split (static/companion/lipsync.js, sentences()): tested to agree.
_PART = re.compile(r"[^.!?…]+(?:[.!?…]+[\"»”)]*|$)")

Speak = Callable[[str, str, str], dict[str, Any]]
Key = tuple[str, str, str]


def parts(text: str, min_len: int = config.TTS_JOIN_MIN_CHARS) -> list[str]:
    """A reply split as the page splits it for /tts: sentences, very short ones joined on."""
    out: list[str] = []
    for raw in _PART.findall((text or "").strip()):
        s = raw.strip()
        if not s:
            continue
        if out and len(out[-1]) < min_len:
            out[-1] += " " + s
        else:
            out.append(s)
    return out


class EarlySpeech:
    """Early audio, one synthesis at a time (Kokoro's own thread), keyed by exact text."""

    def __init__(self, speak: Speak, wait_s: float = config.EARLY_SPEECH_WAIT_S) -> None:
        self._speak = speak
        self._wait_s = wait_s
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="early-speech")
        self._lock = threading.Lock()
        self._entries: dict[Key, Future[dict[str, Any]]] = {}

    def start(self, draft: str, lang: str, voice: str) -> None:
        """A draft is ready (not yet verified): make its first part's audio."""
        first = next(iter(parts(draft)), None)
        if first is None:
            return
        key = (first, lang, voice)
        with self._lock:
            if key not in self._entries:
                self._entries[key] = self._pool.submit(self._speak, first, lang, voice)

    def keep_only(self, reply: str, lang: str, voice: str) -> None:
        """The verified reply is known: drop every entry that is not its first part."""
        first = next(iter(parts(reply)), None)
        with self._lock:
            for key in list(self._entries):
                if key != (first, lang, voice):
                    self._entries.pop(key).cancel()  # a running synthesis finishes unused

    def take(self, text: str, lang: str, voice: str) -> dict[str, Any] | None:
        """The early audio of exactly this text, waiting for it if it is still being made."""
        with self._lock:
            future = self._entries.pop((text, lang, voice), None)
        if future is None:
            return None
        try:
            return future.result(timeout=self._wait_s)
        except Exception:  # noqa: BLE001  the page's request then makes the audio itself
            return None

    def pending(self) -> list[Key]:
        with self._lock:
            return list(self._entries)
