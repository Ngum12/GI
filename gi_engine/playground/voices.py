"""Which voice speaks in the playground: our own model (GI-voice-v1.3 in a local llama.cpp
server, the default) or the Anthropic baseline for comparison.

When our server is down, the turn says the not-taught line and the team panel shows "voice
offline". It never falls back to the Anthropic voice.
"""

from __future__ import annotations

import os
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping

from gi_engine import config as engine_config
from gi_engine.llm import LLMError, TransientLLMError
from gi_engine.playground import config
from gi_engine.voice import Draft, VoiceBackend, VoiceRequest

OFFLINE = "voice offline: our voice server is not answering"


def server_url(env: Mapping[str, str] | None = None) -> str:
    env = os.environ if env is None else env
    return env.get(engine_config.LOCAL_LLM_URL_ENV, engine_config.LOCAL_LLM_DEFAULT_URL)


def model_env(env: Mapping[str, str] | None = None) -> dict[str, str]:
    """The model name logged for our voice's calls: GI_LOCAL_VOICE_MODEL, else v1.3's file."""
    env = os.environ if env is None else env
    name = env.get(engine_config.LOCAL_VOICE_MODEL_ENV, config.LOCAL_VOICE_MODEL)
    return {engine_config.LOCAL_VOICE_MODEL_ENV: name}


def health_check(url: str, timeout_s: float = config.VOICE_HEALTH_TIMEOUT_S) -> bool:
    """llama-server answers GET /health with 200 once the model is loaded."""
    try:
        with urllib.request.urlopen(url.rstrip("/") + "/health", timeout=timeout_s) as resp:
            return resp.status == 200
    except (urllib.error.URLError, TimeoutError, ConnectionError, OSError):
        return False


class OfflineAware:
    """Our voice backend, asked first whether its server is up. Down: the turn fails fast
    (Voice then says the not-taught line) and `offline` is set for the team panel."""

    def __init__(self, inner: VoiceBackend, up: Callable[[], bool]) -> None:
        self._inner = inner
        self._up = up
        self.name = inner.name
        self.offline = False

    def generate(self, req: VoiceRequest, feedback: str | None = None) -> Draft:
        if not self._up():
            self.offline = True
            raise LLMError(OFFLINE)
        try:
            draft = self._inner.generate(req, feedback)
        except TransientLLMError:
            self.offline = True
            raise
        self.offline = False
        return draft


def default_voice(env: Mapping[str, str] | None = None) -> str:
    """The voice of a new GI: GI_PLAYGROUND_VOICE if set, else our own model."""
    env = os.environ if env is None else env
    name = env.get(config.VOICE_ENV, config.DEFAULT_VOICE).lower()
    if name not in config.VOICES:
        raise ValueError(f"{config.VOICE_ENV} must be one of {', '.join(config.VOICES)}")
    return name
