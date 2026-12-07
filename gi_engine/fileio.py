"""Atomic file writes that survive Windows briefly locking the target (scanners, indexers)."""

from __future__ import annotations

import os
import time
from pathlib import Path

REPLACE_ATTEMPTS = 6
REPLACE_BACKOFF_SECONDS = 0.05


def atomic_write(path: Path, data: bytes) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_bytes(data)
    for attempt in range(REPLACE_ATTEMPTS):
        try:
            os.replace(tmp, path)
            return
        except PermissionError:
            if attempt == REPLACE_ATTEMPTS - 1:
                raise
            time.sleep(REPLACE_BACKOFF_SECONDS * 2**attempt)
