from __future__ import annotations

import hashlib
import random

Rng = random.Random


def make_rng(seed: int, stream: str = "main") -> Rng:
    """A seeded RNG. Separate streams keep, say, id generation from shifting recall draws."""
    digest = hashlib.sha256(f"{seed}:{stream}".encode()).digest()
    return random.Random(int.from_bytes(digest[:8], "big"))


class IdFactory:
    """Deterministic ids from a seeded RNG stream."""

    def __init__(self, rng: Rng) -> None:
        self._rng = rng

    def new(self, prefix: str) -> str:
        return f"{prefix}_{self._rng.getrandbits(64):016x}"
