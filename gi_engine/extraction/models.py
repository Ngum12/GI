"""Extraction input and output. GI side: nothing from content packs appears here."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, Field

from gi_engine.memory.models import ItemKind, Language, LinkKind


class Certainty(StrEnum):
    SURE = "sure"
    UNSURE = "unsure"


class Turn(BaseModel):
    speaker: str  # "child" or "gi"
    text: str


class MemoryRef(BaseModel):
    """A memory item the extraction model may point at, by id."""

    id: str
    claim: str


class ExtractionInput(BaseModel):
    utterance: str
    language: Language
    recent_turns: list[Turn] = Field(default_factory=list)
    gi_last_question: str | None = None
    recalled: list[MemoryRef] = Field(default_factory=list)
    # Items that failed recall this session and share words with the utterance: possible
    # re-teach targets. Word overlap put them here; the model decides from meaning.
    reteach_candidates: list[MemoryRef] = Field(default_factory=list)

    def known_ids(self) -> set[str]:
        return {m.id for m in self.recalled} | {m.id for m in self.reteach_candidates}

    def ref(self, memory_id: str) -> MemoryRef | None:
        return next(
            (m for m in [*self.recalled, *self.reteach_candidates] if m.id == memory_id), None
        )


# ---- model output (every field required, so the model states each one explicitly)


class ExtractedLink(BaseModel):
    to_claim_index: int | None
    to_memory_id: str | None
    kind: LinkKind


class ExtractedClaim(BaseModel):
    claim: str
    child_words: str
    kind: ItemKind
    has_reason: bool
    has_example: bool
    links: list[ExtractedLink]
    correction_of_memory_id: str | None
    reteach_of_memory_id: str | None
    child_certainty: Certainty


class ExtractionOutput(BaseModel):
    teaching: bool
    claims: list[ExtractedClaim]
    needs_clarification: str | None
    unsafe: str | None


# ---- after our own checks


class DroppedClaim(BaseModel):
    claim: str
    reason: str


class ExtractionResult(BaseModel):
    output: ExtractionOutput  # what the model said, unchanged, for the research log
    claims: list[ExtractedClaim]  # what survives our checks
    dropped: list[DroppedClaim] = Field(default_factory=list)
    needs_clarification: str | None = None
    unsafe: str | None = None
    refused: bool = False

    @property
    def teaching(self) -> bool:
        return bool(self.claims)
