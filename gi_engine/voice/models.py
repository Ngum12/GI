from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, Field

from gi_engine.extraction.models import Turn
from gi_engine.memory.models import Language, RecalledItem


class Mode(StrEnum):
    ANSWER_QUESTION = "answer_question"
    ASK_QUESTION = "ask_question"
    TRY_PROBLEM = "try_problem"
    REACT = "react"
    CELEBRATE = "celebrate"


class SentenceType(StrEnum):
    CLAIM = "claim"
    QUESTION = "question"
    FEELING = "feeling"
    META = "meta"


class Sentence(BaseModel):
    text: str
    type: SentenceType
    memory_ids: list[str]


class VoiceOutput(BaseModel):
    """What the anthropic backend returns, and what alignment builds for the local one."""

    sentences: list[Sentence]


class VoiceRequest(BaseModel):
    agent_id: str
    session_id: str | None = None
    mode: Mode
    language: Language
    child_age: int
    child_turn: str  # what the child just said or asked
    turns: list[Turn] = Field(default_factory=list)
    recalled: list[RecalledItem] = Field(default_factory=list)

    def recalled_ids(self) -> set[str]:
        return {r.item.id for r in self.recalled}


class Draft(BaseModel):
    sentences: list[Sentence]
    backend: str
    model: str | None = None
    raw_text: str | None = None  # local backend: the text before alignment
    # local backend: what the runtime guards did (spelling problems, regenerated, fallback)
    guard: list[str] = Field(default_factory=list)


class SentenceCheck(BaseModel):
    text: str
    type: SentenceType
    memory_ids: list[str]
    passed: bool
    failures: list[str] = Field(default_factory=list)  # structure | lexical | entailment
    reasons: list[str] = Field(default_factory=list)
    # set when the verifier replaced a wrong number with the child's rule's result
    repaired_from: str | None = None


class GITurn(BaseModel):
    sentences: list[Sentence]
    text: str
    mode: Mode
    language: Language
    backend: str
    fallback_used: bool
    attempts: int
    claims_generated: int  # claim sentences the backend produced, over all attempts
    claims_blocked: int  # of those, how many failed verification
    latency_ms: float
    # Sentences that passed verification but were dropped because they leaned on a dropped one.
    dropped_dependent: list[str] = Field(default_factory=list)
    checks: list[SentenceCheck] = Field(default_factory=list)  # final attempt's checks

    @property
    def claim_sentences(self) -> list[Sentence]:
        return [s for s in self.sentences if s.type == SentenceType.CLAIM]
