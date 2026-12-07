from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest
from pydantic import BaseModel, Field

from gi_engine.events import EventKind, EventLog
from gi_engine.llm import (
    LLM,
    AnthropicTransport,
    Cassette,
    FakeTransport,
    LLMOutputError,
    LLMRefusal,
    LLMRequest,
    MissingRecording,
    RecordingTransport,
    ReplayTransport,
    Role,
    TransientLLMError,
    build_transport,
    models_from_env,
    strict_schema,
)

MODELS = {
    Role.EXTRACT: "claude-sonnet-5-5",
    Role.JUDGE: "claude-sonnet-5-5",
    Role.VOICE: "claude-haiku-5-5",
    Role.VERIFY: "claude-haiku-5-5",
}


class Inner(BaseModel):
    text: str
    score: float = Field(ge=0, le=1)


class Out(BaseModel):
    items: list[Inner]
    note: str | None = None


class Ticker:
    """Fake timer: each reading is 0.25 s after the previous one."""

    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        self.t += 0.25
        return self.t


def make_llm(transport: Any, events: EventLog, **kw: Any) -> LLM:
    return LLM(transport, events, MODELS, timer=Ticker(), sleep=lambda s: None, **kw)


def call(llm: LLM, role: Role = Role.EXTRACT, text: str = "hi") -> Any:
    return llm.call(role, system="sys", messages=[("user", text)], output=Out, agent_id="gi_1")


GOOD = {"items": [{"text": "plants need light", "score": 0.9}], "note": None}


def test_models_from_env_defaults_and_overrides() -> None:
    assert models_from_env({}) == MODELS
    assert models_from_env({"GI_MODEL_VOICE": "local-x"})[Role.VOICE] == "local-x"


def test_strict_schema_closes_objects_and_drops_unsupported_keys() -> None:
    schema = strict_schema(Out)
    assert schema["additionalProperties"] is False
    inner = schema["$defs"]["Inner"]
    assert inner["additionalProperties"] is False
    assert "minimum" not in str(schema) and "title" not in str(schema)


def test_call_validates_and_logs_tokens_and_latency(events: EventLog) -> None:
    fake = FakeTransport({Role.EXTRACT: GOOD}, tokens=(321, 45))
    result = call(make_llm(fake, events))
    assert result.value.items[0].text == "plants need light"
    assert result.attempts == 1 and result.latency_ms == pytest.approx(250.0)

    request = fake.requests[0]
    assert request.model == "claude-sonnet-5-5" and request.effort == "medium"
    (event,) = events.all(kind=EventKind.LLM_CALL)
    assert event.agent_id == "gi_1"
    p = event.payload
    assert (p["role"], p["model"], p["input_tokens"], p["output_tokens"]) == (
        "extract",
        "claude-sonnet-5-5",
        321,
        45,
    )
    assert p["latency_ms"] == pytest.approx(250.0) and p["outcome"] == "ok"


def test_role_picks_model(events: EventLog) -> None:
    fake = FakeTransport({Role.VOICE: GOOD})
    call(make_llm(fake, events), role=Role.VOICE)
    assert fake.requests[0].model == "claude-haiku-5-5"
    assert fake.requests[0].effort == "low"


def test_invalid_output_is_retried_then_succeeds(events: EventLog) -> None:
    answers = iter(["not json", {"items": [{"text": "x", "score": 7}]}, GOOD])
    fake = FakeTransport({Role.EXTRACT: lambda r: next(answers)})
    result = call(make_llm(fake, events))
    assert result.attempts == 3
    outcomes = [e.payload["outcome"] for e in events.all(kind=EventKind.LLM_CALL)]
    assert outcomes == ["invalid_output", "invalid_output", "ok"]


def test_invalid_output_gives_up_after_max_attempts(events: EventLog) -> None:
    fake = FakeTransport({Role.EXTRACT: "{}"})
    with pytest.raises(LLMOutputError):
        call(make_llm(fake, events, max_attempts=2))
    assert len(fake.requests) == 2


def test_transient_errors_retry_with_backoff(events: EventLog) -> None:
    answers = iter([TransientLLMError("529"), GOOD])
    sleeps: list[float] = []
    llm = LLM(
        FakeTransport({Role.EXTRACT: lambda r: next(answers)}),
        events,
        MODELS,
        timer=Ticker(),
        sleep=sleeps.append,
    )
    assert call(llm).attempts == 2
    assert sleeps == [1.0]


def test_transient_errors_give_up(events: EventLog) -> None:
    fake = FakeTransport({Role.EXTRACT: TransientLLMError("down")})
    with pytest.raises(TransientLLMError):
        call(make_llm(fake, events))


def test_refusal_is_not_retried(events: EventLog) -> None:
    fake = FakeTransport({Role.EXTRACT: LLMRefusal("no")})
    with pytest.raises(LLMRefusal):
        call(make_llm(fake, events))
    assert len(fake.requests) == 1
    assert events.all(kind=EventKind.LLM_CALL)[0].payload["outcome"] == "refusal"


def test_record_then_replay_without_network(tmp_path: Path, events: EventLog) -> None:
    path = tmp_path / "cassette.json"
    answers = iter([GOOD, {"items": [], "note": "second"}])
    recorder = RecordingTransport(
        FakeTransport({Role.EXTRACT: lambda r: next(answers)}), Cassette(path)
    )
    live = make_llm(recorder, events)
    first, second = call(live).value, call(live).value

    replay = make_llm(ReplayTransport(Cassette(path)), events)
    assert call(replay).value == first
    assert call(replay).value == second
    assert call(replay).value == second  # past the end: last recording repeats
    with pytest.raises(MissingRecording):
        call(replay, text="never recorded")


def test_request_key_is_stable_and_content_sensitive() -> None:
    def req(text: str) -> LLMRequest:
        return LLMRequest(Role.VOICE, "m", "s", (("user", text),), {}, 10, "low")

    assert req("a").key() == req("a").key()
    assert req("a").key() != req("b").key()


def test_build_transport_modes(tmp_path: Path) -> None:
    assert isinstance(build_transport("live"), AnthropicTransport)
    assert isinstance(build_transport("replay", tmp_path / "c.json"), ReplayTransport)
    assert isinstance(build_transport("record", tmp_path / "c.json"), RecordingTransport)
    with pytest.raises(ValueError):
        build_transport("replay")
    with pytest.raises(ValueError):
        build_transport("bogus", tmp_path / "c.json")


# --------------------------------------------------- AnthropicTransport with a fake SDK client


class FakeMessages:
    def __init__(self, response: Any) -> None:
        self.response = response
        self.kwargs: dict[str, Any] = {}

    def create(self, **kwargs: Any) -> Any:
        self.kwargs = kwargs
        return self.response


def sdk_response(stop_reason: str = "end_turn", text: str = '{"items": []}') -> Any:
    return SimpleNamespace(
        stop_reason=stop_reason,
        stop_details=None,
        model="claude-haiku-5-5",
        content=[SimpleNamespace(type="thinking"), SimpleNamespace(type="text", text=text)],
        usage=SimpleNamespace(input_tokens=11, output_tokens=7),
    )


def fake_client(response: Any) -> Any:
    return SimpleNamespace(
        messages=FakeMessages(response), beta=SimpleNamespace(messages=FakeMessages(response))
    )


def request(model: str) -> LLMRequest:
    return LLMRequest(Role.VOICE, model, "sys", (("user", "hi"),), strict_schema(Out), 4000, "low")


def test_anthropic_transport_builds_structured_output_request() -> None:
    client = fake_client(sdk_response())
    response = AnthropicTransport(client).send(request("claude-haiku-5-5"))
    sent = client.messages.kwargs
    assert sent["model"] == "claude-haiku-5-5"
    assert sent["output_config"]["effort"] == "low"
    assert sent["output_config"]["format"]["type"] == "json_schema"
    assert sent["messages"] == [{"role": "user", "content": "hi"}]
    assert "temperature" not in sent and "thinking" not in sent
    assert response.text == '{"items": []}'
    assert (response.input_tokens, response.output_tokens) == (11, 7)


def test_anthropic_transport_uses_refusal_fallback_for_sonnet() -> None:
    client = fake_client(sdk_response())
    AnthropicTransport(client).send(request("claude-sonnet-5-5"))
    sent = client.beta.messages.kwargs
    assert sent["fallbacks"] == "default"
    assert sent["betas"] == ["server-side-fallback-2026-07-01"]
    assert client.messages.kwargs == {}


def test_anthropic_transport_raises_on_refusal() -> None:
    with pytest.raises(LLMRefusal):
        AnthropicTransport(fake_client(sdk_response("refusal"))).send(request("claude-haiku-5-5"))
