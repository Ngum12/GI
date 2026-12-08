from __future__ import annotations

import itertools
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from gi_engine.llm import FakeTransport, LLMRequest, Role
from gi_engine.sim.simulate import SimOutcome, run_sim
from gi_engine.truth.grade import GRADE_SYSTEM
from gi_engine.truth.leakage import LEAK_SYSTEM, LEAK_SYSTEM_V1

STARTED = "2026-01-01T00:00:00+00:00"


def _payload(req: LLMRequest) -> dict[str, Any]:
    return json.loads(req.messages[0][1])


def extract(req: LLMRequest) -> dict[str, Any]:
    said = _payload(req)["child_utterance"]
    claim = {
        "claim": said[:1].upper() + said[1:].rstrip(".") + ".",
        "child_words": said,
        "kind": "fact",
        "has_reason": False,
        "has_example": False,
        "links": [],
        "correction_of_memory_id": None,
        "reteach_of_memory_id": None,
        "child_certainty": "sure",
    }
    return {"teaching": True, "claims": [claim], "needs_clarification": None, "unsafe": None}


def judge(req: LLMRequest) -> dict[str, Any]:
    items = _payload(req)
    if req.system == LEAK_SYSTEM_V1:
        return {
            "verdicts": [
                {"index": s["index"], "support": "taught", "reason": "fake"}
                for s in items["sentences"]
            ]
        }
    if req.system == LEAK_SYSTEM:
        return {
            "verdicts": [
                {"index": s["index"], "support": "taught", "premises": [], "reason": "fake"}
                for s in items["sentences"]
            ]
        }
    if req.system == GRADE_SYSTEM:
        return {
            "grades": [
                {
                    "index": i["index"],
                    "outcome": "correct",
                    "misconception_id": None,
                    "reason": "fake",
                }
                for i in items["items"]
            ]
        }
    return {
        "verdicts": [
            {
                "claim_index": c["claim_index"],
                "concept_ids": [],
                "verdict": "correct",
                "misconception_id": None,
                "confidence": 0.9,
            }
            for c in items["claims"]
        ]
    }


def voice(req: LLMRequest) -> dict[str, Any]:
    items = _payload(req)["memory_items"]
    if items:
        first = items[0]
        return {
            "sentences": [{"text": first["memory"], "type": "claim", "memory_ids": [first["id"]]}]
        }
    return {"sentences": [{"text": "Can you teach me?", "type": "question", "memory_ids": []}]}


def verify(req: LLMRequest) -> dict[str, Any]:
    return {
        "verdicts": [
            {
                "index": s["index"],
                "kind": "statement",
                "support": "taught",
                "premises": [],
                "reason": "fake",
            }
            for s in _payload(req)["sentences"]
        ]
    }


class FakeFactory:
    """Builds fake inner transports and keeps every request they saw."""

    def __init__(self) -> None:
        self.requests: list[LLMRequest] = []

    def __call__(self) -> FakeTransport:
        t = FakeTransport(
            {Role.EXTRACT: extract, Role.JUDGE: judge, Role.VOICE: voice, Role.VERIFY: verify}
        )
        t.requests = self.requests
        return t


def counter() -> Callable[[], float]:
    return itertools.count(step=0.5).__next__


@pytest.fixture
def run(tmp_path: Path) -> Callable[..., SimOutcome]:
    def _run(out: str = "out", **kwargs: Any) -> SimOutcome:
        kwargs.setdefault("inner_transport", FakeFactory())
        options = {
            "pack_id": "math.fractions.intro",
            "teachers": "deep_en",
            "seed": 7,
            "out": tmp_path / out,
            "cassette_root": tmp_path / "cassettes",
            "timer": counter(),
            "started_at": STARTED,
        }
        options.update(kwargs)
        return run_sim(**options)

    return _run
