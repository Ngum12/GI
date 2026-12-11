"""Pip's fixed lines: audio made once per voice setting and language, kept on disk, served by
/tts, and made again when a line or a voice changes. A fake synthesiser: no model."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml
from fastapi.testclient import TestClient

from gi_engine.locales import Locales
from gi_engine.playground import config
from gi_engine.playground.app import create_app
from gi_engine.playground.early_speech import parts
from gi_engine.playground.line_audio import LineAudio, fixed_parts

from ..sim.conftest import FakeFactory
from .test_tts import FakeSynth


def cues() -> dict:
    return yaml.safe_load(config.PIP_CUES_FILE.read_text(encoding="utf-8"))


def voices(lang: str) -> list[str]:
    return [s["id"] for s in config.TTS_VOICES[lang]]


def test_fixed_parts_are_the_lines_pip_speaks_as_is() -> None:
    locales = Locales()
    got = fixed_parts(locales, cues())
    for lang in ("en", "fr"):
        assert set(parts(locales.text(lang, "not_taught"))) <= set(got[lang])
        assert all("{" not in p for p in got[lang])
        assert len(got[lang]) == len(set(got[lang]))
        assert cues()["goodbye"][lang]
        for line in cues()["wake"][lang] + cues()["tap"][lang] + cues()["goodbye"][lang]:
            assert set(parts(line)) <= set(got[lang])  # every part of it is kept
    # The fuzzy-number line with a topic: only its fixed part is kept.
    assert "Can you tell me again?" in got["en"]
    assert "Tu peux me le redire ?" in got["fr"]
    assert not any("remember" in p and "{" in p for p in got["en"])


def test_a_line_is_made_once_and_kept(tmp_path: Path) -> None:
    calls: list[tuple[str, str, str]] = []

    def speak(text: str, lang: str, voice: str) -> dict:
        calls.append((text, lang, voice))
        return {"audio": f"{text}|{voice}"}

    wanted = {"en": ["Can you teach me?"], "fr": ["Tu peux me l'apprendre ?"]}
    first = LineAudio(tmp_path, wanted)
    assert first.prepare(speak) == {"lines": 8, "made": 8, "removed": 0}
    assert first.ready.is_set()
    assert len(calls) == 8  # every voice setting of both languages
    again = LineAudio(tmp_path, wanted)
    assert again.prepare(speak)["made"] == 0  # kept from disk: nothing made again
    assert len(calls) == 8
    voice = voices("en")[1]
    assert again.get("Can you teach me?", "en", voice) == {"audio": f"Can you teach me?|{voice}"}
    assert again.get("Can you teach me", "en", voice) is None  # exact text only
    assert again.get("Can you teach me?", "fr", voice) is None


def test_a_changed_line_or_voice_is_made_again_and_the_old_audio_removed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def speak(text: str, lang: str, voice: str) -> dict:
        return {"audio": text}

    LineAudio(tmp_path, {"en": ["Old line here."]}).prepare(speak)
    changed = LineAudio(tmp_path, {"en": ["New line here."]})
    assert changed.prepare(speak) == {"lines": 4, "made": 4, "removed": 4}
    assert len(list(tmp_path.glob("*.json"))) == 4

    en = [dict(s) for s in config.TTS_VOICES["en"]]
    en[0]["speed"] += 0.1
    monkeypatch.setitem(config.TTS_VOICES, "en", tuple(en))
    retuned = LineAudio(tmp_path, {"en": ["New line here."]})
    assert retuned.prepare(speak) == {"lines": 4, "made": 1, "removed": 1}


def test_tts_serves_a_fixed_line_without_making_it_again(tmp_path: Path) -> None:
    synth = FakeSynth()
    app = create_app(
        data_dir=tmp_path / "data",
        transport_factory=FakeFactory(),
        retriever_kind="bm25",
        synth_factory=lambda: synth,
        prepare_lines=True,
    )
    assert app.state.line_audio.ready.wait(30)
    made = len(synth.calls)
    assert made > 0
    c = TestClient(app, client=("127.0.0.1", 50000))
    voice = voices("en")[0]
    line = Locales().text("en", "not_taught")
    body = {"lang": "en", "voice": voice}
    for part in ("I don't think you taught me that yet.", "Can you teach me?"):
        assert part in line
        r = c.post("/tts", json={**body, "text": part})
        assert r.status_code == 200 and r.json()["mime"] == "audio/wav"
    assert len(synth.calls) == made  # served from the kept audio
    c.post("/tts", json={**body, "text": "Something new."})
    assert len(synth.calls) == made + 1
