from __future__ import annotations

import threading
from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field

from gi_engine.clock import Clock
from gi_engine.rng import IdFactory
from gi_engine.store.base import Store


class EventKind(StrEnum):
    TEACH = "teach"
    ENCODE = "encode"
    RECALL = "recall"
    REVIEW = "review"
    CONSOLIDATION = "consolidation"
    CORRECTION = "correction"
    CONFLICT_RESOLVED = "conflict_resolved"
    JUDGE = "judge"
    VOICE_TURN = "voice_turn"
    VERIFY = "verify"
    QUIZ_ANSWER = "quiz_answer"
    LLM_CALL = "llm_call"
    LLM_REFUSAL = "llm_refusal"
    SESSION_START = "session_start"
    REACTION = "reaction"  # a child's reaction button, or Pip's light reaction (playground)
    # The verify model's re-check, after the reply, of sentences code settled (child app)
    SHADOW_VERIFY = "shadow_verify"


# Sets that collect the ids of the events this thread appends (collect_events).
_collectors: ContextVar[tuple[set[str], ...]] = ContextVar("event_collectors", default=())


@contextmanager
def collect_events(*into: set[str]) -> Iterator[None]:
    """Inside the block, the ids of the events this thread appends are added to each set as
    they are appended. Work running alongside a turn (the child app's extraction, the pack
    judge after the reply) keeps its model calls apart from the turn's this way."""
    token = _collectors.set(_collectors.get() + into)
    try:
        yield
    finally:
        _collectors.reset(token)


class Event(BaseModel):
    id: str
    ts: datetime
    kind: EventKind
    agent_id: str | None = None
    session_id: str | None = None
    payload: dict[str, Any] = Field(default_factory=dict)


class EventLog:
    """Append-only log. There is deliberately no way to change or remove an event.
    Appends are serialised: the child app's extraction call logs from its own thread while the
    reply is made (the id and the append happen together, so ids never repeat)."""

    def __init__(self, store: Store, clock: Clock, ids: IdFactory) -> None:
        self._store = store
        self._clock = clock
        self._ids = ids
        self._lock = threading.Lock()

    def append(
        self,
        kind: EventKind,
        payload: dict[str, Any] | None = None,
        *,
        agent_id: str | None = None,
        session_id: str | None = None,
    ) -> Event:
        with self._lock:
            event = Event(
                id=self._ids.new("ev"),
                ts=self._clock.now(),
                kind=kind,
                agent_id=agent_id,
                session_id=session_id,
                payload=payload or {},
            )
            for ids in _collectors.get():
                ids.add(event.id)
            self._store.append_event(event.model_dump(mode="json"))
        return event

    def all(self, kind: EventKind | None = None, agent_id: str | None = None) -> list[Event]:
        events = [Event.model_validate(e) for e in self._store.events()]
        return [
            e
            for e in events
            if (kind is None or e.kind == kind) and (agent_id is None or e.agent_id == agent_id)
        ]
