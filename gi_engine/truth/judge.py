from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from gi_engine.events import EventKind, EventLog
from gi_engine.llm import LLM, LLMRefusal, Role
from gi_engine.packs.schema import Pack
from gi_engine.rng import IdFactory
from gi_engine.store import Collection, Store
from gi_engine.truth.models import (
    TRUTH_COLLECTION,
    ClaimVerdict,
    JudgeOutput,
    TruthAnnotation,
    Verdict,
)
from gi_engine.truth.prompt import SYSTEM, build_user_message


@dataclass(frozen=True)
class Judgement:
    verdicts: list[ClaimVerdict | None]  # one per claim; None when unjudged (e.g. a refusal)
    model: str | None


class Judge:
    def __init__(self, llm: LLM) -> None:
        self._llm = llm

    def judge(
        self,
        claims: list[str],
        pack: Pack,
        language: str,
        agent_id: str | None = None,
        session_id: str | None = None,
    ) -> Judgement:
        if not claims:
            return Judgement([], None)
        try:
            result = self._llm.call(
                Role.JUDGE,
                system=SYSTEM,
                messages=[("user", build_user_message(claims, pack, language))],
                output=JudgeOutput,
                agent_id=agent_id,
                session_id=session_id,
            )
        except LLMRefusal as refusal:
            return Judgement([None] * len(claims), refusal.model)
        return Judgement(clean_verdicts(result.value, len(claims), pack), result.response.model)


def clean_verdicts(out: JudgeOutput, n_claims: int, pack: Pack) -> list[ClaimVerdict | None]:
    """One verdict per claim index; ids not in the pack are removed."""
    concepts = {c.id for c in pack.concepts}
    misconceptions = {m.id for m in pack.misconceptions}
    by_index: dict[int, ClaimVerdict] = {}
    for v in out.verdicts:
        if 0 <= v.claim_index < n_claims and v.claim_index not in by_index:
            by_index[v.claim_index] = v
    cleaned: list[ClaimVerdict | None] = []
    for i in range(n_claims):
        v = by_index.get(i)
        if v is None:
            cleaned.append(None)
            continue
        verdict, misconception = v.verdict, v.misconception_id
        if verdict == Verdict.MISCONCEPTION and misconception not in misconceptions:
            verdict, misconception = Verdict.INCORRECT_OTHER, None
        if verdict != Verdict.MISCONCEPTION:
            misconception = None
        cleaned.append(
            v.model_copy(
                update={
                    "concept_ids": [c for c in v.concept_ids if c in concepts],
                    "verdict": verdict,
                    "misconception_id": misconception,
                }
            )
        )
    return cleaned


class TruthStore:
    """System-mind storage. Kept in its own collection, away from GI memory."""

    def __init__(self, store: Store, events: EventLog, ids: IdFactory) -> None:
        self._annotations = Collection(store, TRUTH_COLLECTION, TruthAnnotation)
        self._events = events
        self._ids = ids

    def annotate(
        self,
        *,
        memory_item_id: str,
        agent_id: str,
        verdict: ClaimVerdict,
        pack: Pack,
        model: str | None,
        now: datetime,
        session_id: str | None = None,
    ) -> TruthAnnotation:
        annotation_id = self._ids.new("truth")
        while self._annotations.get(annotation_id) is not None:  # never replace one (see memory)
            annotation_id = self._ids.new("truth")
        annotation = TruthAnnotation(
            id=annotation_id,
            memory_item_id=memory_item_id,
            agent_id=agent_id,
            pack_id=pack.id,
            pack_version=pack.version,
            concept_ids=verdict.concept_ids,
            verdict=verdict.verdict,
            misconception_id=verdict.misconception_id,
            confidence=verdict.confidence,
            judged_at=now,
            model=model,
        )
        self._annotations.put(annotation)
        self._events.append(
            EventKind.JUDGE,
            {
                "annotation_id": annotation.id,
                "memory_item_id": memory_item_id,
                "verdict": annotation.verdict.value,
                "misconception_id": annotation.misconception_id,
                "concept_ids": annotation.concept_ids,
                "confidence": annotation.confidence,
                "model": model,
            },
            agent_id=agent_id,
            session_id=session_id,
        )
        return annotation

    def for_item(self, memory_item_id: str) -> list[TruthAnnotation]:
        return [a for a in self._annotations.all() if a.memory_item_id == memory_item_id]

    def for_agent(self, agent_id: str) -> list[TruthAnnotation]:
        return [a for a in self._annotations.all() if a.agent_id == agent_id]
