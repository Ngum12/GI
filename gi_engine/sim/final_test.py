"""Guard that keeps final test packs out of every tuning tool."""

from __future__ import annotations

from collections.abc import Iterable

from gi_engine.sim import config


class FinalTestPackError(ValueError):
    pass


def refuse_final_test_packs(pack_ids: Iterable[str], tool: str) -> None:
    used = sorted(set(pack_ids) & config.FINAL_TEST_PACKS)
    if used:
        raise FinalTestPackError(
            f"{tool}: {', '.join(used)} is a final test pack and may not be used for tuning"
        )
