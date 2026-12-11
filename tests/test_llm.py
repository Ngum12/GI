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
    LLMResponse,
    MissingRecording,
    RecordingTransport,
    ReplayTransport,
    Role,
    TransientLLMError,
    build_transport,
    models_from_env,
    refusal,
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


def test_refusal_is_logged_with_model_and_raised_without_retry(events: EventLog) -> None:
    fake = FakeTransport({Role.EXTRACT: refusal("general_harms")}, tokens=(50, 3))
    with pytest.raises(LLMRefusal) as info:
        call(make_llm(fake, events))
    assert (info.value.model, info.value.role, info.value.category) == (
        "claude-sonnet-5-5",
        "extract",
        "general_harms",
    )
    assert len(fake.requests) == 1
    (call_event,) = events.all(kind=EventKind.LLM_CALL)
    assert call_event.payload["outcome"] == "refusal"
    assert call_event.payload["input_tokens"] == 50  # refusals are billed: tokens still logged
    (refusal_event,) = events.all(kind=EventKind.LLM_REFUSAL)
    assert refusal_event.payload["model"] == "claude-sonnet-5-5"
    assert refusal_event.payload["category"] == "general_harms"
    assert refusal_event.agent_id == "gi_1"


def test_refusals_are_recorded_and_replayed(tmp_path: Path, events: EventLog) -> None:
    path = tmp_path / "cassette.json"
    recorder = RecordingTransport(FakeTransport({Role.EXTRACT: refusal("cyber")}), Cassette(path))
    with pytest.raises(LLMRefusal):
        call(make_llm(recorder, events))
    with pytest.raises(LLMRefusal) as info:
        call(make_llm(ReplayTransport(Cassette(path)), events))
    assert info.value.category == "cyber"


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


@pytest.mark.parametrize("model", ["claude-sonnet-5-5", "claude-haiku-5-5"])
def test_anthropic_transport_never_uses_a_refusal_fallback(model: str) -> None:
    client = fake_client(sdk_response())
    AnthropicTransport(client).send(request(model))
    sent = client.messages.kwargs
    assert "fallbacks" not in sent and "betas" not in sent
    assert client.beta.messages.kwargs == {}


def test_anthropic_transport_returns_refusals_with_category() -> None:
    response_obj = sdk_response("refusal", text="")
    response_obj.stop_details = SimpleNamespace(category="bio", explanation="x")
    response = AnthropicTransport(fake_client(response_obj)).send(request("claude-haiku-5-5"))
    assert response.refused and response.refusal_category == "bio"
    assert response.model == "claude-haiku-5-5"


def test_anthropic_transport_caches_the_system_prompt() -> None:
    obj = sdk_response()
    obj.usage = SimpleNamespace(
        input_tokens=40, output_tokens=7, cache_read_input_tokens=900, cache_creation_input_tokens=0
    )
    client = fake_client(obj)
    response = AnthropicTransport(client).send(request("claude-sonnet-5-5"))
    assert client.messages.kwargs["system"] == [
        {"type": "text", "text": "sys", "cache_control": {"type": "ephemeral"}}
    ]
    assert (response.cache_read_tokens, response.cache_write_tokens) == (900, 0)
    assert LLMResponse.from_json(response.to_json()) == response


def test_cache_off_sends_plain_system(monkeypatch: pytest.MonkeyPatch) -> None:
    from gi_engine import config

    monkeypatch.setattr(config, "LLM_PROMPT_CACHE", False)
    client = fake_client(sdk_response())
    AnthropicTransport(client).send(request("claude-haiku-5-5"))
    assert client.messages.kwargs["system"] == "sys"


def test_recordings_without_cache_fields_still_load() -> None:
    old = {"text": "x", "model": "m", "input_tokens": 1, "output_tokens": 2}
    r = LLMResponse.from_json(old)
    assert (r.cache_read_tokens, r.cache_write_tokens) == (0, 0)


def test_cached_tokens_are_priced_on_their_own(tmp_path: Path) -> None:
    from gi_engine.events import Event
    from gi_engine.sim.metrics import call_cost, load_prices

    path = tmp_path / "prices.yaml"
    path.write_text(
        "usd_per_million_tokens:\n"
        "  a: {input: 2.0, output: 10.0, cache_read: 0.1, cache_write: 2.5}\n"
        "  b: {input: 1.0, output: 1.0}\n",
        encoding="utf-8",
    )
    prices = load_prices(path)
    payload = {"input_tokens": 1000, "output_tokens": 100, "cache_read_tokens": 10_000}

    def event(model: str, **extra: int) -> Event:
        return Event.model_validate(
            {
                "id": "e",
                "kind": "llm_call",
                "ts": "2026-01-01T00:00:00+00:00",
                "payload": {**payload, "model": model, **extra},
            }
        )

    assert call_cost(event("a"), prices) == pytest.approx((2000 + 1000 + 1000) / 1e6)
    assert call_cost(event("a", cache_write_tokens=1000), prices) == pytest.approx(6500 / 1e6)
    assert call_cost(event("b"), prices) == pytest.approx((1000 + 100 + 10_000) / 1e6)


def test_anthropic_transport_reports_each_http_attempt() -> None:
    transport = AnthropicTransport(fake_client(sdk_response()))

    class Fake:
        def create(self, **kwargs: Any) -> Any:
            for status in (529, 200):  # what the SDK's own retry looks like from the hooks
                transport._on_request(None)
                transport._on_response(
                    SimpleNamespace(status_code=status, headers={"request-id": f"req_{status}"})
                )
            return sdk_response()

    transport._client = SimpleNamespace(messages=Fake())
    response = transport.send(request("claude-sonnet-5-5"))
    assert [a["status"] for a in response.http_attempts] == [529, 200]
    assert response.http_attempts[1]["request_id"] == "req_200"
    assert LLMResponse.from_json(response.to_json()) == response  # not recorded


def test_real_client_keeps_connections_alive(monkeypatch: pytest.MonkeyPatch) -> None:
    from gi_engine import config

    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-ant-test-not-a-real-key")
    client = AnthropicTransport()._get_client()
    pool = client._client._transport._pool
    assert pool._keepalive_expiry == config.LLM_KEEPALIVE_SECONDS
