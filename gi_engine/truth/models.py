"""The system mind's judgement of GI memory. Never shown to the GI, never in a GI prompt."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, Field

TRUTH_COLLECTION = "system_truth_annotations"


class Verdict(StrEnum):
    CORRECT = "correct"
    MISCONCEPTION = "misconception"
    INCORRECT_OTHER = "incorrect_other"
    UNRELATED = "unrelated"


class ClaimVerdict(BaseModel):
    """Judge model output for one claim."""

    claim_index: int
    concept_ids: list[str]
    verdict: Verdict
    misconception_id: str | None
    confidence: float = Field(ge=0.0, le=1.0)


class JudgeOutput(BaseModel):
    verdicts: list[ClaimVerdict]


class TruthAnnotation(BaseModel):
    id: str
    memory_item_id: str
    agent_id: str
    pack_id: str
    pack_version: str
    concept_ids: list[str]
    verdict: Verdict
    misconception_id: str | None
    confidence: float
    judged_at: datetime
    model: str | None
