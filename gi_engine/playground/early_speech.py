"""Early speech: Kokoro starts on Pip's reply before the page asks for it. Only verified text is
ever made: a sentence is started the moment the verifier passes it (by code alone, before the
verify model sees the rest, when it can), and a draft the verifier turns down cancels its waiting
entries at once, so it never holds up the next audio. When the turn ends, the reply's parts are
queued in order (the first part playing while the next is made: speech streams) and every entry
that is not part of the reply is dropped. Parts with kept audio (fixed lines) are never made
again. Nothing is played from here: the page asks /tts for each part, and only an exact match
gets the early audio.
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
    """Early audio, one synthesis at a time (Kokoro's own thread), keyed by exact text.
    kept: whether a part already has kept audio (the fixed lines), so it is never made."""

    def __init__(
        self,
        speak: Speak,
        wait_s: float = config.EARLY_SPEECH_WAIT_S,
        kept: Callable[[str, str, str], bool] = lambda text, lang, voice: False,
    ) -> None:
        self._speak = speak
        self._wait_s = wait_s
        self._kept = kept
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="early-speech")
        self._lock = threading.Lock()
        self._entries: dict[Key, Future[dict[str, Any]]] = {}

    def _submit(self, part: str, lang: str, voice: str) -> None:
        key = (part, lang, voice)
        with self._lock:
            if key not in self._entries and not self._kept(part, lang, voice):
                self._entries[key] = self._pool.submit(self._speak, part, lang, voice)

    def start(self, sentence: str, lang: str, voice: str) -> None:
        """A sentence passed the verifier: make its audio, if it is a whole part on its own (a
        very short one is joined to the next by the page, so it waits for the reply)."""
        text = sentence.strip()
        if len(text) >= config.TTS_JOIN_MIN_CHARS and parts(text) == [text]:
            self._submit(text, lang, voice)

    def reject(self, sentences: list[str], lang: str, voice: str) -> None:
        """The verifier turned a draft down: its entries still waiting are cancelled now. One
        already being made cannot be stopped; keep_only drops it."""
        texts = {p for s in sentences for p in parts(s)}
        with self._lock:
            for key in [k for k in self._entries if k[0] in texts and k[1:] == (lang, voice)]:
                if self._entries[key].cancel():
                    del self._entries[key]

    def keep_only(self, reply: str, lang: str, voice: str) -> None:
        """The verified reply is known: drop every entry that is not one of its parts, then
        queue its parts in order."""
        wanted = parts(reply)
        keep = {(p, lang, voice) for p in wanted}
        with self._lock:
            for key in list(self._entries):
                if key not in keep:
                    self._entries.pop(key).cancel()  # a running synthesis finishes unused
        for part in wanted:
            self._submit(part, lang, voice)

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
