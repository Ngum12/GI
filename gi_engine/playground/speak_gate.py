"""Kokoro makes one piece of audio at a time. Live audio (a reply, early speech, a line the
page asks for) always goes first; the fixed lines made in the background wait while any live
request waits, and do not start while a child is active (any child-app or playground request
in the last LINE_AUDIO_IDLE_S seconds). A background line already being made finishes first:
lines are short, and the gate is checked before each one.
"""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager

from gi_engine.playground import config


class Activity:
    """When a child (or the team) last asked the server for something."""

    def __init__(
        self,
        clock: Callable[[], float] = time.monotonic,
        idle_s: float = config.LINE_AUDIO_IDLE_S,
        sitting_idle_s: float = config.LINE_AUDIO_SITTING_IDLE_S,
    ) -> None:
        self._clock = clock
        self._last = -float("inf")
        self._idle_s = idle_s
        self._sitting_idle_s = sitting_idle_s
        self.sitting = False  # a child's sitting is open (the child app sets it)

    def touch(self) -> None:
        self._last = self._clock()

    def wait_s(self) -> float:
        """How long background work must still wait; 0 when it may go."""
        need = self._sitting_idle_s if self.sitting else self._idle_s
        return max(0.0, need - (self._clock() - self._last))


class SpeakGate:
    def __init__(
        self, activity: Activity | None = None, poll_s: float = config.LINE_AUDIO_POLL_S
    ) -> None:
        self.activity = activity or Activity()
        self._poll_s = poll_s
        self._cond = threading.Condition()
        self._busy = False
        self._live_waiting = 0

    @contextmanager
    def live(self) -> Iterator[None]:
        with self._cond:
            self._live_waiting += 1
            try:
                while self._busy:
                    self._cond.wait()
            finally:
                self._live_waiting -= 1
            self._busy = True
        try:
            yield
        finally:
            with self._cond:
                self._busy = False
                self._cond.notify_all()

    @contextmanager
    def background(self) -> Iterator[None]:
        """Waits until no child is active and no live request waits or runs."""
        with self._cond:
            while True:
                if self._busy or self._live_waiting:
                    self._cond.wait(self._poll_s)
                    continue
                wait = self.activity.wait_s()
                if wait > 0:
                    self._cond.wait(min(max(self._poll_s, wait), 5 * self._poll_s))
                    continue
                break
            self._busy = True
        try:
            yield
        finally:
            with self._cond:
                self._busy = False
                self._cond.notify_all()
