"""The GI's memory: encode, recall, consolidate, reconsolidate. See the memory-engine skill."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from enum import StrEnum

from pydantic import BaseModel, Field

from gi_engine.clock import Clock
from gi_engine.events import EventKind, EventLog
from gi_engine.memory import config
from gi_engine.memory.fsrs_adapter import Fsrs, Grade
from gi_engine.memory.models import (
    AGENT_COLLECTION,
    MEMORY_COLLECTION,
    AgentMemoryState,
    Elaboration,
    ItemKind,
    Language,
    Link,
    LinkKind,
    MemoryItem,
    RecalledItem,
    RecallStrength,
    Status,
    StoreKind,
    TeachingQuality,
)
from gi_engine.memory.retrievability import active_link_count, effective_retrievability
from gi_engine.memory.retrieval import Retriever
from gi_engine.rng import IdFactory, Rng
from gi_engine.store import Collection, Store
from gi_engine.text import content_tokens, jaccard

FIRST_GRADE = {
    TeachingQuality.SHALLOW: Grade.HARD,
    TeachingQuality.ADEQUATE: Grade.GOOD,
    TeachingQuality.ELABORATED: Grade.EASY,
}
RECALL_GRADE = {RecallStrength.CLEAR: Grade.GOOD, RecallStrength.FUZZY: Grade.HARD}


class ClaimLink(BaseModel):
    """A link declared by the child: to another claim of the same turn, or to a memory item."""

    kind: LinkKind
    to_claim_index: int | None = None
    to_memory_id: str | None = None


class NewClaim(BaseModel):
    """What extraction hands to memory for one claim."""

    claim: str
    child_words: str
    language: Language
    kind: ItemKind
    has_reason: bool = False
    has_example: bool = False
    links: list[ClaimLink] = Field(default_factory=list)
    correction_of_memory_id: str | None = None


class TeachAction(StrEnum):
    ENCODED = "encoded"
    RETAUGHT = "retaught"  # re-teach of an item that failed recall this session: Rating.Again
    SUPERSEDED = "superseded"  # correction of a reactivated item
    CONFLICT = "conflict"  # correction of an item not reactivated


@dataclass(frozen=True)
class TeachOutcome:
    claim_index: int
    item_id: str
    action: TeachAction
    target_id: str | None = None


@dataclass
class MemorySession:
    """Per-session working state: which items were reactivated, and when, in turns."""

    agent_id: str
    session_id: str
    turn: int = 0
    recalled_turn: dict[str, int] = field(default_factory=dict)
    failed: set[str] = field(default_factory=set)

    def next_turn(self) -> int:
        self.turn += 1
        return self.turn

    def reactivated(self, item_id: str) -> bool:
        last = self.recalled_turn.get(item_id)
        return last is not None and self.turn - last <= config.REACTIVATION_WINDOW_TURNS


@dataclass(frozen=True)
class ConsolidationResult:
    moved_to_slow: list[str]
    decayed: list[str]
    conflicts_resolved: list[str]


class MemoryEngine:
    def __init__(
        self,
        store: Store,
        events: EventLog,
        ids: IdFactory,
        clock: Clock,
        retriever: Retriever,
        stopwords: Iterable[str] = (),
    ) -> None:
        self._items = Collection(store, MEMORY_COLLECTION, MemoryItem)
        self._agents = Collection(store, AGENT_COLLECTION, AgentMemoryState)
        self._events = events
        self._ids = ids
        self._clock = clock
        self._retriever = retriever
        self._stopwords = tuple(stopwords)
        self.fsrs = Fsrs()

    # ------------------------------------------------------------------ access

    def items(self, agent_id: str) -> list[MemoryItem]:
        return [i for i in self._items.all() if i.agent_id == agent_id]

    def item(self, item_id: str) -> MemoryItem:
        return self._items.require(item_id)

    def _by_id(self, agent_id: str) -> dict[str, MemoryItem]:
        return {i.id: i for i in self.items(agent_id)}

    def agent_state(self, agent_id: str) -> AgentMemoryState:
        return self._agents.get(agent_id) or AgentMemoryState(id=agent_id)

    def _scale(self, agent_id: str) -> float:
        scale = self.agent_state(agent_id).stability_scale
        return config.CHILD_STABILITY_SCALE if scale is None else scale

    def r_eff(self, item_id: str, now: datetime) -> float:
        item = self.item(item_id)
        return effective_retrievability(item, self._by_id(item.agent_id), self.fsrs, now)

    # ------------------------------------------------------------------ reviews

    def _review(self, item: MemoryItem, grade: Grade, now: datetime, reason: str) -> MemoryItem:
        before = item.card.stability
        item.card = self.fsrs.review(item.card, grade, now, self._scale(item.agent_id))
        if now.date() not in item.reviewed_days:
            item.reviewed_days.append(now.date())
        self._items.put(item)
        self._events.append(
            EventKind.REVIEW,
            {
                "item_id": item.id,
                "grade": grade.name.lower(),
                "reason": reason,
                "stability_before": before,
                "stability_after": item.card.stability,
            },
            agent_id=item.agent_id,
        )
        return item

    # ------------------------------------------------------------------ encoding

    def _new_item(
        self,
        agent_id: str,
        claim: NewClaim,
        now: datetime,
        source_event_id: str | None,
        grade: Grade | None = None,
    ) -> MemoryItem:
        elaboration = Elaboration(
            has_reason=claim.has_reason,
            has_example=claim.has_example,
            declared_links=len(claim.links),
        )
        item = MemoryItem(
            id=self._ids.new("mem"),
            agent_id=agent_id,
            created_at=now,
            source_event_id=source_event_id,
            claim=claim.claim,
            child_words=claim.child_words,
            language=claim.language,
            kind=claim.kind,
            elaboration=elaboration,
            store=StoreKind.FAST,
            card=Fsrs.new_card(now),
        )
        grade = grade or FIRST_GRADE[elaboration.quality]
        self._events.append(
            EventKind.ENCODE,
            {
                "item_id": item.id,
                "claim": item.claim,
                "quality": elaboration.quality.value,
                "first_grade": grade.name.lower(),
            },
            agent_id=agent_id,
        )
        return self._review(item, grade, now, "encode")

    def _retaught_item(self, claim: NewClaim, session: MemorySession | None) -> MemoryItem | None:
        if session is None or not session.failed:
            return None
        tokens = content_tokens(claim.claim, self._stopwords)
        best: tuple[float, MemoryItem] | None = None
        for item_id in sorted(session.failed):
            item = self.item(item_id)
            if not item.recallable:
                continue
            score = jaccard(tokens, content_tokens(item.claim, self._stopwords))
            if score >= config.RETEACH_SIMILARITY and (best is None or score > best[0]):
                best = (score, item)
        return best[1] if best else None

    def teach(
        self,
        agent_id: str,
        claims: list[NewClaim],
        now: datetime | None = None,
        session: MemorySession | None = None,
        source_event_id: str | None = None,
    ) -> list[TeachOutcome]:
        now = now or self._clock.now()
        outcomes: list[TeachOutcome] = []
        for index, claim in enumerate(claims):
            target_id = claim.correction_of_memory_id
            target = self._items.get(target_id) if target_id else None
            if target is not None and target.agent_id == agent_id and target.recallable:
                outcomes.append(self._correct(index, target, claim, now, session, source_event_id))
                continue
            retaught = self._retaught_item(claim, session)
            if retaught is not None:
                assert session is not None
                self._review(retaught, Grade.AGAIN, now, "reteach")
                session.failed.discard(retaught.id)
                session.recalled_turn[retaught.id] = session.turn
                outcomes.append(TeachOutcome(index, retaught.id, TeachAction.RETAUGHT))
                continue
            item = self._new_item(agent_id, claim, now, source_event_id)
            outcomes.append(TeachOutcome(index, item.id, TeachAction.ENCODED))

        self._link_claims(agent_id, claims, outcomes)
        return outcomes

    def _link_claims(
        self, agent_id: str, claims: list[NewClaim], outcomes: list[TeachOutcome]
    ) -> None:
        ids = [o.item_id for o in outcomes]
        for index, claim in enumerate(claims):
            for link in claim.links:
                if link.to_claim_index is not None and 0 <= link.to_claim_index < len(ids):
                    target = ids[link.to_claim_index]
                elif link.to_memory_id is not None:
                    target = link.to_memory_id
                else:
                    continue
                self.add_link(agent_id, ids[index], target, link.kind)

    def add_link(self, agent_id: str, a_id: str, b_id: str, kind: LinkKind) -> None:
        """Links are associations: stored on both items."""
        if a_id == b_id:
            return
        a, b = self._items.get(a_id), self._items.get(b_id)
        if a is None or b is None or a.agent_id != agent_id or b.agent_id != agent_id:
            return
        for source, target in ((a, b), (b, a)):
            if not any(lk.target_id == target.id for lk in source.links):
                source.links.append(Link(target_id=target.id, kind=kind))
                self._items.put(source)

    # ------------------------------------------------------------------ reconsolidation

    def _correct(
        self,
        index: int,
        target: MemoryItem,
        claim: NewClaim,
        now: datetime,
        session: MemorySession | None,
        source_event_id: str | None,
    ) -> TeachOutcome:
        reactivated = session is not None and session.reactivated(target.id)
        if reactivated:
            new = self._new_item(target.agent_id, claim, now, source_event_id, grade=Grade.GOOD)
            for link in target.links:
                self.add_link(target.agent_id, new.id, link.target_id, link.kind)
            self._supersede(target.id, new.id, now, reason="correction_reactivated")
            action = TeachAction.SUPERSEDED
        else:
            new = self._new_item(target.agent_id, claim, now, source_event_id)
            target = self.item(target.id)
            new = self.item(new.id)
            target.status = new.status = Status.CONFLICTING
            if new.id not in target.conflicts_with:
                target.conflicts_with.append(new.id)
            new.conflicts_with.append(target.id)
            self._items.put(target)
            self._items.put(new)
            action = TeachAction.CONFLICT
        self._events.append(
            EventKind.CORRECTION,
            {"target_id": target.id, "new_id": new.id, "mode": action.value},
            agent_id=target.agent_id,
            session_id=session.session_id if session else None,
        )
        return TeachOutcome(index, new.id, action, target_id=target.id)

    def _supersede(self, loser_id: str, winner_id: str, now: datetime, reason: str) -> None:
        loser = self.item(loser_id)
        loser.status = Status.SUPERSEDED
        loser.superseded_by = winner_id
        former_conflicts = loser.conflicts_with
        loser.conflicts_with = []
        self._items.put(loser)
        for other_id in former_conflicts:
            other = self._items.get(other_id)
            if other is None:
                continue
            other.conflicts_with = [c for c in other.conflicts_with if c != loser_id]
            if other.status == Status.CONFLICTING and not other.conflicts_with:
                other.status = Status.ACTIVE
            self._items.put(other)
        if former_conflicts:
            self._events.append(
                EventKind.CONFLICT_RESOLVED,
                {"superseded": loser_id, "winner": winner_id, "reason": reason},
                agent_id=loser.agent_id,
            )

    def resolve_faded_conflicts(self, agent_id: str, now: datetime) -> list[str]:
        """A conflicting item whose R_eff falls below the threshold is superseded."""
        superseded: list[str] = []
        for item_id in [i.id for i in self.items(agent_id) if i.status == Status.CONFLICTING]:
            by_id = self._by_id(agent_id)  # fresh: an earlier supersede may have changed things
            item = by_id[item_id]
            if item.status != Status.CONFLICTING or not item.conflicts_with:
                continue
            r_eff = effective_retrievability(item, by_id, self.fsrs, now)
            if r_eff < config.CONFLICT_RESOLVE_R_EFF:
                self._supersede(item.id, item.conflicts_with[0], now, reason="faded")
                superseded.append(item.id)
        return superseded

    # ------------------------------------------------------------------ recall

    def recall(
        self,
        agent_id: str,
        cue: str,
        now: datetime | None = None,
        rng: Rng | None = None,
        session: MemorySession | None = None,
    ) -> list[RecalledItem]:
        if rng is None:
            raise ValueError("recall needs an injected seeded rng")
        now = now or self._clock.now()
        self.resolve_faded_conflicts(agent_id, now)
        by_id = self._by_id(agent_id)
        candidates = self._retriever.search(
            cue, [i for i in by_id.values() if i.recallable], config.RECALL_TOP_K
        )
        # Compute every R_eff before any review changes the cards.
        r_effs = [effective_retrievability(i, by_id, self.fsrs, now) for i in candidates]

        recalled: list[RecalledItem] = []
        attempts = []
        for item, r_eff in zip(candidates, r_effs, strict=True):
            u = rng.random()
            if u < r_eff:
                strength = (
                    RecallStrength.CLEAR
                    if r_eff >= config.CLEAR_THRESHOLD
                    else RecallStrength.FUZZY
                )
                item = self._review(item, RECALL_GRADE[strength], now, f"recall_{strength.value}")
                recalled.append(RecalledItem(item=item, strength=strength, r_eff=r_eff))
                if session is not None:
                    session.recalled_turn[item.id] = session.turn
                    session.failed.discard(item.id)
                outcome = strength.value
            else:
                if session is not None:
                    session.failed.add(item.id)
                outcome = "failed"
            attempts.append(
                {"item_id": item.id, "r_eff": round(r_eff, 6), "u": round(u, 6), "outcome": outcome}
            )
        self._events.append(
            EventKind.RECALL,
            {"cue": cue, "attempts": attempts},
            agent_id=agent_id,
            session_id=session.session_id if session else None,
        )
        return recalled

    # ------------------------------------------------------------------ consolidation

    def consolidation_due(self, agent_id: str, now: datetime) -> bool:
        last = self.agent_state(agent_id).last_consolidation_at
        return last is None or now - last >= timedelta(hours=config.CONSOLIDATION_MIN_GAP_HOURS)

    def consolidate_if_due(
        self, agent_id: str, now: datetime | None = None
    ) -> ConsolidationResult | None:
        now = now or self._clock.now()
        return self.consolidate(agent_id, now) if self.consolidation_due(agent_id, now) else None

    def consolidate(self, agent_id: str, now: datetime | None = None) -> ConsolidationResult:
        now = now or self._clock.now()
        resolved = self.resolve_faded_conflicts(agent_id, now)
        by_id = self._by_id(agent_id)
        moved: list[str] = []
        decayed: list[str] = []
        for item in by_id.values():
            if item.store != StoreKind.FAST or not item.recallable:
                continue
            spaced = len(item.reviewed_days) >= config.SLOW_MIN_REVIEW_DAYS
            linked = (
                active_link_count(item, by_id) >= config.SLOW_MIN_ACTIVE_LINKS
                and effective_retrievability(item, by_id, self.fsrs, now) >= config.SLOW_MIN_R_EFF
            )
            if spaced or linked:
                item.store = StoreKind.SLOW
                if not item.slow_boost_applied and item.card.stability is not None:
                    item.card.stability *= config.SLOW_STABILITY_BOOST
                    item.slow_boost_applied = True
                moved.append(item.id)
            elif (
                now - item.created_at > timedelta(days=config.FAST_STALE_AFTER_DAYS)
                and not item.fast_decay_applied
                and item.card.stability is not None
            ):
                item.card.stability *= 1.0 - config.FAST_STALE_STABILITY_LOSS
                item.fast_decay_applied = True
                decayed.append(item.id)
            else:
                continue
            self._items.put(item)

        state = self.agent_state(agent_id)
        state.last_consolidation_at = now
        self._agents.put(state)
        self._events.append(
            EventKind.CONSOLIDATION,
            {
                "moved_to_slow": len(moved),
                "decayed": len(decayed),
                "conflicts_resolved": len(resolved),
                "item_ids_moved": moved,
                "item_ids_decayed": decayed,
            },
            agent_id=agent_id,
        )
        return ConsolidationResult(moved, decayed, resolved)
