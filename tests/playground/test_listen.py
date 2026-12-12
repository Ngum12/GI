from __future__ import annotations

import io
import itertools
import json
import wave

import numpy as np
import pytest

from gi_engine.playground import config, listen


def wav(seconds: float = 1.0, rate: int = 16_000, channels: int = 1) -> bytes:
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(np.zeros(int(seconds * rate) * channels, "<i2").tobytes())
    return buf.getvalue()


class FakeServer:
    def __init__(self, answer: bytes = b'{"text":"  a half is  two equal parts\\n"}') -> None:
        self.answer = answer
        self.calls: list[tuple[str, bytes, str]] = []

    def __call__(self, url: str, body: bytes, content_type: str, timeout_s: float) -> bytes:
        self.calls.append((url, body, content_type))
        return self.answer


def ticks():  # noqa: ANN201
    t = itertools.count(0.0, 0.25)
    return lambda: next(t)


def test_transcribes_on_our_server_and_returns_only_text() -> None:
    server = FakeServer()
    heard = listen.transcribe(
        wav(2.0), "fr", url="http://127.0.0.1:8081", post=server, clock=ticks()
    )
    assert heard == listen.Heard(text="a half is two equal parts", seconds=2.0, latency_ms=250.0)
    url, body, content_type = server.calls[0]
    assert url == "http://127.0.0.1:8081/inference"
    assert content_type.startswith("multipart/form-data; boundary=")
    assert b'name="language"\r\n\r\nfr\r\n' in body  # the child's language, never guessed
    assert b'name="temperature"\r\n\r\n0\r\n' in body


@pytest.mark.parametrize(
    "url", ["http://10.0.0.5:8081", "https://api.example.com", "http://192.168.1.2:8081"]
)
def test_audio_never_goes_off_this_machine(url: str) -> None:
    with pytest.raises(listen.ListenError, match="loopback"):
        listen.server_url({config.STT_URL_ENV: url})
    assert listen.server_url({}) == config.STT_URL
    assert listen.server_url({config.STT_URL_ENV: "http://localhost:9000"})


@pytest.mark.parametrize(
    ("audio", "match"),
    [
        (b"not audio", "not a WAV"),
        (wav(rate=44_100), "16 kHz mono"),
        (wav(channels=2), "16 kHz mono"),
        (wav(seconds=config.STT_MAX_SECONDS + 1), "longer than"),
    ],
)
def test_refuses_audio_the_server_cannot_read(audio: bytes, match: str) -> None:
    server = FakeServer()
    with pytest.raises(listen.ListenError, match=match):
        listen.transcribe(audio, "en", url=config.STT_URL, post=server)
    assert server.calls == []


def test_a_strange_answer_is_an_error() -> None:
    with pytest.raises(listen.ListenError, match="unexpected"):
        listen.transcribe(wav(), "en", url=config.STT_URL, post=FakeServer(b"<html>"))
    with pytest.raises(listen.ListenError, match="unexpected"):
        listen.transcribe(wav(), "en", url=config.STT_URL, post=FakeServer(json.dumps({}).encode()))


def test_word_error_scoring_for_the_stt_check() -> None:
    from models.stt.eval.measure import edits, words

    assert words("Pip, les plantes ont besoin d’eau !") == [
        "pip",
        "les",
        "plantes",
        "ont",
        "besoin",
        "d",
        "eau",
    ]
    ref = words("plants need water and sun")
    assert edits(ref, ref) == 0
    assert edits(ref, words("plants needs water sun")) == 2  # one substitution, one deletion
    assert edits(ref, words("the plants need water and the sun")) == 2  # two insertions
