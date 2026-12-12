"""Piper voices (VITS, ONNX) run by our own code: espeak-ng phonemes, the voice's phoneme id map,
onnxruntime, and each phoneme's timing for Pip's mouth. No code from the Piper package (piper-tts
1.3+ is GPL-3); only the voice files, each with a dataset licence we checked
(config.PIPER_VOICES, docs/voice-licences.md). Ready, not switched on: Kokoro stays Pip's voice
until a voice is chosen.

Timings: a Piper voice's ONNX graph computes each phoneme's length in frames but returns only the
audio. `with_durations` adds that tensor as a second graph output, once, offline (it needs the
`onnx` package; running does not). A voice without it still speaks, its timings shared evenly.
"""

from __future__ import annotations

import json
import threading
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any

import numpy as np

from gi_engine.playground import config
from gi_engine.playground.tts import SAMPLE_RATE, Chunk, Timed, resample, spread

BOS, EOS, PAD = "^", "$", "_"
DURATIONS_OUTPUT = "durations"

Phonemize = Callable[[str, str], list[str]]  # (text, espeak voice) -> one phoneme string a clause


@dataclass(frozen=True)
class VoiceConfig:
    """What we read from a voice's .onnx.json."""

    espeak_voice: str
    sample_rate: int
    hop_length: int
    ids: dict[str, list[int]]
    clusters: tuple[str, ...]  # multi-symbol phonemes with their own id ("aɪ"), longest first
    speakers: dict[str, int]
    noise_scale: float
    length_scale: float
    noise_w: float

    @classmethod
    def read(cls, path: Path) -> VoiceConfig:
        raw = json.loads(path.read_text(encoding="utf-8"))
        ids = {str(k): list(v) for k, v in raw["phoneme_id_map"].items()}
        clusters = sorted((k for k in ids if len(k) > 1), key=len, reverse=True)
        inf = raw.get("inference") or {}
        return cls(
            espeak_voice=raw["espeak"]["voice"],
            sample_rate=int(raw["audio"]["sample_rate"]),
            hop_length=int(raw.get("hop_length") or config.PIPER_DEFAULT_HOP),
            ids=ids,
            clusters=tuple(clusters),
            speakers={str(k): int(v) for k, v in (raw.get("speaker_id_map") or {}).items()},
            noise_scale=float(inf.get("noise_scale", 0.667)),
            length_scale=float(inf.get("length_scale", 1.0)),
            noise_w=float(inf.get("noise_w", 0.8)),
        )


def symbols(phonemes: str, voice: VoiceConfig) -> list[str]:
    """The voice's symbols in order: its multi-symbol phonemes first ("aɪ" when the voice has
    an id for it), then single characters. Symbols the voice has no id for are dropped."""
    out: list[str] = []
    i = 0
    while i < len(phonemes):
        hit = next((c for c in voice.clusters if phonemes.startswith(c, i)), None)
        sym = hit or phonemes[i]
        if sym in voice.ids:
            out.append(sym)
        i += len(sym)
    return out


def phoneme_ids(syms: list[str], voice: VoiceConfig) -> tuple[list[int], list[str]]:
    """Piper's id layout: BOS, then each symbol followed by a pad, then EOS. Returns the ids
    and, for each id, the symbol it stands for (for the timings)."""
    ids, of = list(voice.ids[BOS]), [BOS] * len(voice.ids[BOS])
    ids += voice.ids[PAD]
    of += [PAD] * len(voice.ids[PAD])
    for s in syms:
        ids += voice.ids[s] + voice.ids[PAD]
        of += [s] * len(voice.ids[s]) + [PAD] * len(voice.ids[PAD])
    ids += voice.ids[EOS]
    of += [EOS] * len(voice.ids[EOS])
    return ids, of


def timings(of: list[str], frames: np.ndarray, voice: VoiceConfig) -> list[Timed]:
    """Each spoken symbol's start in seconds, from the model's frame counts (one per id);
    pads, BOS and EOS only move the clock."""
    seconds = frames.astype(np.float64) * voice.hop_length / voice.sample_rate
    out, t = [], 0.0
    for sym, d in zip(of, seconds, strict=False):
        if sym not in (BOS, EOS, PAD):
            out.append(Timed(sym, t))
        t += float(d)
    return out


def espeak_phonemize(text: str, espeak_voice: str) -> list[str]:  # pragma: no cover - espeak
    """espeak-ng IPA with stress marks and punctuation kept, one string a clause. espeak-ng is
    GPL-3 (docs/voice-licences.md)."""
    backend = _espeak(config.PIPER_ESPEAK_NAMES.get(espeak_voice, espeak_voice))
    return [p.strip() for p in backend.phonemize([text], strip=True) if p.strip()]


@cache
def _espeak(language: str) -> Any:  # pragma: no cover - espeak
    import espeakng_loader
    from phonemizer.backend import EspeakBackend
    from phonemizer.backend.espeak.wrapper import EspeakWrapper

    EspeakWrapper.set_library(espeakng_loader.get_library_path())
    EspeakWrapper.set_data_path(espeakng_loader.get_data_path())
    return EspeakBackend(
        language, preserve_punctuation=True, with_stress=True, language_switch="remove-flags"
    )


class PiperSynth:
    """tts.Synth over local Piper voice files: voice key "<file stem>" or "<file stem>#<speaker
    id>" (a multi-speaker voice). Audio comes back at tts.SAMPLE_RATE."""

    def __init__(
        self,
        voices_dir: Path = config.PIPER_VOICES_DIR,
        phonemize: Phonemize = espeak_phonemize,
        session_factory: Callable[[Path], Any] | None = None,
    ) -> None:
        self._dir = Path(voices_dir)
        self._phonemize = phonemize
        self._session_factory = session_factory or _onnx_session
        self._lock = threading.Lock()
        self._loaded: dict[str, tuple[Any, VoiceConfig, bool]] = {}

    def _load(self, stem: str) -> tuple[Any, VoiceConfig, bool]:
        if stem not in self._loaded:
            model = self._dir / f"{stem}.onnx"
            session = self._session_factory(model)
            voice = VoiceConfig.read(self._dir / f"{stem}.onnx.json")
            outputs = [o.name for o in session.get_outputs()]
            self._loaded[stem] = (session, voice, DURATIONS_OUTPUT in outputs)
        return self._loaded[stem]

    def chunks(self, text: str, lang: str, voice: str, speed: float) -> Iterable[Chunk]:
        stem, _, speaker = voice.partition("#")
        with self._lock:
            session, cfg, timed = self._load(stem)
            ratio = (
                cfg.sample_rate / SAMPLE_RATE
            )  # resampled to tts.SAMPLE_RATE, same length in time
            out = []
            for clause in self._phonemize(text, cfg.espeak_voice):
                syms = symbols(clause, cfg)
                if not syms:
                    continue
                ids, of = phoneme_ids(syms, cfg)
                feed = {
                    "input": np.array([ids], dtype=np.int64),
                    "input_lengths": np.array([len(ids)], dtype=np.int64),
                    "scales": np.array(
                        [cfg.noise_scale, cfg.length_scale / max(speed, 0.1), cfg.noise_w],
                        dtype=np.float32,
                    ),
                }
                if cfg.speakers:
                    feed["sid"] = np.array([int(speaker or 0)], dtype=np.int64)
                names = ["output", DURATIONS_OUTPUT] if timed else ["output"]
                got = session.run(names, feed)
                audio = resample(np.asarray(got[0], dtype=np.float32).reshape(-1), ratio)
                spoken = "".join(syms)
                if timed:
                    marks = timings(of, np.asarray(got[1]).reshape(-1), cfg)
                else:
                    marks = spread(spoken, 0.0, len(audio) / SAMPLE_RATE)
                out.append(Chunk(audio, spoken, marks, backend="piper"))
            return out


def _onnx_session(model: Path) -> Any:  # pragma: no cover - loads a model file
    import onnxruntime as ort

    options = ort.SessionOptions()
    options.intra_op_num_threads = config.TTS_CPU_THREADS
    return ort.InferenceSession(
        str(model), sess_options=options, providers=["CPUExecutionProvider"]
    )


def with_durations(src: Path, dst: Path) -> str:  # pragma: no cover - needs onnx and a voice
    """Copy a Piper voice's graph with its per-phoneme frame counts as a second output. The
    counts are the Ceil node's output (frames per id, before they are turned into the
    alignment). Returns the tensor's name in the source graph."""
    import onnx

    model = onnx.load(str(src))
    ceils = [n for n in model.graph.node if n.op_type == "Ceil"]
    if len(ceils) != 1:
        raise ValueError(f"expected one Ceil node in {src.name}, found {len(ceils)}")
    name = ceils[0].output[0]
    cast = onnx.helper.make_node("Cast", [name], [DURATIONS_OUTPUT], to=onnx.TensorProto.FLOAT)
    model.graph.node.append(cast)
    model.graph.output.append(
        onnx.helper.make_tensor_value_info(DURATIONS_OUTPUT, onnx.TensorProto.FLOAT, None)
    )
    onnx.save(model, str(dst))
    return name
