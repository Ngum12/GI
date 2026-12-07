from __future__ import annotations

import socket

import pytest

from gi_engine.clock import FakeClock
from gi_engine.events import EventLog
from gi_engine.rng import IdFactory, make_rng
from gi_engine.store import InMemoryStore


class NetworkBlocked(RuntimeError):
    pass


@pytest.fixture(autouse=True)
def _no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Unit tests never hit the network: any outbound connection fails loudly."""

    def refuse(*args: object, **kwargs: object) -> None:
        raise NetworkBlocked("tests must not use the network; use a recorded fixture")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket.socket, "connect_ex", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)


@pytest.fixture
def clock() -> FakeClock:
    return FakeClock()


@pytest.fixture
def store() -> InMemoryStore:
    return InMemoryStore()


@pytest.fixture
def events(store: InMemoryStore, clock: FakeClock) -> EventLog:
    return EventLog(store, clock, IdFactory(make_rng(7, "ids")))
