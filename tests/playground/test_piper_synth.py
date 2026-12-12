"""Our Piper runner (piper_synth.py) with a fake ONNX session and fake phonemes: ids, speakers,
scales, timings and the sample rate. No model file, no espeak."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from gi_engine.playground import config
from gi_engine.playground.piper_synth import (
    DURATIONS_OUTPUT,
    PiperSynth,
    VoiceConfig,
    phoneme_ids,
    symbols,
    timings,
)
from gi_engine.playground.tts import SAMPLE_RATE

MAP = {"_": [0], "^": [1], "$": [2], " ": [3], "a": [4], "ɪ": [5], "aɪ": [6], "h": [7], ".": [8]}


def _voice_file(tmp: Path, stem: str, speakers: dict[str, int] | None = None) -> None:
    raw = {
        "audio": {"sample_rate": 22050},
        "espeak": {"voice": "en-us"},
        "hop_length": 256,
        "phoneme_id_map": MAP,
        "speaker_id_map": speakers or {},
        "inference": {"noise_scale": 0.5, "length_scale": 1.0, "noise_w": 0.3},
    }
    (tmp / f"{stem}.onnx.json").write_text(json.dumps(raw, ensure_ascii=False), encoding="utf-8")


class _Out:
    def __init__(self, name: str) -> None:
        self.name = name


class FakeSession:
    """Returns one second of audio at 22050 Hz and 10 frames for every id."""

    def __init__(self, durations: bool) -> None:
        self.durations = durations
        self.feeds: list[dict[str, np.ndarray]] = []

    def get_outputs(self) -> list[_Out]:
        return [_Out("output")] + ([_Out(DURATIONS_OUTPUT)] if self.durations else [])

    def run(self, names: list[str], feed: dict[str, np.ndarray]) -> list[Any]:
        self.feeds.append(feed)
        audio = np.full((1, 1, 22050), 0.1, dtype=np.float32)
        frames = np.full((1, 1, feed["input"].shape[1]), 10.0, dtype=np.float32)
        return [audio, frames][: len(names)]


def _synth(tmp_path: Path, durations: bool = True, speakers=None) -> tuple[PiperSynth, FakeSession]:  # noqa: ANN001
    _voice_file(tmp_path, "v", speakers)
    session = FakeSession(durations)
    synth = PiperSynth(
        tmp_path, phonemize=lambda text, voice: ["haɪ."], session_factory=lambda p: session
    )
    return synth, session


def test_clusters_are_one_symbol_and_unknown_symbols_are_dropped(tmp_path: Path) -> None:
    _voice_file(tmp_path, "v")
    voice = VoiceConfig.read(tmp_path / "v.onnx.json")
    assert symbols("haɪ.", voice) == ["h", "aɪ", "."]
    assert symbols("hzaɪ", voice) == ["h", "aɪ"]  # no id for z


def test_ids_are_bos_pad_each_symbol_and_a_pad_then_eos(tmp_path: Path) -> None:
    _voice_file(tmp_path, "v")
    voice = VoiceConfig.read(tmp_path / "v.onnx.json")
    ids, of = phoneme_ids(["h", "aɪ"], voice)
    assert ids == [1, 0, 7, 0, 6, 0, 2]
    assert of == ["^", "_", "h", "_", "aɪ", "_", "$"]
    marks = timings(of, np.array([10, 10, 10, 10, 10, 10, 10]), voice)
    step = 10 * 256 / 22050
    assert [m.phoneme for m in marks] == ["h", "aɪ"]
    assert marks[0].start == pytest.approx(2 * step) and marks[1].start == pytest.approx(4 * step)


def test_a_turn_speaks_at_the_apps_sample_rate_with_timings(tmp_path: Path) -> None:
    synth, session = _synth(tmp_path)
    (chunk,) = synth.chunks("Hi.", "en", "v", 1.0)
    assert chunk.backend == "piper" and chunk.phonemes == "haɪ."
    assert len(chunk.audio) == pytest.approx(SAMPLE_RATE, abs=2)  # one second, resampled
    assert [t.phoneme for t in chunk.timed] == ["h", "aɪ", "."]
    feed = session.feeds[0]
    assert feed["input"].tolist() == [[1, 0, 7, 0, 6, 0, 8, 0, 2]]
    assert feed["input_lengths"].tolist() == [9] and "sid" not in feed
    assert feed["scales"].tolist() == pytest.approx([0.5, 1.0, 0.3])


def test_speed_shortens_and_a_speaker_is_chosen(tmp_path: Path) -> None:
    synth, session = _synth(tmp_path, speakers={"jessica": 0, "pierre": 1})
    synth.chunks("Hi.", "fr", "v#1", 2.0)
    feed = session.feeds[0]
    assert feed["sid"].tolist() == [1]
    assert feed["scales"][1] == pytest.approx(0.5)


def test_without_the_durations_output_the_timings_are_shared_evenly(tmp_path: Path) -> None:
    synth, _ = _synth(tmp_path, durations=False)
    (chunk,) = synth.chunks("Hi.", "en", "v", 1.0)
    assert [t.phoneme for t in chunk.timed] == ["h", "a", "ɪ", "."]
    assert chunk.timed[0].start == 0.0


def test_every_listed_voice_has_a_permissive_dataset_licence() -> None:
    allowed = {"public domain", "CC0", "CC BY 4.0", "CC BY-SA 4.0"}
    for voices in config.PIPER_VOICES.values():
        for v in voices:
            assert v["licence"] in allowed, v
            assert v["source"].startswith("http"), v
