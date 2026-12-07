from __future__ import annotations

import socket
from datetime import UTC, datetime, timedelta

import pytest

from gi_engine.clock import FakeClock
from gi_engine.events import EventKind, EventLog
from gi_engine.rng import IdFactory, make_rng
from gi_engine.store import InMemoryStore


def test_fake_clock_moves_only_when_told() -> None:
    clock = FakeClock(datetime(2026, 3, 1, tzinfo=UTC))
    assert clock.now() == clock.now() == datetime(2026, 3, 1, tzinfo=UTC)
    clock.advance(days=2, hours=3)
    assert clock.now() == datetime(2026, 3, 3, 3, tzinfo=UTC)
    clock.advance(timedelta(minutes=5))
    assert clock.now().minute == 5


def test_fake_clock_rejects_naive_and_backwards_times() -> None:
    with pytest.raises(ValueError):
        FakeClock(datetime(2026, 3, 1))
    clock = FakeClock(datetime(2026, 3, 1, tzinfo=UTC))
    with pytest.raises(ValueError):
        clock.set(datetime(2026, 2, 1, tzinfo=UTC))


def test_same_seed_same_sequence_and_streams_differ() -> None:
    a, b = make_rng(7), make_rng(7)
    assert [a.random() for _ in range(5)] == [b.random() for _ in range(5)]
    assert make_rng(7, "ids").random() != make_rng(7, "recall").random()
    assert make_rng(7).random() != make_rng(8).random()


def test_id_factory_is_deterministic() -> None:
    first = IdFactory(make_rng(1, "ids"))
    second = IdFactory(make_rng(1, "ids"))
    ids = [first.new("mem") for _ in range(3)]
    assert ids == [second.new("mem") for _ in range(3)]
    assert len(set(ids)) == 3 and all(i.startswith("mem_") for i in ids)


def test_event_log_appends_in_order_with_clock_time(clock: FakeClock, events: EventLog) -> None:
    first = events.append(EventKind.TEACH, {"text": "hi"}, agent_id="gi_1")
    clock.advance(hours=1)
    events.append(EventKind.LLM_CALL, {"role": "extract"})
    events.append(EventKind.RECALL, {"n": 2}, agent_id="gi_2")

    everything = events.all()
    assert [e.kind for e in everything] == [EventKind.TEACH, EventKind.LLM_CALL, EventKind.RECALL]
    assert everything[0] == first
    assert everything[1].ts - everything[0].ts == timedelta(hours=1)
    assert [e.kind for e in events.all(agent_id="gi_1")] == [EventKind.TEACH]
    assert len(events.all(kind=EventKind.LLM_CALL)) == 1


def test_event_log_has_no_mutation_api() -> None:
    assert not any(hasattr(EventLog, n) for n in ("update", "delete", "remove", "clear"))


def test_returned_events_cannot_change_the_log(store: InMemoryStore, events: EventLog) -> None:
    events.append(EventKind.TEACH, {"text": "a"})
    store.events()[0]["payload"]["text"] = "tampered"
    assert events.all()[0].payload["text"] == "a"


def test_network_is_blocked_in_tests() -> None:
    with pytest.raises(RuntimeError):
        socket.create_connection(("example.com", 80))
