"""The llama.cpp voice backend (GI_VOICE_BACKEND=local). No network: the HTTP post is faked."""

from __future__ import annotations

import urllib.error
from typing import Any

import pytest

from gi_engine import config
from gi_engine.events import EventKind, EventLog
from gi_engine.llm import (
    LLM,
    AnthropicTransport,
    FakeTransport,
    LlamaCppTransport,
    LLMRequest,
    RecordingTransport,
    Role,
    RoutedTransport,
    TransientLLMError,
    build_transport,
    with_local_voice,
)
from gi_engine.locales import Locales
from gi_engine.voice import Mode, SentenceType, local_voice_backend
from gi_engine.voice.prompt import LOCAL_PERSONA

from .conftest import recalled, request

LIGHT = recalled("m_light", "Plants need light.")


class FakePost:
    def __init__(self, content: str = "Ooh! Plants need light.", fail: bool = False) -> None:
        self.content = content
        self.fail = fail
        self.calls: list[tuple[str, dict[str, Any]]] = []

    def __call__(self, url: str, body: dict[str, Any], timeout_s: float) -> dict[str, Any]:
        self.calls.append((url, body))
        if self.fail:
            raise urllib.error.URLError("connection refused")
        return {
            "choices": [{"message": {"content": self.content}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": 120, "completion_tokens": 9},
        }


def _request(schema: dict[str, Any]) -> LLMRequest:
    return LLMRequest(Role.VOICE, "qwen3-0.6b", "sys", (("user", "hi"),), schema, 64, "low")


def test_plain_text_request_has_no_schema_and_no_thinking() -> None:
    post = FakePost("<think>\n\n</think>\n\nOoh! Plants need light.")
    resp = LlamaCppTransport("http://h:1/", post=post).send(_request({}))
    url, body = post.calls[0]
    assert url == "http://h:1/v1/chat/completions"
    assert "response_format" not in body
    assert body["chat_template_kwargs"] == {"enable_thinking": False}
    assert body["messages"][0] == {"role": "system", "content": "sys"}
    assert {k: body[k] for k in config.LOCAL_LLM_SAMPLING} == config.LOCAL_LLM_SAMPLING
    assert resp.text == "Ooh! Plants need light."
    assert (resp.input_tokens, resp.output_tokens, resp.stop_reason) == (120, 9, "stop")


def test_schema_request_is_json_constrained() -> None:
    post = FakePost('{"sentences": []}')
    LlamaCppTransport("http://h:1", post=post).send(_request({"type": "object"}))
    assert post.calls[0][1]["response_format"]["json_schema"]["schema"] == {"type": "object"}


def test_server_down_is_transient() -> None:
    with pytest.raises(TransientLLMError):
        LlamaCppTransport("http://h:1", post=FakePost(fail=True)).send(_request({}))


def test_routing_sends_only_the_voice_role_local() -> None:
    api = FakeTransport({Role.VERIFY: {"ok": True}})
    post = FakePost()
    routed = RoutedTransport(api, {Role.VOICE: LlamaCppTransport("http://h:1", post=post)})
    routed.send(_request({}))
    routed.send(LLMRequest(Role.VERIFY, "claude-haiku-5-5", "s", (), {}, 10, "low"))
    assert len(post.calls) == 1 and [r.role for r in api.requests] == [Role.VERIFY]


def test_default_transport_is_unchanged() -> None:
    assert type(build_transport("live")) is AnthropicTransport
    rec = build_transport("record", "unused.json")
    assert isinstance(rec, RecordingTransport) and type(rec._inner) is AnthropicTransport
    local = build_transport("live", voice_backend="local")
    assert isinstance(local, RoutedTransport) and Role.VOICE in local.routes


def test_local_url_comes_from_env() -> None:
    routed = with_local_voice(FakeTransport(), {config.LOCAL_LLM_URL_ENV: "http://box:9"})
    assert routed.routes[Role.VOICE]._url == "http://box:9/v1/chat/completions"


def _local_llm(events: EventLog, post: FakePost) -> LLM:
    transport = RoutedTransport(
        FakeTransport(), {Role.VOICE: LlamaCppTransport("http://h:1", post=post)}
    )
    return LLM(transport, events, {r: "claude-haiku-5-5" for r in Role}, timer=lambda: 0.0)


def test_local_backend_aligns_and_logs_every_call(events: EventLog) -> None:
    post = FakePost("Ooh, you taught me! Plants need light.")
    env = {config.LOCAL_VOICE_MODEL_ENV: "qwen3-0.6b-q4"}
    backend = local_voice_backend(_local_llm(events, post), Locales(), env)
    draft = backend.generate(request("Do plants need light?", [LIGHT]))

    assert draft.backend == "local" and draft.model == "qwen3-0.6b-q4"
    claims = [s for s in draft.sentences if s.type == SentenceType.CLAIM]
    assert [c.memory_ids for c in claims] == [["m_light"]]
    body = post.calls[0][1]
    assert body["model"] == "qwen3-0.6b-q4"
    assert body["max_tokens"] == config.LOCAL_VOICE_MAX_TOKENS
    assert "Plants need light." in body["messages"][1]["content"]
    (event,) = events.all(kind=EventKind.LLM_CALL)
    assert event.agent_id == "gi_test" and event.session_id == "s1"
    assert event.payload["role"] == "voice" and event.payload["model"] == "qwen3-0.6b-q4"
    assert (event.payload["input_tokens"], event.payload["output_tokens"]) == (120, 9)


def test_local_system_prompt_is_fixed_and_follows_the_bible(events: EventLog) -> None:
    post = FakePost()
    backend = local_voice_backend(_local_llm(events, post), Locales(), {})
    backend.generate(request("Hi", [LIGHT], mode=Mode.CELEBRATE))
    backend.generate(request("Salut", [], language="fr", child_age=7))
    systems = {body["messages"][0]["content"] for _, body in post.calls}
    assert len(systems) == 1  # one cacheable prefix for every turn
    (system,) = systems
    assert "Keyoŋe" in system and Locales().text("fr", "not_taught") in system
    assert "At most one question" in system and "right or wrong" in system
    assert LOCAL_PERSONA.split("{")[0] in system


def test_rejected_request_is_not_retried_and_keeps_the_server_message() -> None:
    import io

    from gi_engine.llm import LLMError

    def post(url: str, body: dict[str, Any], timeout_s: float) -> dict[str, Any]:
        raise urllib.error.HTTPError(url, 400, "Bad Request", None, io.BytesIO(b"too long"))

    with pytest.raises(LLMError, match="too long") as e:
        LlamaCppTransport("http://h:1", post=post).send(_request({}))
    assert not isinstance(e.value, TransientLLMError)
