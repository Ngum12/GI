"""The system side of a turn, after its reply: the turn's extraction stored, then the pack judge
and quiz grading. Their model calls run without the app's lock, so the next turn never waits for
them. Routes that read a GI back from disk wait for this work first (quiesce): an older copy of
the GI must not save over the new one.
"""

from __future__ import annotations

import threading
from contextlib import AbstractContextManager
from typing import Any

from fastapi import BackgroundTasks

from gi_engine.playground.session import PlaygroundGI, after_reply_unlocked, settle_unlocked


class AfterReply:
    def __init__(self, lock: AbstractContextManager[Any]) -> None:
        self._lock = lock
        self._done = threading.Condition()
        self._running = 0

    def schedule(self, background: BackgroundTasks, g: PlaygroundGI) -> None:
        """Counted as running from now, before the response is sent, so a request that comes
        in before the work has started still waits for it."""
        with self._done:
            self._running += 1
        background.add_task(self._run, g)

    def _run(self, g: PlaygroundGI) -> None:
        try:
            after_reply_unlocked(g, self._lock)
        except Exception as e:  # noqa: BLE001  system side only: never breaks the next turn
            print(f"after-reply work failed: {type(e).__name__}: {e}")
        finally:
            with self._done:
                self._running -= 1
                self._done.notify_all()

    def settle(self, g: PlaygroundGI) -> None:
        """g's running extractions stored, waiting for them without the lock."""
        settle_unlocked(g, self._lock)

    def quiesce(self) -> None:
        """Waits (call it without the lock) until no after-reply work is running."""
        with self._done:
            self._done.wait_for(lambda: self._running == 0)
