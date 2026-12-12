"""Pip's sound voice (/tts): viseme mapping, timings, pitch, the young-learner settings and the
route. A fake synthesiser stands in for Kokoro: no model, no network."""

from __future__ import annotations

import base64
import io
import wave
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from gi_engine.playground import config, tts
from gi_engine.playground.app import create_app
from gi_engine.playground.recent_audio import RecentAudio

from ..sim.conftest import FakeFactory

SR = tts.SAMPLE_RATE


class FakeSynth:
    """One chunk per sentence: 0.5 s of a 200 Hz tone, optionally with phoneme timings."""

    def __init__(self, timed: bool = True) -> None:
        self.timed = timed
        self.calls: list[tuple[str, str, str, float]] = []

    def chunks(self, text: str, lang: str, voice: str, speed: float) -> list[tts.Chunk]:
        self.calls.append((text, lang, voice, speed))
        t = np.arange(int(SR * 0.5)) / SR
        audio = (0.3 * np.sin(2 * np.pi * 200 * t)).astype(np.float32)
        phonemes = "pˈɑ mi"
        timed = [tts.Timed(p, i * 0.08) for i, p in enumerate(phonemes)] if self.timed else None
        return [tts.Chunk(audio, phonemes, timed) for _ in text.split(".") if _.strip()]


def _first(lang: str) -> dict:
    return config.TTS_VOICES[lang][0]


def _freq(audio: np.ndarray) -> float:
    crossings = np.count_nonzero(np.diff(np.signbit(audio)))
    return crossings / 2 / (len(audio) / SR)


def test_phoneme_visemes() -> None:
    assert tts.phoneme_viseme("p") == "MBP"
    assert tts.phoneme_viseme("ɑ") == "A"
    assert tts.phoneme_viseme("O") == "O"  # misaki's oʊ
    assert tts.phoneme_viseme("ʃ") == "E"
    assert tts.phoneme_viseme("t") == tts.CONSONANT
    assert tts.phoneme_viseme(" ") == tts.CLOSED
    assert tts.phoneme_viseme(",") == tts.CLOSED
    assert tts.phoneme_viseme("ˈ") is None
    assert tts.phoneme_viseme("̃") is None  # French nasal tilde: keeps the vowel


def test_spread_shares_the_chunk_evenly_and_skips_marks() -> None:
    out = tts.spread("ˈab", 1.0, 0.5)
    assert [(t.phoneme, t.start) for t in out] == [("a", 1.0), ("b", 1.25)]
    assert tts.spread("ˈ", 0.0, 1.0) == []


def test_viseme_track_merges_repeats_and_ends_closed() -> None:
    timed = [tts.Timed(p, s) for p, s in [("m", 0.1), ("b", 0.15), ("a", 0.2), ("ˈ", 0.25)]]
    track = tts.viseme_track(timed, 0.4)
    assert track == [
        {"time": 0, "viseme": "closed"},
        {"time": 100, "viseme": "MBP"},
        {"time": 200, "viseme": "A"},
        {"time": 400, "viseme": "closed"},
    ]


def test_resample_raises_pitch_and_shortens() -> None:
    t = np.arange(SR) / SR
    tone = np.sin(2 * np.pi * 200 * t).astype(np.float32)
    r = tts.pitch_ratio(3)
    out = tts.resample(tone, r)
    assert len(out) == int(SR / r)
    assert _freq(out) == pytest.approx(200 * r, rel=0.02)


def test_pitch_is_capped() -> None:
    assert tts.pitch_ratio(7) == tts.pitch_ratio(config.TTS_MAX_SEMITONES)


def test_young_learner_settings() -> None:
    assert set(config.TTS_VOICES) == {"en", "fr"}
    ids = []
    for lang, settings in config.TTS_VOICES.items():
        assert len(settings) == 4, lang
        for s in settings:
            assert 0 <= s["semitones"] <= config.TTS_MAX_SEMITONES
            assert 1.0 <= s["speed"] <= 1.1
            assert s["label"] and s["voice"]
            ids.append(s["id"])
        assert {s["semitones"] for s in settings} <= {0, 2, 3}
    assert len(ids) == len(set(ids))


def test_speak_keeps_length_and_scales_model_timings() -> None:
    synth = FakeSynth(timed=True)
    s = next(v for v in config.TTS_VOICES["en"] if v["semitones"] == 3)
    out = tts.speak(synth, "One. Two.", "en", s["id"])
    r = tts.pitch_ratio(3)
    assert synth.calls[0][3] == pytest.approx(s["speed"] / r)  # slower in, faster out
    assert out.timing == "model"
    chunk = int(SR * 0.5 / r) / SR
    assert out.duration == pytest.approx(2 * (chunk + config.TTS_CHUNK_GAP), abs=2e-3)
    # The first open vowel of the first chunk, at 0.08 s * 2 phonemes, scaled by 1 / r.
    a = next(e for e in out.track if e["viseme"] == "A")
    assert a["time"] == round(0.16 / r * 1000)
    assert out.track[-1]["viseme"] == "closed"
    with wave.open(io.BytesIO(out.wav)) as w:
        assert w.getframerate() == SR and w.getnchannels() == 1


def test_speak_spreads_when_the_model_gives_no_timings() -> None:
    out = tts.speak(FakeSynth(timed=False), "One.", "fr", _first("fr")["id"])
    assert out.timing == "spread"
    assert any(e["viseme"] == "MBP" for e in out.track)


def test_kokoro_durations_line_up_with_phonemes() -> None:
    f = config.TTS_FRAME_SECONDS
    timed = tts._durations("ab", np.array([2, 3, 4, 1]))
    assert [(t.phoneme, t.start) for t in timed] == [("a", 2 * f), ("b", 5 * f)]
    assert tts._durations("abc", np.array([2, 3, 4, 1])) is None
    assert tts._durations("ab", None) is None


@pytest.fixture
def make_client(tmp_path: Path):  # noqa: ANN201
    def make(host: str = "127.0.0.1", synth: object | None = None) -> TestClient:
        app = create_app(
            data_dir=tmp_path / "data",
            transport_factory=FakeFactory(),
            retriever_kind="bm25",
            synth_factory=lambda: synth or FakeSynth(),
        )
        return TestClient(app, client=(host, 50000))

    return make


def test_tts_route_returns_wav_and_track(make_client) -> None:  # noqa: ANN001
    c = make_client()
    r = c.post("/tts", json={"text": "Hello.", "lang": "en", "voice": _first("en")["id"]})
    assert r.status_code == 200
    body = r.json()
    with wave.open(io.BytesIO(base64.b64decode(body["audio"]))) as w:
        assert w.getnframes() > 0
    assert body["mime"] == "audio/wav"
    assert body["track"][0] == {"time": 0, "viseme": "MBP"}  # the first phoneme, at once
    assert body["track"][-1]["viseme"] == "closed"
    assert body["timing"] == "model"
    # Every phoneme with its time, stress marks included (the companion's speech mouths).
    assert body["phones"][0] == {"time": 0, "ph": "p"}
    assert "ˈ" in [p["ph"] for p in body["phones"]]


def test_a_sentence_pip_said_a_moment_ago_is_not_made_again(make_client) -> None:  # noqa: ANN001
    synth = FakeSynth()
    c = make_client(synth=synth)
    body = {"text": "You said plants need water.", "lang": "en", "voice": _first("en")["id"]}
    first, again = c.post("/tts", json=body).json(), c.post("/tts", json=body).json()
    assert first == again
    assert [t for t, *_ in synth.calls].count("You said plants need water.") == 1


def test_recent_audio_keeps_only_the_last_few() -> None:
    recent = RecentAudio(size=2)
    for n in range(3):
        recent.keep(f"line {n}", "en", "v", {"n": n})
    assert recent.get("line 0", "en", "v") is None
    assert recent.get("line 1", "en", "v") == {"n": 1}
    recent.keep("line 3", "en", "v", {"n": 3})  # line 1 was used last, so line 2 goes
    assert recent.has("line 1", "en", "v") and not recent.has("line 2", "en", "v")


def test_tts_route_refuses_bad_input_and_other_hosts(make_client) -> None:  # noqa: ANN001
    voice = _first("en")["id"]
    c = make_client()
    assert c.post("/tts", json={"text": "Hi", "lang": "en", "voice": "nope"}).status_code == 400
    assert c.post("/tts", json={"text": "", "lang": "en", "voice": voice}).status_code == 422
    assert c.post("/tts", json={"text": "Hi", "lang": "de", "voice": voice}).status_code == 422
    too_long = "a" * (config.TTS_MAX_CHARS + 1)
    assert c.post("/tts", json={"text": too_long, "lang": "en", "voice": voice}).status_code == 422
    far = make_client(host="10.0.0.5")
    assert far.post("/tts", json={"text": "Hi", "lang": "en", "voice": voice}).status_code == 403


def test_tts_route_without_kokoro_says_so(make_client) -> None:  # noqa: ANN001
    class Missing:
        def chunks(self, *a: object) -> list:
            raise ImportError("kokoro")

    c = make_client(synth=Missing())
    r = c.post("/tts", json={"text": "Hi", "lang": "en", "voice": _first("en")["id"]})
    assert r.status_code == 503


def test_options_list_the_voice_settings(make_client) -> None:  # noqa: ANN001
    voices = make_client().get("/api/options").json()["voices"]
    assert [len(v) for v in voices.values()] == [4, 4]


class Broken:
    def chunks(self, *a: object) -> list:
        raise RuntimeError("model file missing")


class Named(FakeSynth):
    def chunks(self, *a: object) -> list[tts.Chunk]:  # type: ignore[override]
        out = super().chunks(*a)
        for c in out:
            c.backend = "torch"
        return out


def test_fallback_uses_the_next_backend_and_says_which() -> None:
    synth = tts.FallbackSynth([Broken(), Named()])
    out = tts.speak(synth, "One.", "en", _first("en")["id"])
    assert out.backend == "torch"
    assert synth.failures == ["Broken: RuntimeError"]
    assert out.as_json()["backend"] == "torch"


def test_fallback_raises_when_every_backend_fails() -> None:
    with pytest.raises(RuntimeError):
        tts.speak(tts.FallbackSynth([Broken(), Broken()]), "One.", "en", _first("en")["id"])


def test_pytorch_is_the_main_backend_and_onnx_the_fallback() -> None:
    synth = tts.default_synth()  # constructing loads nothing
    assert [type(b) for b in synth.backends] == [tts.KokoroSynth, tts.OnnxSynth]


def _stand_ins(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> dict:
    """Stand-in kokoro, torch, onnxruntime and huggingface_hub modules: no model, no network."""
    import sys
    import types

    seen: dict = {}

    class Model:
        vocab: dict = {}

        def __init__(self, **_: object) -> None:
            pass

        def eval(self) -> Model:
            return self

    class Options:
        intra_op_num_threads = 0

    def session(path: str, sess_options: Options, providers: list[str]) -> object:
        seen["onnx_threads"] = sess_options.intra_op_num_threads
        return object()

    cfg = tmp_path / "config.json"
    cfg.write_text('{"vocab": {}}', encoding="utf-8")
    voice = tmp_path / "voice.bin"
    np.zeros(256, dtype=np.float32).tofile(voice)
    fakes = {
        "kokoro": types.SimpleNamespace(KModel=Model, KPipeline=lambda **_: object()),
        "torch": types.SimpleNamespace(set_num_threads=lambda n: seen.update(torch_threads=n)),
        "onnxruntime": types.SimpleNamespace(SessionOptions=Options, InferenceSession=session),
        "huggingface_hub": types.SimpleNamespace(
            hf_hub_download=lambda repo, name: str(cfg if name == "config.json" else voice)
        ),
    }
    for name, module in fakes.items():
        monkeypatch.setitem(sys.modules, name, module)
    return seen


def test_kokoro_runs_on_the_configured_cpu_threads(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    seen = _stand_ins(monkeypatch, tmp_path)
    tts.KokoroSynth()._pipe("en")
    tts.OnnxSynth()._load("en", "af_sky")
    assert config.TTS_CPU_THREADS == 6
    assert seen == {"torch_threads": 6, "onnx_threads": 6}
