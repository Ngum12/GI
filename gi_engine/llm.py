"""The only place the engine talks to an LLM.

Every call names a role (extract, judge, voice, verify); the role picks the model from env
vars. Every attempt is logged as an llm_call event with role, model, input and output tokens
and latency. Outputs are JSON constrained by a schema built from a Pydantic model.

Transports:
- AnthropicTransport: live API calls (the only code that imports the SDK's client).
- RecordingTransport: wraps another transport and writes every exchange to a cassette file.
- ReplayTransport: answers from a cassette, never touching the network.
- ExtendTransport: replays a cassette; only requests of chosen roles that it lacks go live.
- FakeTransport: programmable responses for unit tests.
- LlamaCppTransport: a local llama.cpp server (phase 1B voice); never used unless chosen.
- RoutedTransport: sends chosen roles to another transport (local voice, API for the rest).
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import threading
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from functools import partial
from pathlib import Path
from typing import Any, Protocol

from pydantic import BaseModel, ValidationError

from gi_engine import config
from gi_engine.events import EventKind, EventLog
from gi_engine.fileio import atomic_write

JsonDict = dict[str, Any]


class Role(StrEnum):
    EXTRACT = "extract"
    JUDGE = "judge"
    VOICE = "voice"
    VERIFY = "verify"


class LLMError(RuntimeError):
    pass


class TransientLLMError(LLMError):
    """Network trouble, rate limits, server errors: worth another attempt."""


class LLMRefusal(LLMError):
    """The model declined. Callers handle it with their own fallback; nothing is retried on
    another model, so every result comes from a known model."""

    def __init__(self, role: str, model: str, category: str | None) -> None:
        self.role = role
        self.model = model
        self.category = category
        super().__init__(f"{model} refused the {role} call (category: {category})")


class LLMOutputError(LLMError):
    """The model's output never matched the schema within the allowed attempts."""


class MissingRecording(LLMError):
    pass


@dataclass(frozen=True)
class LLMRequest:
    role: Role
    model: str
    system: str
    messages: tuple[tuple[str, str], ...]  # (role, text) pairs
    schema: JsonDict
    max_tokens: int
    effort: str

    def canonical(self) -> JsonDict:
        return {
            "role": self.role.value,
            "model": self.model,
            "system": self.system,
            "messages": [list(m) for m in self.messages],
            "schema": self.schema,
            "max_tokens": self.max_tokens,
            "effort": self.effort,
        }

    def key(self) -> str:
        blob = json.dumps(self.canonical(), sort_keys=True, ensure_ascii=False)
        return hashlib.sha256(blob.encode()).hexdigest()[:24]


@dataclass(frozen=True)
class LLMResponse:
    text: str
    model: str
    input_tokens: int
    output_tokens: int
    stop_reason: str | None = None
    refusal_category: str | None = None
    # Prompt-cache tokens (Anthropic): not counted in input_tokens, priced on their own.
    cache_read_tokens: int = 0
    cache_write_tokens: int = 0
    # Diagnostics, not recorded: each HTTP attempt inside this call (the SDK retries on its own).
    http_attempts: tuple[JsonDict, ...] = field(default=(), compare=False)

    @property
    def refused(self) -> bool:
        return self.stop_reason == "refusal"

    def to_json(self) -> JsonDict:
        return {
            "text": self.text,
            "model": self.model,
            "input_tokens": self.input_tokens,
            "output_tokens": self.output_tokens,
            "stop_reason": self.stop_reason,
            "refusal_category": self.refusal_category,
            "cache_read_tokens": self.cache_read_tokens,
            "cache_write_tokens": self.cache_write_tokens,
        }

    @classmethod
    def from_json(cls, data: Mapping[str, Any]) -> LLMResponse:
        return cls(
            text=data["text"],
            model=data["model"],
            input_tokens=int(data["input_tokens"]),
            output_tokens=int(data["output_tokens"]),
            stop_reason=data.get("stop_reason"),
            refusal_category=data.get("refusal_category"),
            cache_read_tokens=int(data.get("cache_read_tokens", 0)),
            cache_write_tokens=int(data.get("cache_write_tokens", 0)),
        )


class Transport(Protocol):
    def send(self, request: LLMRequest) -> LLMResponse: ...


# ---------------------------------------------------------------------------- schema


_UNSUPPORTED_SCHEMA_KEYS = frozenset(
    {
        "title",
        "default",
        "minimum",
        "maximum",
        "exclusiveMinimum",
        "exclusiveMaximum",
        "multipleOf",
        "minLength",
        "maxLength",
        "minItems",
        "maxItems",
        "uniqueItems",
        "pattern",
    }
)


def strict_schema(model: type[BaseModel]) -> JsonDict:
    """JSON schema for structured outputs: every object closed, unsupported constraints
    removed (they are still enforced client-side by Pydantic validation)."""

    def clean(node: Any) -> Any:
        if isinstance(node, dict):
            out = {k: clean(v) for k, v in node.items() if k not in _UNSUPPORTED_SCHEMA_KEYS}
            if out.get("type") == "object" or "properties" in out:
                out["additionalProperties"] = False
            return out
        if isinstance(node, list):
            return [clean(v) for v in node]
        return node

    return clean(model.model_json_schema())


# ---------------------------------------------------------------------------- transports


class AnthropicTransport:
    """One client (one kept-alive connection pool) per transport; share the transport. Each
    response carries its HTTP attempts: status, time to the response, request id."""

    def __init__(self, client: Any | None = None) -> None:
        self._client = client
        self._local = threading.local()

    def _get_client(self) -> Any:
        if self._client is None:
            import anthropic
            import httpx

            limits = httpx.Limits(
                max_connections=100,
                max_keepalive_connections=20,
                keepalive_expiry=config.LLM_KEEPALIVE_SECONDS,
            )
            http = anthropic.DefaultHttpxClient(
                limits=limits,
                event_hooks={"request": [self._on_request], "response": [self._on_response]},
            )
            self._client = anthropic.Anthropic(
                max_retries=config.LLM_SDK_MAX_RETRIES,
                timeout=config.LLM_TIMEOUT_SECONDS,
                http_client=http,
            )
        return self._client

    def warm(self) -> None:
        """Loads the SDK and builds the client now, sending nothing: the first turn's call
        then starts at once (the lazy load took about 12 s inside it while the server warmed
        Kokoro, 2026-12-12)."""
        self._get_client()

    def _on_request(self, request: Any) -> None:
        self._local.sent = time.perf_counter()

    def _on_response(self, response: Any) -> None:
        attempts = getattr(self._local, "attempts", None)
        if attempts is None:
            return
        sent = getattr(self._local, "sent", None)
        attempts.append(
            {
                "status": response.status_code,
                "ms": round((time.perf_counter() - sent) * 1000.0, 1) if sent else None,
                "request_id": response.headers.get("request-id"),
            }
        )

    def send(self, request: LLMRequest) -> LLMResponse:
        import anthropic

        client = self._get_client()
        kwargs: JsonDict = {
            "model": request.model,
            "max_tokens": request.max_tokens,
            "system": _system_blocks(request.system),
            "messages": [{"role": r, "content": t} for r, t in request.messages],
            "output_config": {
                "effort": request.effort,
                "format": {"type": "json_schema", "schema": request.schema},
            },
        }
        self._local.attempts = []
        try:
            # No server-side refusal fallback: a refusal comes back as a refusal, so every
            # result is from the model we asked for and runs stay reproducible.
            response = client.messages.create(**kwargs)
        except (anthropic.APIConnectionError, anthropic.RateLimitError) as e:
            raise TransientLLMError(str(e)) from e
        except anthropic.APIStatusError as e:
            if e.status_code >= 500:
                raise TransientLLMError(str(e)) from e
            raise

        category = None
        if response.stop_reason == "refusal":
            details = getattr(response, "stop_details", None)
            category = getattr(details, "category", None) if details else None
        text = next((b.text for b in response.content if b.type == "text"), "")
        usage = response.usage
        return LLMResponse(
            text=text,
            model=response.model,
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
            stop_reason=response.stop_reason,
            refusal_category=category,
            cache_read_tokens=getattr(usage, "cache_read_input_tokens", None) or 0,
            cache_write_tokens=getattr(usage, "cache_creation_input_tokens", None) or 0,
            http_attempts=tuple(self._local.attempts),
        )


def _system_blocks(system: str) -> str | list[JsonDict]:
    """The system prompt, marked for the prompt cache (config.LLM_PROMPT_CACHE)."""
    if not config.LLM_PROMPT_CACHE:
        return system
    return [{"type": "text", "text": system, "cache_control": {"type": "ephemeral"}}]


class Cassette:
    """Recorded exchanges keyed by request. Repeated identical requests replay in order."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)
        self.entries: dict[str, JsonDict] = {}
        if self.path.exists():
            self.entries = json.loads(self.path.read_text(encoding="utf-8"))["entries"]

    def add(self, request: LLMRequest, response: LLMResponse) -> None:
        entry = self.entries.setdefault(
            request.key(), {"request": request.canonical(), "responses": []}
        )
        entry["responses"].append(response.to_json())

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {"version": 1, "entries": self.entries}
        atomic_write(self.path, json.dumps(payload, ensure_ascii=False, indent=1).encode("utf-8"))

    def responses(self, request: LLMRequest) -> list[JsonDict]:
        return self.entries.get(request.key(), {}).get("responses", [])


class RecordingTransport:
    def __init__(self, inner: Transport, cassette: Cassette) -> None:
        self._inner = inner
        self.cassette = cassette

    def send(self, request: LLMRequest) -> LLMResponse:
        response = self._inner.send(request)
        self.cassette.add(request, response)
        self.cassette.save()
        return response


class ReplayTransport:
    def __init__(self, cassette: Cassette) -> None:
        self.cassette = cassette
        self._served: dict[str, int] = {}

    def send(self, request: LLMRequest) -> LLMResponse:
        recorded = self.cassette.responses(request)
        if not recorded:
            raise MissingRecording(
                f"no recording for {request.role} request {request.key()} in {self.cassette.path}"
            )
        n = self._served.get(request.key(), 0)
        self._served[request.key()] = n + 1
        return LLMResponse.from_json(recorded[min(n, len(recorded) - 1)])


class ExtendTransport:
    """Replays a cassette; a request it lacks goes to the inner transport and is appended,
    but only for the given roles. Used to re-run a changed system-side judge on recorded GI
    behaviour: a missing GI-side request still raises MissingRecording, proving the GI's
    calls were all replayed."""

    def __init__(self, inner: Transport, cassette: Cassette, live_roles: frozenset[Role]) -> None:
        self._replay = ReplayTransport(cassette)
        self._record = RecordingTransport(inner, cassette)
        self._live_roles = live_roles
        self.live_calls = 0

    def send(self, request: LLMRequest) -> LLMResponse:
        if self._replay.cassette.responses(request) or request.role not in self._live_roles:
            return self._replay.send(request)
        self.live_calls += 1
        return self._record.send(request)


Responder = Callable[[LLMRequest], JsonDict | str | Exception | LLMResponse]


def refusal(category: str | None = None) -> LLMResponse:
    """A canned refusal for FakeTransport responders."""
    return LLMResponse("", "", 0, 0, stop_reason="refusal", refusal_category=category)


@dataclass
class FakeTransport:
    """Answers each role with a function of the request (or a fixed JSON value)."""

    responders: dict[Role, Responder | JsonDict] = field(default_factory=dict)
    requests: list[LLMRequest] = field(default_factory=list)
    tokens: tuple[int, int] = (100, 20)

    def send(self, request: LLMRequest) -> LLMResponse:
        self.requests.append(request)
        responder = self.responders.get(request.role)
        if responder is None:
            raise LLMError(f"FakeTransport has no responder for role {request.role}")
        result = responder(request) if callable(responder) else responder
        if isinstance(result, Exception):
            raise result
        if isinstance(result, LLMResponse):
            return LLMResponse(
                text=result.text,
                model=request.model,
                input_tokens=self.tokens[0],
                output_tokens=self.tokens[1],
                stop_reason=result.stop_reason,
                refusal_category=result.refusal_category,
            )
        text = result if isinstance(result, str) else json.dumps(result, ensure_ascii=False)
        return LLMResponse(
            text=text,
            model=request.model,
            input_tokens=self.tokens[0],
            output_tokens=self.tokens[1],
            stop_reason="end_turn",
        )


PostJson = Callable[[str, JsonDict, float], JsonDict]
_THINK_RE = re.compile(r"<think>.*?</think>\s*", re.DOTALL)


def _post_json(url: str, body: JsonDict, timeout_s: float) -> JsonDict:
    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout_s) as resp:
        return json.loads(resp.read())


class LlamaCppTransport:
    """A local llama.cpp server through its OpenAI-compatible chat endpoint. A request with a
    schema gets schema-constrained JSON; a request without one (LLM.text) gets plain text.
    Thinking is switched off for chat templates that support it (Qwen3)."""

    def __init__(
        self,
        base_url: str,
        *,
        timeout_s: float = config.LOCAL_LLM_TIMEOUT_SECONDS,
        sampling: Mapping[str, Any] | None = None,
        post: PostJson | None = None,
    ) -> None:
        self._url = base_url.rstrip("/") + "/v1/chat/completions"
        self._timeout = timeout_s
        self._sampling = dict(config.LOCAL_LLM_SAMPLING if sampling is None else sampling)
        self._post = post or _post_json

    def send(self, request: LLMRequest) -> LLMResponse:
        body: JsonDict = {
            "model": request.model,
            "messages": [{"role": "system", "content": request.system}]
            + [{"role": r, "content": t} for r, t in request.messages],
            "max_tokens": request.max_tokens,
            "chat_template_kwargs": {"enable_thinking": False},
            **self._sampling,
        }
        if request.schema:
            body["response_format"] = {
                "type": "json_schema",
                "json_schema": {"name": "output", "schema": request.schema},
            }
        try:
            data = self._post(self._url, body, self._timeout)
        except urllib.error.HTTPError as e:
            detail = e.read().decode("utf-8", errors="replace")[:500] if e.fp else ""
            if e.code >= 500:
                raise TransientLLMError(f"llama.cpp server {e.code}: {detail}") from e
            raise LLMError(f"llama.cpp server rejected the request ({e.code}): {detail}") from e
        except (urllib.error.URLError, TimeoutError, ConnectionError) as e:
            raise TransientLLMError(f"llama.cpp server: {e}") from e
        choice = data["choices"][0]
        text = _THINK_RE.sub("", choice["message"].get("content") or "").strip()
        usage = data.get("usage", {})
        return LLMResponse(
            text=text,
            model=request.model,
            input_tokens=int(usage.get("prompt_tokens", 0)),
            output_tokens=int(usage.get("completion_tokens", 0)),
            stop_reason=choice.get("finish_reason"),
        )


@dataclass
class RoutedTransport:
    """Sends requests of the routed roles to their own transport, the rest to the default."""

    default: Transport
    routes: Mapping[Role, Transport]

    def send(self, request: LLMRequest) -> LLMResponse:
        return self.routes.get(request.role, self.default).send(request)


def with_local_voice(inner: Transport, env: Mapping[str, str] | None = None) -> Transport:
    """The voice role goes to the llama.cpp server named by GI_LOCAL_LLM_URL; all else to inner."""
    env = os.environ if env is None else env
    url = env.get(config.LOCAL_LLM_URL_ENV, config.LOCAL_LLM_DEFAULT_URL)
    return RoutedTransport(inner, {Role.VOICE: LlamaCppTransport(url)})


# ---------------------------------------------------------------------------- wrapper


@dataclass(frozen=True)
class LLMResult[T: BaseModel]:
    value: T
    response: LLMResponse
    latency_ms: float
    attempts: int


@dataclass(frozen=True)
class LLMTextResult:
    text: str
    response: LLMResponse
    latency_ms: float
    attempts: int


def models_from_env(env: Mapping[str, str] | None = None) -> dict[Role, str]:
    env = os.environ if env is None else env
    return {
        Role(role): env.get(var, default) for role, (var, default) in config.LLM_MODEL_ENV.items()
    }


class LLM:
    def __init__(
        self,
        transport: Transport,
        events: EventLog,
        models: Mapping[Role, str] | None = None,
        *,
        timer: Callable[[], float] = time.perf_counter,
        sleep: Callable[[float], None] = time.sleep,
        max_attempts: int = config.LLM_MAX_ATTEMPTS,
    ) -> None:
        self.transport = transport
        self.models = dict(models) if models is not None else models_from_env()
        self._events = events
        self._timer = timer
        self._sleep = sleep
        self._max_attempts = max_attempts

    def call[T: BaseModel](
        self,
        role: Role,
        *,
        system: str,
        messages: list[tuple[str, str]],
        output: type[T],
        agent_id: str | None = None,
        session_id: str | None = None,
    ) -> LLMResult[T]:
        request = LLMRequest(
            role=role,
            model=self.models[role],
            system=system,
            messages=tuple(messages),
            schema=strict_schema(output),
            max_tokens=config.LLM_MAX_TOKENS[role.value],
            effort=config.LLM_EFFORT[role.value],
        )
        log = partial(self._log, request, agent_id=agent_id, session_id=session_id)
        last_error: Exception | None = None
        for attempt in range(1, self._max_attempts + 1):
            start = self._timer()
            response: LLMResponse | None = None
            try:
                response = self.transport.send(request)
                if response.refused:
                    log(response, start, attempt, "refusal", None)
                    self._events.append(
                        EventKind.LLM_REFUSAL,
                        {
                            "role": role.value,
                            "model": response.model,
                            "category": response.refusal_category,
                            "request_key": request.key(),
                        },
                        agent_id=agent_id,
                        session_id=session_id,
                    )
                    raise LLMRefusal(role.value, response.model, response.refusal_category)
                value = output.model_validate_json(response.text)
            except TransientLLMError as e:
                last_error = e
                log(None, start, attempt, "transient_error", str(e))
                self._sleep(config.LLM_BACKOFF_SECONDS * 2 ** (attempt - 1))
                continue
            except ValidationError as e:
                last_error = e
                log(response, start, attempt, "invalid_output", str(e))
                continue
            latency = log(response, start, attempt, "ok", None)
            return LLMResult(value=value, response=response, latency_ms=latency, attempts=attempt)

        if isinstance(last_error, TransientLLMError):
            raise last_error
        raise LLMOutputError(
            f"{role} output failed validation after {self._max_attempts} attempts: {last_error}"
        )

    def text(
        self,
        role: Role,
        *,
        system: str,
        messages: list[tuple[str, str]],
        max_tokens: int | None = None,
        model: str | None = None,
        agent_id: str | None = None,
        session_id: str | None = None,
    ) -> LLMTextResult:
        """Plain-text call (no schema), logged like every other call. Used by the local voice,
        whose output is aligned to memory items after generation."""
        request = LLMRequest(
            role=role,
            model=model or self.models[role],
            system=system,
            messages=tuple(messages),
            schema={},
            max_tokens=max_tokens or config.LLM_MAX_TOKENS[role.value],
            effort=config.LLM_EFFORT[role.value],
        )
        log = partial(self._log, request, agent_id=agent_id, session_id=session_id)
        last_error: TransientLLMError | None = None
        for attempt in range(1, self._max_attempts + 1):
            start = self._timer()
            try:
                response = self.transport.send(request)
            except TransientLLMError as e:
                last_error = e
                log(None, start, attempt, "transient_error", str(e))
                self._sleep(config.LLM_BACKOFF_SECONDS * 2 ** (attempt - 1))
                continue
            latency = log(response, start, attempt, "ok", None)
            return LLMTextResult(response.text, response, latency, attempt)
        assert last_error is not None
        raise last_error

    def _log(
        self,
        request: LLMRequest,
        response: LLMResponse | None,
        start: float,
        attempt: int,
        outcome: str,
        error: str | None,
        *,
        agent_id: str | None,
        session_id: str | None,
    ) -> float:
        latency_ms = (self._timer() - start) * 1000.0
        self._events.append(
            EventKind.LLM_CALL,
            {
                "role": request.role.value,
                "model": response.model if response else request.model,
                "input_tokens": response.input_tokens if response else 0,
                "output_tokens": response.output_tokens if response else 0,
                "cache_read_tokens": response.cache_read_tokens if response else 0,
                "cache_write_tokens": response.cache_write_tokens if response else 0,
                "http_attempts": list(response.http_attempts) if response else [],
                "latency_ms": round(latency_ms, 3),
                "attempt": attempt,
                "outcome": outcome,
                "error": error,
                "request_key": request.key(),
                "output": response.text if response else None,
                "refusal_category": response.refusal_category if response else None,
            },
            agent_id=agent_id,
            session_id=session_id,
        )
        return latency_ms


def build_transport(
    mode: str | None = None,
    cassette_path: str | Path | None = None,
    voice_backend: str | None = None,
) -> Transport:
    """live | record | replay, from the argument or the GI_LLM_MODE env var (default live).
    voice_backend "local" sends the voice role to the llama.cpp server (live and record)."""
    mode = (mode or os.environ.get(config.LLM_MODE_ENV) or "live").lower()
    api: Transport = AnthropicTransport()
    if voice_backend == "local":
        api = with_local_voice(api)
    if mode == "live":
        return api
    if cassette_path is None:
        raise ValueError(f"LLM mode {mode!r} needs a cassette path")
    if mode == "record":
        return RecordingTransport(api, Cassette(cassette_path))
    if mode == "replay":
        return ReplayTransport(Cassette(cassette_path))
    raise ValueError(f"unknown LLM mode {mode!r}")
