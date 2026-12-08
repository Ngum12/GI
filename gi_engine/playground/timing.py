"""Playground timing: how long the recall search (retrieval and query embedding) takes."""

from __future__ import annotations

import time
from typing import Any

from gi_engine.memory.retrieval import Retriever


class TimedRetriever:
    """Wraps a retriever; adds the time of each search to elapsed_ms. Results unchanged."""

    def __init__(self, inner: Retriever) -> None:
        self._inner = inner
        self.elapsed_ms = 0.0

    def search(self, *args: Any, **kwargs: Any) -> Any:
        started = time.perf_counter()
        try:
            return self._inner.search(*args, **kwargs)
        finally:
            self.elapsed_ms += (time.perf_counter() - started) * 1000.0

    def __getattr__(self, name: str) -> Any:
        return getattr(self._inner, name)
