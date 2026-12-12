"""The child app with fake models, for the end-to-end tests: nothing leaves the machine.

usage: python -m tests.childapp.e2e.serve PORT DATA_DIR

Adds one test-only route, POST /__e2e/days?n=N, that moves the server's clock N days on (for
"coming back"). The real app has no such route.
"""

from __future__ import annotations

import os
import sys
from datetime import UTC, datetime, timedelta
from pathlib import Path

import uvicorn

from gi_engine.playground import config, listen, voices
from gi_engine.playground.app import create_app

from ...playground.test_tts import FakeSynth
from ...sim.conftest import FakeFactory

T0 = datetime(2026, 12, 14, 15, 0, tzinfo=UTC)
HEARD = "the sun is a star"  # what the fake speech to text hears (Chrome's fake microphone)


class Clock:
    def __init__(self) -> None:
        self.now = T0

    def __call__(self) -> datetime:
        return self.now


def main(port: int, data_dir: Path) -> None:
    os.environ[config.VOICE_ENV] = "anthropic"
    voices.health_check = lambda url, timeout_s=0.0: False  # type: ignore[assignment]
    clock = Clock()
    app = create_app(
        data_dir=data_dir,
        transport_factory=FakeFactory(),
        retriever_kind="bm25",
        clock=clock,
        synth_factory=FakeSynth,
        transcribe=lambda audio, lang: listen.Heard(HEARD, len(audio) / 32_000, 5.0),
    )

    @app.post("/__e2e/days")
    def days(n: int) -> dict:
        clock.now += timedelta(days=n)
        return {"now": clock.now.isoformat()}

    uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")


if __name__ == "__main__":
    main(int(sys.argv[1]), Path(sys.argv[2]))
