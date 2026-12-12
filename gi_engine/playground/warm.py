"""Start-up warm-ups, so the child's first turn is as quick as the rest: the API client is
built (nothing sent), and our voice model answers one hidden request. Neither is a GI's turn:
nothing goes to a GI's log, and the console shows what each took."""

from __future__ import annotations

import time
from collections.abc import Callable

from gi_engine import config as engine_config
from gi_engine.llm import LLMError, LLMRequest, Role, Transport
from gi_engine.locales import Locales
from gi_engine.memory.models import Language
from gi_engine.playground import config
from gi_engine.voice.models import Mode, VoiceRequest
from gi_engine.voice.runtime_prompt import RuntimePrompt


def warm_api(transport: Transport) -> str:
    warm = getattr(transport, "warm", None)
    if warm is None:
        return "nothing to warm"
    started = time.perf_counter()
    try:
        warm()
    except Exception as e:  # noqa: BLE001  the first turn builds it instead
        return f"not ready ({type(e).__name__})"
    return f"ready in {time.perf_counter() - started:.1f} s"


def warm_voice(transport: Transport, up: Callable[[], bool], locales: Locales) -> str:
    """One request to our voice model's server, in the fine-tuned voice's own layout."""
    if not up():
        return "not answering, not warmed"
    runtime = RuntimePrompt(locales)
    req = VoiceRequest(
        agent_id=config.VOICE_WARM_UP_AGENT,
        mode=Mode.ANSWER_QUESTION,
        language=Language.EN,
        child_age=config.AGE_BANDS[config.DEFAULT_AGE_BAND],
        child_turn=config.VOICE_WARM_UP_TEXT,
    )
    request = LLMRequest(
        role=Role.VOICE,
        model=engine_config.LOCAL_VOICE_DEFAULT_MODEL,
        system=runtime.system,
        messages=(("user", runtime(req)),),
        schema={},
        max_tokens=engine_config.LOCAL_VOICE_MAX_TOKENS,
        effort=engine_config.LLM_EFFORT[Role.VOICE.value],
    )
    started = time.perf_counter()
    try:
        response = transport.send(request)
    except LLMError as e:
        return f"warm-up failed ({type(e).__name__})"
    took = time.perf_counter() - started
    return f"warmed in {took:.1f} s ({response.input_tokens} in, {response.output_tokens} out)"
