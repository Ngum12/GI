from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
import yaml

from gi_engine.llm import LLMRequest

FIXTURES = Path(__file__).resolve().parents[1] / "fixtures" / "extraction_gold.yaml"

CLAIM_DEFAULTS: dict[str, Any] = {
    "kind": "fact",
    "has_reason": False,
    "has_example": False,
    "links": [],
    "correction_of_memory_id": None,
    "reteach_of_memory_id": None,
    "child_certainty": "sure",
}


def gold() -> dict[str, Any]:
    return yaml.safe_load(FIXTURES.read_text(encoding="utf-8"))


def full_output(partial: dict[str, Any]) -> dict[str, Any]:
    """Fill a fixture's model_output so it matches the strict output schema."""
    claims = []
    for c in partial.get("claims", []):
        claim = {**CLAIM_DEFAULTS, **c}
        claim["links"] = [
            {"to_claim_index": None, "to_memory_id": None, **lk} for lk in claim["links"]
        ]
        claims.append(claim)
    return {
        "teaching": partial["teaching"],
        "claims": claims,
        "needs_clarification": partial.get("needs_clarification"),
        "unsafe": partial.get("unsafe"),
    }


def utterance_of(request: LLMRequest) -> str:
    return json.loads(request.messages[0][1])["child_utterance"]


@pytest.fixture
def gold_examples() -> list[dict[str, Any]]:
    return gold()["examples"]
