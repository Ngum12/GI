"""One child turn into GI memory: extract, log, encode. GI side only; judging is separate."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from gi_engine.events import EventKind, EventLog
from gi_engine.extraction.extract import Extractor, to_new_claims
from gi_engine.extraction.models import ExtractionInput, ExtractionResult, MemoryRef, Turn
from gi_engine.memory.engine import MemoryEngine, MemorySession, TeachOutcome
from gi_engine.memory.models import Language, RecalledItem

WITHHELD = "[withheld: unsafe]"


@dataclass(frozen=True)
class TeachTurn:
    extraction: ExtractionResult
    outcomes: list[TeachOutcome]
    teach_event_id: str


def extraction_input(
    *,
    memory: MemoryEngine,
    session: MemorySession,
    utterance: str,
    language: Language,
    recent_turns: list[Turn],
    gi_last_question: str | None,
    recalled: list[RecalledItem],
) -> ExtractionInput:
    """What the extraction model is shown. Reads memory only."""
    recalled_refs = [MemoryRef(id=r.item.id, claim=r.item.claim) for r in recalled]
    recalled_ids = {r.id for r in recalled_refs}
    candidates = [
        MemoryRef(id=i.id, claim=i.claim)
        for i in memory.reteach_candidates(utterance, session)
        if i.id not in recalled_ids
    ]
    return ExtractionInput(
        utterance=utterance,
        language=language,
        recent_turns=recent_turns,
        gi_last_question=gi_last_question,
        recalled=recalled_refs,
        reteach_candidates=candidates,
    )


def record_turn(
    *,
    result: ExtractionResult,
    inp: ExtractionInput,
    memory: MemoryEngine,
    events: EventLog,
    session: MemorySession,
    now: datetime | None = None,
) -> TeachTurn:
    """The extraction's result logged and encoded into memory (the only memory writes)."""
    unsafe = result.unsafe is not None
    event = events.append(
        EventKind.TEACH,
        {
            # Unsafe input (personal data, insults) is never written to the research log.
            "utterance": WITHHELD if unsafe else inp.utterance,
            "language": inp.language.value,
            "model_output": None if unsafe else result.output.model_dump(mode="json"),
            "claims": [c.model_dump(mode="json") for c in result.claims],
            "dropped": [] if unsafe else [d.model_dump() for d in result.dropped],
            "needs_clarification": result.needs_clarification,
            "unsafe": result.unsafe,
            "refused": result.refused,
            "reteach_candidates": [c.id for c in inp.reteach_candidates],
        },
        agent_id=session.agent_id,
        session_id=session.session_id,
    )
    outcomes = memory.teach(
        session.agent_id,
        to_new_claims(result, inp.language),
        now=now,
        session=session,
        source_event_id=event.id,
    )
    return TeachTurn(extraction=result, outcomes=outcomes, teach_event_id=event.id)


def teach_turn(
    *,
    extractor: Extractor,
    memory: MemoryEngine,
    events: EventLog,
    session: MemorySession,
    utterance: str,
    language: Language,
    recent_turns: list[Turn],
    gi_last_question: str | None,
    recalled: list[RecalledItem],
    now: datetime | None = None,
) -> TeachTurn:
    inp = extraction_input(
        memory=memory,
        session=session,
        utterance=utterance,
        language=language,
        recent_turns=recent_turns,
        gi_last_question=gi_last_question,
        recalled=recalled,
    )
    result = extractor.extract(inp, agent_id=session.agent_id, session_id=session.session_id)
    return record_turn(
        result=result, inp=inp, memory=memory, events=events, session=session, now=now
    )
