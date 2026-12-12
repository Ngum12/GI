"""Pip's words in the playground: our own model by default, Anthropic only when the team picks
it, and never Anthropic behind the team's back when our server is down."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from gi_engine.events import EventKind
from gi_engine.llm import FakeTransport, LLMRequest, Role, TransientLLMError
from gi_engine.locales import Locales
from gi_engine.packs import load_pack_by_id
from gi_engine.playground import config, voices
from gi_engine.playground.app import create_app
from gi_engine.voice.runtime_prompt import RuntimePrompt

from ..sim.conftest import FakeFactory, verify

PACK = "science.plants.needs"
T0 = datetime(2026, 3, 2, 16, 0, tzinfo=UTC)
NOT_TAUGHT = Locales().text("en", "not_taught")


class Server:
    """Our voice server, faked: up or down, and what the model says."""

    def __init__(self, reply: str | Exception = "You said plants need water.") -> None:
        self.up = True
        self.reply = reply
        self.requests: list[LLMRequest] = []

    def transport(self) -> FakeTransport:
        t = FakeTransport({Role.VOICE: lambda request: self.reply})
        t.requests = self.requests
        return t


@pytest.fixture
def server() -> Server:
    return Server()


@pytest.fixture
def factory() -> FakeFactory:
    return FakeFactory()


def _client(tmp_path: Path, factory: Any, server: Server, monkeypatch: pytest.MonkeyPatch) -> Any:
    monkeypatch.delenv(config.VOICE_ENV, raising=False)  # the shipped default: our model
    app = create_app(
        data_dir=tmp_path,
        transport_factory=factory,
        retriever_kind="bm25",
        clock=lambda: T0,
        voice_transport_factory=server.transport,
        voice_up=lambda: server.up,
    )
    return TestClient(app)


@pytest.fixture
def client(
    tmp_path: Path, factory: FakeFactory, server: Server, monkeypatch: pytest.MonkeyPatch
) -> TestClient:
    return _client(tmp_path, factory, server, monkeypatch)


def _new(client: TestClient) -> dict:
    r = client.post("/api/gi", json={"language": "en", "age_band": "9-11", "pack_id": PACK})
    assert r.status_code == 200, r.text
    return r.json()


def _teach(client: TestClient, text: str = "plants need water") -> dict:
    r = client.post("/api/teach", json={"text": text})
    assert r.status_code == 200, r.text
    return r.json()


def test_default_is_our_model(monkeypatch: pytest.MonkeyPatch) -> None:
    assert voices.default_voice({}) == "local"
    assert voices.default_voice({config.VOICE_ENV: "Anthropic"}) == "anthropic"
    with pytest.raises(ValueError):
        voices.default_voice({config.VOICE_ENV: "someone-else"})


def test_our_model_speaks_and_its_claims_cite_memory(
    client: TestClient, factory: FakeFactory, server: Server
) -> None:
    state = _new(client)
    assert state["settings"]["voice"] == "local" and state["voice"]["offline"] is False
    r = _teach(client)
    entry, state = r["entry"], r["state"]
    [item] = state["brain"]
    # After a teaching Pip also asks (voice/questions.py): our model gave none, so a why line.
    assert entry["gi"] == "You said plants need water. Why is that?"
    assert entry["voice"] == {"name": "local", "offline": False}
    sentence, question = entry["details"]["sentences"]
    assert sentence["type"] == "claim" and sentence["memory_ids"] == [item["id"]]
    assert question["type"] == "question" and not question["memory_ids"]
    # Our server got the voice call, with v1.3's runtime prompt; Anthropic got none of it.
    [request] = server.requests
    assert request.system == RuntimePrompt().system
    assert request.model == config.LOCAL_VOICE_MODEL
    assert "plants need water" in request.messages[0][1]
    roles = {r.role for r in factory.requests}
    assert Role.VOICE not in roles and Role.EXTRACT in roles
    assert Role.VERIFY not in roles  # said back word for word: passed in code (code first)
    # Logged like every call, and priced at zero (our own computer).
    assert entry["usage"]["roles"]["voice"]["calls"] == 1
    assert entry["usage"]["unpriced_calls"] == 0


def test_server_down_says_not_taught_and_never_asks_anthropic(
    client: TestClient, factory: FakeFactory, server: Server, tmp_path: Path
) -> None:
    state = _new(client)
    server.up = False
    entry = _teach(client)["entry"]
    assert entry["gi"] == NOT_TAUGHT
    assert entry["voice"] == {"name": "local", "offline": True}
    assert entry["details"]["fallback_used"] is True
    assert server.requests == []
    assert all(r.role not in (Role.VOICE, Role.VERIFY) for r in factory.requests)
    assert client.get("/api/state").json()["voice"]["offline"] is True
    events = (tmp_path / state["gi_id"] / config.STORE_DIR / "events.jsonl").read_text("utf-8")
    failures = [
        json.loads(line)["payload"]
        for line in events.splitlines()
        if json.loads(line)["kind"] == EventKind.VERIFY.value
    ]
    assert any(voices.OFFLINE in (f.get("error") or "") for f in failures)
    server.up = True  # back up: the next turn speaks again
    entry = _teach(client, "plants need light")["entry"]
    assert entry["voice"]["offline"] is False and entry["gi"] != NOT_TAUGHT


def test_server_failing_mid_turn_also_says_not_taught(
    client: TestClient, factory: FakeFactory, server: Server
) -> None:
    _new(client)
    server.reply = TransientLLMError("connection reset")
    entry = _teach(client)["entry"]
    assert entry["gi"] == NOT_TAUGHT and entry["voice"]["offline"] is True
    assert all(r.role != Role.VOICE for r in factory.requests)


def test_ungrounded_words_from_our_model_are_blocked(
    tmp_path: Path, server: Server, monkeypatch: pytest.MonkeyPatch
) -> None:
    def strict_verify(req: LLMRequest) -> dict:
        out = verify(req)
        for v, s in zip(out["verdicts"], json.loads(req.messages[0][1])["sentences"], strict=True):
            if "music" in s["sentence"]:
                v["support"] = "outside"
        return out

    class Strict(FakeFactory):
        def __call__(self) -> FakeTransport:
            t = super().__call__()
            t.responders[Role.VERIFY] = strict_verify
            return t

    server.reply = "Plants need music to grow."
    client = _client(tmp_path, Strict(), server, monkeypatch)
    _new(client)
    entry = _teach(client)["entry"]
    assert "music" not in entry["gi"]
    assert any("music" in b["text"] for b in entry["details"]["blocked"])


def test_team_switches_to_anthropic_and_back(
    client: TestClient, factory: FakeFactory, server: Server
) -> None:
    _new(client)
    state = client.post("/api/settings", json={"voice": "anthropic"}).json()
    assert state["settings"]["voice"] == "anthropic"
    entry = _teach(client)["entry"]
    assert entry["voice"]["name"] == "anthropic" and server.requests == []
    assert any(r.role == Role.VOICE for r in factory.requests)
    client.post("/api/settings", json={"voice": "local"})
    entry = _teach(client, "plants need light")["entry"]
    assert entry["voice"]["name"] == "local" and len(server.requests) == 1
    assert client.post("/api/settings", json={"voice": "nobody"}).status_code == 400
    assert client.get("/api/options").json()["word_voices"] == {
        "choices": list(config.VOICES),
        "default": "local",
    }


def test_answer_key_never_reaches_our_model(client: TestClient, server: Server) -> None:
    state = _new(client)
    _teach(client)
    q = state["questions"][0]
    client.post("/api/quiz", json={"id": q["id"]})
    answer_key = load_pack_by_id(PACK).question(q["id"]).answer["en"]
    assert server.requests
    assert all(answer_key not in json.dumps(r.canonical()) for r in server.requests)


def test_saved_gi_keeps_its_voice(client: TestClient) -> None:
    state = _new(client)
    client.post("/api/settings", json={"voice": "anthropic"})
    client.post(f"/api/gi/{state['gi_id']}/load")
    assert client.get("/api/state").json()["settings"]["voice"] == "anthropic"
