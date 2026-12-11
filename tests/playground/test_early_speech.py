"""Early speech: the first part's audio is made while the verifier checks the draft, and is only
ever handed out for the reply that passed verification. A fake synthesiser and fake models."""

from __future__ import annotations

import json
import shutil
import subprocess
import threading
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from gi_engine.llm import FakeTransport, LLMRequest, Role
from gi_engine.playground import config
from gi_engine.playground.app import create_app
from gi_engine.playground.early_speech import EarlySpeech, parts

from ..sim.conftest import FakeFactory, verify
from .test_tts import FakeSynth

T0 = datetime(2026, 3, 2, 16, 0, tzinfo=UTC)
VOICE = config.TTS_VOICES["en"][0]["id"]
LIPSYNC_JS = (
    Path(__file__).resolve().parents[2]
    / "gi_engine"
    / "playground"
    / "static"
    / "companion"
    / "lipsync.js"
)
SAMPLES = [
    "Plants need water.",
    "Oh! Plants need water. Why?",
    "Je crois que les plantes ont besoin d'eau… Pourquoi ?",
    "You said: «plants need water». And light!",
    "Hmm. Ok. I remember that plants need water to grow",
    "",
]


def test_parts_split_like_the_page() -> None:
    assert parts("Oh! Plants need water. Why?") == ["Oh! Plants need water.", "Why?"]
    assert parts("") == []


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_parts_agree_with_lipsync_js() -> None:
    script = (
        "const { sentences } = await import(process.argv[1]);"
        "console.log(JSON.stringify(JSON.parse(process.argv[2]).map((t) => sentences(t))));"
    )
    out = subprocess.run(
        ["node", "--input-type=module", "-e", script, LIPSYNC_JS.as_uri(), json.dumps(SAMPLES)],
        capture_output=True,
        text=True,
        check=True,
        encoding="utf-8",
    ).stdout
    assert json.loads(out) == [parts(s) for s in SAMPLES]


def test_early_audio_only_for_the_exact_verified_text() -> None:
    made: list[str] = []
    early = EarlySpeech(lambda text, lang, voice: made.append(text) or {"audio": text})
    early.start("Plants need music. Plants need water.", "en", VOICE)
    early.keep_only("Plants need water.", "en", VOICE)  # the first sentence was blocked
    assert early.pending() == []
    assert early.take("Plants need music.", "en", VOICE) is None
    early.start("Plants need water.", "en", VOICE)
    assert early.take("Plants need water.", "en", "other-voice") is None
    assert early.take("Plants need water.", "en", VOICE) == {"audio": "Plants need water."}
    assert early.take("Plants need water.", "en", VOICE) is None  # handed out once


def _client(tmp_path: Path, synth: FakeSynth, factory: FakeFactory) -> TestClient:
    app = create_app(
        data_dir=tmp_path,
        transport_factory=factory,
        retriever_kind="bm25",
        clock=lambda: T0,
        synth_factory=lambda: synth,
    )
    return TestClient(app, client=("127.0.0.1", 50000))


def _new(client: TestClient) -> None:
    r = client.post("/api/gi", json={"language": "en", "age_band": "9-11", "pack_id": None})
    assert r.status_code == 200, r.text


def test_reply_audio_is_made_during_verification_and_served_once(tmp_path: Path) -> None:
    synth, factory = FakeSynth(), FakeFactory()
    started = threading.Event()
    original = synth.chunks

    def chunks(*args, **kwargs):  # noqa: ANN002, ANN003, ANN202
        started.set()
        return original(*args, **kwargs)

    synth.chunks = chunks  # type: ignore[method-assign]
    client = _client(tmp_path, synth, factory)
    _new(client)
    entry = client.post(
        "/api/teach", json={"text": "plants need water", "speak_voice": VOICE}
    ).json()["entry"]
    first = parts(entry["gi"])[0]
    assert started.wait(5)
    assert [c[0] for c in synth.calls] == [first]
    r = client.post("/tts", json={"text": first, "lang": "en", "voice": VOICE})
    assert r.status_code == 200 and r.json()["audio"]
    assert len(synth.calls) == 1  # the early audio, not a second synthesis
    client.post("/tts", json={"text": first, "lang": "en", "voice": VOICE})
    assert len(synth.calls) == 2  # handed out once; a repeat is made fresh


def test_blocked_first_sentence_is_never_served(tmp_path: Path) -> None:
    synth = FakeSynth()

    def voice(req: LLMRequest) -> dict:
        items = json.loads(req.messages[0][1])["memory_items"]
        mem = items[0]["id"]
        return {
            "sentences": [
                {"text": "Plants need music.", "type": "claim", "memory_ids": [mem]},
                {"text": items[0]["memory"], "type": "claim", "memory_ids": [mem]},
            ]
        }

    def strict(req: LLMRequest) -> dict:
        out = verify(req)
        for v, s in zip(out["verdicts"], json.loads(req.messages[0][1])["sentences"], strict=True):
            if "music" in s["sentence"]:
                v["support"] = "outside"
        return out

    class Factory(FakeFactory):
        def __call__(self) -> FakeTransport:
            t = super().__call__()
            t.responders[Role.VOICE] = voice
            t.responders[Role.VERIFY] = strict
            return t

    client = _client(tmp_path, synth, Factory())
    _new(client)
    entry = client.post(
        "/api/teach", json={"text": "plants need water", "speak_voice": VOICE}
    ).json()["entry"]
    assert "music" not in entry["gi"]
    made_early = len(synth.calls)
    assert made_early >= 1 and synth.calls[0][0] == "Plants need music."
    r = client.post("/tts", json={"text": "Plants need music.", "lang": "en", "voice": VOICE})
    assert r.status_code == 200
    assert len(synth.calls) == made_early + 1  # made on request, never the early audio


def test_no_early_audio_without_a_voice_or_with_an_unknown_one(tmp_path: Path) -> None:
    synth = FakeSynth()
    client = _client(tmp_path, synth, FakeFactory())
    _new(client)
    client.post("/api/teach", json={"text": "plants need water"})
    client.post("/api/teach", json={"text": "plants need light", "speak_voice": "nope"})
    assert synth.calls == []
