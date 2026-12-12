"""Speech to text with whisper.cpp's whisper-server on our own server.

The audio is held in memory for one request to a loopback address and then dropped: it is
never written to disk, logged or sent anywhere else. Only the text comes back.
"""

from __future__ import annotations

import io
import json
import os
import time
import urllib.error
import urllib.request
import uuid
import wave
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from urllib.parse import urlsplit

from gi_engine.playground import config

Post = Callable[[str, bytes, str, float], bytes]  # url, body, content type, timeout -> body


class ListenError(RuntimeError):
    pass


@dataclass(frozen=True)
class Heard:
    text: str
    seconds: float  # length of the audio
    latency_ms: float


def server_url(env: Mapping[str, str] | None = None) -> str:
    """GI_STT_URL, or the default; refused unless it is a loopback address."""
    env = os.environ if env is None else env
    url = env.get(config.STT_URL_ENV) or config.STT_URL
    if urlsplit(url).hostname not in (*config.LOOPBACK, "localhost"):
        raise ListenError(f"{config.STT_URL_ENV} must be a loopback address: audio stays here")
    return url


def check_wav(audio: bytes) -> float:
    """Seconds of audio, if it is the 16 kHz mono 16-bit WAV the server reads."""
    try:
        with wave.open(io.BytesIO(audio)) as w:
            shape = (w.getframerate(), w.getnchannels(), w.getsampwidth())
            seconds = w.getnframes() / w.getframerate()
    except (wave.Error, EOFError) as e:
        raise ListenError(f"not a WAV file: {e}") from e
    if shape != (config.STT_SAMPLE_RATE, 1, 2):
        raise ListenError(f"need 16 kHz mono 16-bit WAV, got {shape}")
    if seconds > config.STT_MAX_SECONDS:
        raise ListenError(f"{seconds:.1f} s of audio is longer than {config.STT_MAX_SECONDS} s")
    return seconds


def multipart(fields: Mapping[str, str], audio: bytes) -> tuple[bytes, str]:
    boundary = uuid.uuid4().hex
    parts = [
        f'--{boundary}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode()
        for k, v in fields.items()
    ]
    parts.append(
        f'--{boundary}\r\nContent-Disposition: form-data; name="file"; filename="a.wav"\r\n'
        "Content-Type: audio/wav\r\n\r\n".encode()
        + audio
        + f"\r\n--{boundary}--\r\n".encode()
    )
    return b"".join(parts), f"multipart/form-data; boundary={boundary}"


def http_post(url: str, body: bytes, content_type: str, timeout_s: float) -> bytes:
    req = urllib.request.Request(url, data=body, headers={"Content-Type": content_type})
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as resp:
            return resp.read()
    except (urllib.error.URLError, TimeoutError, ConnectionError, OSError) as e:
        raise ListenError(f"our speech server is not answering: {e}") from e


def transcribe(
    audio: bytes,
    lang: str,
    *,
    url: str | None = None,
    post: Post = http_post,
    clock: Callable[[], float] = time.perf_counter,
) -> Heard:
    """The words in one utterance (lang: en or fr, never guessed)."""
    seconds = check_wav(audio)
    base = (url or server_url()).rstrip("/")
    body, content_type = multipart(
        {"language": lang, "response_format": "json", "temperature": "0"}, audio
    )
    t0 = clock()
    raw = post(base + "/inference", body, content_type, config.STT_TIMEOUT_S)
    latency_ms = (clock() - t0) * 1000
    try:
        text = json.loads(raw)["text"]
    except (ValueError, KeyError, TypeError) as e:
        raise ListenError(f"unexpected answer from the speech server: {raw[:200]!r}") from e
    return Heard(text=" ".join(text.split()), seconds=seconds, latency_ms=latency_ms)
