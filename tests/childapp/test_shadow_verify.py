"""The shadow verifier (pilot): sentences Pip said that code settled (code first, rules R1-R5)
are re-checked by the verify model after the reply. The child never waits for it, nothing the
child heard changes, every check is logged, and each disagreement goes to the team's report.
Fake models only."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from gi_engine.clock import FakeClock
from gi_engine.events import EventLog
from gi_engine.llm import LLM, FakeTransport, LLMError, LLMRequest, Role
from gi_engine.locales import Locales
from gi_engine.memory.models import Language
from gi_engine.playground.session import after_reply_unlocked
from gi_engine.rng import IdFactory, make_rng
from gi_engine.store.memory import InMemoryStore
from gi_engine.voice import Mode, Verifier, VoiceRequest
from gi_engine.voice import config as voice_config
from gi_engine.voice.models import Draft, Sentence, SentenceType
from gi_engine.voice.verify import Settled

from ..sim.conftest import FakeFactory
from ..voice.conftest import MODELS, entail_all, recalled
from .test_childapp import teach
from .test_fast_turns import _child, _client, _held

LOCALES = Locales()
WATER = recalled("mem_w", "Plants need water.")


def _verifier(responder: Any) -> tuple[Verifier, FakeTransport]:
    events = EventLog(InMemoryStore(), FakeClock(), IdFactory(make_rng(7, "shadow")))
    transport = FakeTransport({Role.VERIFY: responder})
    llm = LLM(transport, events, MODELS, sleep=lambda s: None)
    v = Verifier(
        llm,
        LOCALES.stopwords(),
        LOCALES.hedge_words(),
        [LOCALES.text(lang, "not_taught") for lang in ("en", "fr")],
        LOCALES.vocabulary(),
        code_first=True,
        code_rules=True,
    )
    return v, transport


def _req(child: str = "Tell me what you know.") -> VoiceRequest:
    return VoiceRequest(
        agent_id="gi",
        session_id="s1",
        mode=Mode.ANSWER_QUESTION,
        language=Language.EN,
        child_age=9,
        child_turn=child,
        recalled=[WATER],
    )


def _settled(text: str, kind: str = "claim", ids: tuple[str, ...] = ("mem_w",)) -> list[Settled]:
    v, transport = _verifier(entail_all(False))
    out: list[Settled] = []
    s = Sentence(text=text, type=SentenceType(kind), memory_ids=list(ids))
    v.check(Draft(sentences=[s], backend="t"), _req(), settled_out=out)
    assert not transport.requests  # settled in code: no verify call
    return out


def test_sentences_settled_in_code_are_collected_with_how() -> None:
    [first] = _settled("Plants need water.")
    assert first.by == voice_config.CODE_FIRST and first.kind == "statement"
    [r1] = _settled("Ooh, you said plants need water.")
    assert r1.by == f"{voice_config.CODE_RULE} R1"
    [r5] = _settled("Ooh, that's a tricky one!")
    assert r5.by == f"{voice_config.CODE_RULE} R5" and r5.kind == "feeling"


def test_a_sentence_the_verify_model_decides_is_not_collected() -> None:
    v, transport = _verifier(entail_all(True))
    out: list[Settled] = []
    s = Sentence(text="Plants need water and light.", type=SentenceType.CLAIM, memory_ids=["mem_w"])
    v.check(Draft(sentences=[s], backend="t"), _req(), settled_out=out)
    assert transport.requests and out == []


def test_shadow_reports_a_block_a_kind_change_and_an_agreement() -> None:
    cases = _settled("Plants need water.") + _settled("Ooh, that's a tricky one!")
    blocking, _ = _verifier(entail_all(False))
    statement, feeling = blocking.shadow(cases, _req())
    assert statement.would_block and statement.disagrees
    # the fake calls every sentence a statement: the feeling is typed otherwise (and blocked)
    assert feeling.kind_differs and feeling.code_kind == "feeling"
    agreeing, _ = _verifier(entail_all(True, feelings=("Ooh, that's a tricky one!",)))
    assert not any(r.disagrees for r in agreeing.shadow(cases, _req()))


def test_an_unanswered_shadow_call_is_no_disagreement() -> None:
    def down(req: LLMRequest) -> dict[str, Any]:
        raise LLMError("outage")

    v, _ = _verifier(down)
    [r] = v.shadow(_settled("Plants need water."), _req())
    assert r.model_kind is None and not r.disagrees


class Blocking(FakeFactory):
    """The verify model blocks everything: a sentence the child heard was settled in code."""

    def __call__(self) -> FakeTransport:
        t = super().__call__()
        t.responders[Role.VERIFY] = entail_all(False)
        return t


def test_the_child_app_checks_after_the_reply_and_reports_disagreements(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    held = _held(monkeypatch)
    factory = Blocking()
    client: TestClient = _client(tmp_path, factory)
    _child(client)
    teach(client, "plants need water")
    after, g = held[-1]
    after_reply_unlocked(g, after._lock)
    before = len(factory.requests)
    out = teach(client, "what do plants need?")
    assert out["text"] == "Plants need water."  # said back word for word: code first
    # The reply is out and no verify call was made for it: the shadow check comes after.
    assert not [r for r in factory.requests[before:] if r.role == Role.VERIFY]
    assert not [e for e in g.store.events() if e["kind"] == "shadow_verify"]
    after, g = held[-1]
    after_reply_unlocked(g, after._lock)
    shadow_calls = [r for r in factory.requests[before:] if r.role == Role.VERIFY]
    assert len(shadow_calls) == 1
    payload = json.loads(shadow_calls[0].messages[0][1])
    assert payload["child_just_said"] == "what do plants need?"
    assert [s["sentence"] for s in payload["sentences"]] == ["Plants need water."]
    [event] = [e for e in g.store.events() if e["kind"] == "shadow_verify"]
    assert event["payload"]["disagreements"] == 1
    assert g.meta.history[-1]["gi"] == "Plants need water."  # nothing the child heard changes
    report = client.get("/app/api/grownup/shadow").json()
    assert report["would_block"] == 1
    [row] = report["disagreements"]
    assert row["text"] == "Plants need water." and row["by"] == voice_config.CODE_FIRST
    assert row["profile_id"] == "p1" and row["event_id"] == event["id"]
    export = client.get("/app/api/grownup/profiles/p1/export").json()
    assert [r["event_id"] for r in export["shadow_disagreements"]] == [event["id"]]
    calls = sum(1 for e in g.store.events() if e["kind"] == "llm_call")
    assert g.meta.totals.calls == calls  # the shadow call is counted, once


def test_agreement_is_logged_but_not_reported(tmp_path: Path) -> None:
    client = _client(tmp_path, FakeFactory())
    _child(client)
    teach(client, "plants need water")
    teach(client, "what do plants need?")
    log = client.get("/app/api/grownup/profiles/p1/export").json()
    shadows = [e for e in log["events"] if e["kind"] == "shadow_verify"]
    assert shadows and all(e["payload"]["disagreements"] == 0 for e in shadows)
    assert log["shadow_disagreements"] == []
    assert client.get("/app/api/grownup/shadow").json()["disagreements"] == []
