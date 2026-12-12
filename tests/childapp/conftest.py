from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from gi_engine.playground import config, listen, voices
from gi_engine.playground.app import create_app

from ..playground.test_tts import FakeSynth
from ..sim.conftest import FakeFactory

T0 = datetime(2026, 12, 14, 15, 0, tzinfo=UTC)


@pytest.fixture(autouse=True)
def no_voice_server(monkeypatch: pytest.MonkeyPatch) -> None:
    """No real voice server: the fake Anthropic voice speaks (as in the playground's tests)."""
    monkeypatch.setattr(voices, "health_check", lambda url, timeout_s=0.0: False)
    monkeypatch.setenv(config.VOICE_ENV, "anthropic")


class Clock:
    def __init__(self) -> None:
        self.now = T0

    def __call__(self) -> datetime:
        return self.now

    def days(self, n: int) -> None:
        self.now += timedelta(days=n)


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def factory() -> FakeFactory:
    return FakeFactory()


class FakeEars:
    """Speech to text without a server: the words it is told to hear, and what it was sent."""

    def __init__(self) -> None:
        self.text = "plants need water"
        self.calls: list[tuple[int, str]] = []
        self.offline = False

    def __call__(self, audio: bytes, lang: str) -> listen.Heard:
        self.calls.append((len(audio), lang))
        if self.offline:
            raise listen.ListenError("our speech server is not answering")
        return listen.Heard(text=self.text, seconds=1.0, latency_ms=5.0)


@pytest.fixture
def ears() -> FakeEars:
    return FakeEars()


@pytest.fixture
def client(tmp_path: Path, factory: FakeFactory, clock: Clock, ears: FakeEars) -> TestClient:
    app = create_app(
        data_dir=tmp_path / "data",
        transport_factory=factory,
        retriever_kind="bm25",
        clock=clock,
        synth_factory=FakeSynth,
        transcribe=ears,
    )
    return TestClient(app, client=("127.0.0.1", 50000))


@pytest.fixture
def child(client: TestClient) -> Callable[..., dict]:
    def make(nickname: str = "Zuri", language: str = "en", **extra: object) -> dict:
        body = {"nickname": nickname, "colour": "leaf", "animal": "rabbit", "language": language}
        r = client.post("/app/api/grownup/profiles", json=body | extra)
        assert r.status_code == 200, r.text
        return r.json()

    return make
