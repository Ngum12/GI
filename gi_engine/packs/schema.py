"""Content pack schema: the system mind for one topic. Subject-specific material is data here."""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

PACK_ID_PATTERN = r"^[a-z][a-z0-9_]*(\.[a-z][a-z0-9_]*)+$"
SEMVER_PATTERN = r"^\d+\.\d+\.\d+(-[0-9A-Za-z.-]+)?$"
LOCALE_PATTERN = r"^[a-z]{2}$"
ITEM_ID_PATTERN = r"^[a-z][a-z0-9_]*$"

ItemId = Annotated[str, StringConstraints(pattern=ITEM_ID_PATTERN)]
Locale = Annotated[str, StringConstraints(pattern=LOCALE_PATTERN)]
NonEmpty = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]

# locale -> text, and locale -> list of texts
LocalizedText = dict[Locale, NonEmpty]
LocalizedList = dict[Locale, list[NonEmpty]]


class Subject(StrEnum):
    MATH = "math"
    SCIENCE = "science"
    ENGLISH = "english"
    FRENCH = "french"
    HISTORY = "history"
    OTHER = "other"


class QuestionType(StrEnum):
    RECALL = "recall"
    TRANSFER = "transfer"
    WHY = "why"  # asks for a reason: answered by joining taught ideas
    MISCONCEPTION_PROBE = "misconception_probe"


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class CurriculumMapping(_Strict):
    curriculum: NonEmpty
    grade: NonEmpty
    reference: NonEmpty


class Concept(_Strict):
    id: ItemId
    label: LocalizedText
    description: LocalizedText
    prerequisites: list[ItemId] = Field(default_factory=list)
    confusable_with: list[ItemId] = Field(default_factory=list)


class Misconception(_Strict):
    id: ItemId
    concept_id: ItemId
    statement: LocalizedText
    child_phrasings: LocalizedList
    why: NonEmpty
    reveal_question_id: ItemId


class Question(_Strict):
    id: ItemId
    concept_ids: list[ItemId] = Field(min_length=1)
    type: QuestionType
    prompt: LocalizedText
    answer: LocalizedText
    accept: LocalizedList
    misconception_answers: dict[ItemId, LocalizedText] = Field(default_factory=dict)


class Probe(_Strict):
    id: ItemId
    prompt: LocalizedText


class Pack(_Strict):
    id: Annotated[str, StringConstraints(pattern=PACK_ID_PATTERN)]
    subject: Subject
    version: Annotated[str, StringConstraints(pattern=SEMVER_PATTERN)]
    locales: list[Locale] = Field(min_length=1)
    curricula: list[CurriculumMapping] = Field(default_factory=list)
    age_band: tuple[int, int]
    concepts: list[Concept] = Field(min_length=1)
    misconceptions: list[Misconception] = Field(default_factory=list)
    questions: list[Question] = Field(min_length=1)
    probes_untaught: list[Probe] = Field(default_factory=list)
    board_tools: list[NonEmpty] = Field(default_factory=list)

    @model_validator(mode="after")
    def _age_band_ordered(self) -> Pack:
        low, high = self.age_band
        if not 0 < low <= high:
            raise ValueError(f"age_band must be [min, max], 0 < min <= max, got {self.age_band}")
        return self

    def concept(self, concept_id: str) -> Concept:
        return next(c for c in self.concepts if c.id == concept_id)

    def question(self, question_id: str) -> Question:
        return next(q for q in self.questions if q.id == question_id)

    def misconception(self, misconception_id: str) -> Misconception:
        return next(m for m in self.misconceptions if m.id == misconception_id)
