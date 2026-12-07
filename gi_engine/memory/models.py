"""The GI's mind. No correctness fields here: correctness is the system mind's TruthAnnotation."""

from __future__ import annotations

from datetime import date, datetime
from enum import StrEnum

from pydantic import BaseModel, Field

MEMORY_COLLECTION = "gi_memory_items"
AGENT_COLLECTION = "gi_agents"


class Language(StrEnum):
    EN = "en"
    FR = "fr"


class ItemKind(StrEnum):
    FACT = "fact"
    RULE = "rule"
    PROCEDURE = "procedure"
    EXAMPLE = "example"


class LinkKind(StrEnum):
    BECAUSE = "because"
    EXAMPLE_OF = "example_of"
    RELATED = "related"
    CONTRASTS = "contrasts"


class StoreKind(StrEnum):
    FAST = "fast"
    SLOW = "slow"


class Status(StrEnum):
    ACTIVE = "active"
    SUPERSEDED = "superseded"
    CONFLICTING = "conflicting"


class TeachingQuality(StrEnum):
    SHALLOW = "shallow"
    ADEQUATE = "adequate"
    ELABORATED = "elaborated"


class RecallStrength(StrEnum):
    CLEAR = "clear"
    FUZZY = "fuzzy"


class Link(BaseModel):
    target_id: str
    kind: LinkKind


class Elaboration(BaseModel):
    """How well a claim was taught. A because-link is the reason and an example_of-link is the
    example, so each counts once; declared_links counts only the other links."""

    has_reason: bool = False
    has_example: bool = False
    declared_links: int = 0

    @property
    def quality(self) -> TeachingQuality:
        score = int(self.has_reason) + int(self.has_example) + int(self.declared_links > 0)
        if score == 0:
            return TeachingQuality.SHALLOW
        return TeachingQuality.ADEQUATE if score == 1 else TeachingQuality.ELABORATED


class CardState(BaseModel):
    """py-fsrs Card fields, stored so that no wall clock is ever consulted."""

    state: int
    step: int | None = None
    stability: float | None = None
    difficulty: float | None = None
    due: datetime | None = None
    last_review: datetime | None = None


class MemoryItem(BaseModel):
    id: str
    agent_id: str
    created_at: datetime
    source_event_id: str | None = None
    claim: str
    child_words: str
    language: Language
    kind: ItemKind
    elaboration: Elaboration = Field(default_factory=Elaboration)
    links: list[Link] = Field(default_factory=list)
    store: StoreKind = StoreKind.FAST
    card: CardState
    reviewed_days: list[date] = Field(default_factory=list)
    status: Status = Status.ACTIVE
    superseded_by: str | None = None
    conflicts_with: list[str] = Field(default_factory=list)
    # One-time consolidation effects, so each applies at most once.
    slow_boost_applied: bool = False
    fast_decay_applied: bool = False
    # Conflict rival id -> consecutive sessions this item was the much weaker side.
    weaker_sessions: dict[str, int] = Field(default_factory=dict)

    @property
    def recallable(self) -> bool:
        return self.status in (Status.ACTIVE, Status.CONFLICTING)


class AgentMemoryState(BaseModel):
    id: str  # the agent id
    last_consolidation_at: datetime | None = None
    last_conflict_check_session: str | None = None
    stability_scale: float | None = None  # per-child calibration (phase 2); None = default


class RecalledItem(BaseModel):
    item: MemoryItem
    strength: RecallStrength
    r_eff: float

    @property
    def fuzzy(self) -> bool:
        return self.strength == RecallStrength.FUZZY
