from __future__ import annotations

import socket

import pytest

from gi_engine.clock import FakeClock
from gi_engine.events import EventLog
from gi_engine.rng import IdFactory, make_rng
from gi_engine.store import InMemoryStore


class NetworkBlocked(RuntimeError):
    pass


LOOPBACK = frozenset({"127.0.0.1", "::1"})


@pytest.fixture(autouse=True)
def _no_network(monkeypatch: pytest.MonkeyPatch) -> None:
    """Unit tests never hit the network: any outbound connection fails loudly. Loopback
    stays open: on Windows, asyncio's event loop builds its wake-up socketpair from it."""

    def refuse(*args: object, **kwargs: object) -> None:
        raise NetworkBlocked("tests must not use the network; use a recorded fixture")

    def guard(original):  # noqa: ANN001, ANN202
        def connect(self: socket.socket, address: object) -> object:
            host = address[0] if isinstance(address, tuple) else None
            if host in LOOPBACK:
                return original(self, address)
            return refuse()

        return connect

    monkeypatch.setattr(socket.socket, "connect", guard(socket.socket.connect))
    monkeypatch.setattr(socket.socket, "connect_ex", guard(socket.socket.connect_ex))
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
