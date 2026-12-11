from __future__ import annotations

import pytest

from gi_engine.playground import config, voices


@pytest.fixture(autouse=True)
def no_voice_server(monkeypatch: pytest.MonkeyPatch) -> None:
    """Playground tests never reach a real voice server. Tests of the pipeline itself run with
    the Anthropic voice (fake transport); tests/playground/test_voices.py covers ours."""
    monkeypatch.setattr(voices, "health_check", lambda url, timeout_s=0.0: False)
    monkeypatch.setenv(config.VOICE_ENV, "anthropic")
