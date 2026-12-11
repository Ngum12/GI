"""Pip's sound voice for the playground: local Kokoro-82M speech plus a viseme track for the body
engine's lip sync. Text in, WAV and {time, viseme} out (plus the timed phonemes themselves, stress
marks and word gaps included, for characters with a full mouth set); no audio ever comes in.

Pitch: Kokoro has a speed setting but no pitch setting. A raise of n semitones is made by
synthesising at speed / r (r = 2 ** (n / 12)) and then playing the samples r times faster
(resampling): the pitch goes up by r and the length comes back to what `speed` asks for.
"""

from __future__ import annotations

import base64
import io
import threading
import time
import wave
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

import numpy as np

from gi_engine.playground import config

SAMPLE_RATE = 24_000

# Kokoro phoneme symbols (misaki for English, espeak-ng IPA for French) -> the engine's visemes.
# Misaki writes diphthongs as capitals: A = eɪ, I = aɪ, O = oʊ, W = aʊ, Y = ɔɪ.
_PHONEME_VISEME: dict[str, str] = {}
for _chars, _vis in (
    ("pbm", "MBP"),
    ("fv", "FV"),
    ("θð", "TH"),
    ("lɫ", "L"),
    ("aɑæʌɐIWä", "A"),
    ("eɛəᵊœɜɚɝAʃʒʧʤ", "E"),
    ("iɪjɨ", "I"),
    ("oɔɒOY", "O"),
    ("uʊwyøɥɹ", "U"),
):
    for _c in _chars:
        _PHONEME_VISEME[_c] = _vis
CONSONANT = "I"  # t d n s z k g h ...: teeth almost closed
CLOSED = "closed"
# Marks that only lengthen or colour the sound before them: no new mouth shape.
_MODIFIERS = set("ˈˌːˑ̩̯̃̊ʰʲ'")
_PAUSES = set(' ,.;:!?—–-…"()«»')


def phoneme_viseme(ph: str) -> str | None:
    """The viseme for one phoneme symbol; None for a mark that changes nothing."""
    if not ph or ph in _MODIFIERS:
        return None
    if ph in _PAUSES:
        return CLOSED
    return _PHONEME_VISEME.get(ph, CONSONANT)


@dataclass
class Timed:
    """One phoneme symbol with its start time in seconds."""

    phoneme: str
    start: float


def spread(phonemes: str, start: float, duration: float) -> list[Timed]:
    """No timings from the model: share the chunk's audio evenly among its phonemes."""
    units = [p for p in phonemes if p not in _MODIFIERS]
    if not units:
        return []
    step = duration / len(units)
    return [Timed(p, start + i * step) for i, p in enumerate(units)]


def viseme_track(timed: Iterable[Timed], end: float) -> list[dict]:
    """[{time ms, viseme}], merged where the viseme repeats, closed at the end."""
    track: list[dict] = [{"time": 0, "viseme": CLOSED}]
    for t in timed:
        vis = phoneme_viseme(t.phoneme)
        if vis is None:
            continue
        ms = round(t.start * 1000)
        if track[-1]["viseme"] == vis:
            continue
        if track[-1]["time"] == ms:
            track[-1]["viseme"] = vis
        else:
            track.append({"time": ms, "viseme": vis})
    track.append({"time": max(round(end * 1000), track[-1]["time"]), "viseme": CLOSED})
    return track


def phone_track(timed: Iterable[Timed]) -> list[dict]:
    """[{time ms, ph}]: every symbol as spoken, stress marks, spaces and punctuation included."""
    return [{"time": round(t.start * 1000), "ph": t.phoneme} for t in timed]


def pitch_ratio(semitones: float) -> float:
    return 2.0 ** (min(semitones, config.TTS_MAX_SEMITONES) / 12.0)


def resample(audio: np.ndarray, ratio: float) -> np.ndarray:
    """Play `audio` `ratio` times faster (pitch up by ratio, length / ratio)."""
    if abs(ratio - 1.0) < 1e-6 or len(audio) < 2:
        return audio.astype(np.float32)
    n = int(len(audio) / ratio)
    src = np.arange(n, dtype=np.float64) * ratio
    return np.interp(src, np.arange(len(audio)), audio).astype(np.float32)


def wav_bytes(audio: np.ndarray, rate: int = SAMPLE_RATE) -> bytes:
    pcm = (np.clip(audio, -1.0, 1.0) * 32767).astype("<i2")
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(pcm.tobytes())
    return buf.getvalue()


@dataclass
class Chunk:
    """What a synthesiser gives back for one piece of text: audio at SAMPLE_RATE, the
    phonemes it spoke and, when it has them, each phoneme's start in seconds."""

    audio: np.ndarray
    phonemes: str
    timed: list[Timed] | None = None
    backend: str = ""  # which synthesiser made it ("onnx", "torch")


class Synth(Protocol):
    def chunks(self, text: str, lang: str, voice: str, speed: float) -> Iterable[Chunk]: ...


@dataclass
class Speech:
    wav: bytes
    duration: float
    track: list[dict]
    timing: str  # "model": the model's phoneme durations; "spread": evenly shared
    seconds: float = 0.0  # synthesis time
    backend: str = ""
    phones: list[dict] = field(default_factory=list)

    def as_json(self) -> dict:
        return {
            "audio": base64.b64encode(self.wav).decode("ascii"),
            "mime": "audio/wav",
            "duration": round(self.duration, 3),
            "track": self.track,
            "phones": self.phones,
            "timing": self.timing,
            "synth_seconds": round(self.seconds, 3),
            "backend": self.backend,
        }


def setting(lang: str, key: str) -> dict:
    for s in config.TTS_VOICES.get(lang, ()):
        if s["id"] == key:
            return s
    raise KeyError(key)


def speak(synth: Synth, text: str, lang: str, key: str) -> Speech:
    s = setting(lang, key)
    ratio = pitch_ratio(s["semitones"])
    t0 = time.perf_counter()
    audio_parts: list[np.ndarray] = []
    timed: list[Timed] = []
    model_timed = True
    backends: list[str] = []
    at = 0.0
    gap = np.zeros(int(SAMPLE_RATE * config.TTS_CHUNK_GAP), dtype=np.float32)
    for chunk in synth.chunks(text, lang, s["voice"], s["speed"] / ratio):
        audio = resample(np.asarray(chunk.audio, dtype=np.float32), ratio)
        if chunk.backend and chunk.backend not in backends:
            backends.append(chunk.backend)
        dur = len(audio) / SAMPLE_RATE
        if chunk.timed is None:
            model_timed = False
            timed += spread(chunk.phonemes, at, dur)
        else:
            timed += [Timed(t.phoneme, at + t.start / ratio) for t in chunk.timed]
        audio_parts += [audio, gap]
        timed.append(Timed(" ", at + dur))
        at += dur + len(gap) / SAMPLE_RATE
    audio = np.concatenate(audio_parts) if audio_parts else np.zeros(1, dtype=np.float32)
    return Speech(
        wav=wav_bytes(audio),
        duration=len(audio) / SAMPLE_RATE,
        track=viseme_track(timed, at),
        phones=phone_track(timed),
        timing="model" if model_timed else "spread",
        seconds=time.perf_counter() - t0,
        backend="+".join(backends),
    )


class KokoroSynth:
    """hexgrad/Kokoro-82M with PyTorch on this machine's CPU: the main backend. Loaded on
    first use; one pipeline per language. Kokoro's predicted phoneme durations give the
    timings."""

    LANG_CODES = {"en": "a", "fr": "f"}

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._model = None
        self._pipes: dict[str, object] = {}

    def _pipe(self, lang: str):  # noqa: ANN202
        from kokoro import KModel, KPipeline

        if self._model is None:
            import torch

            torch.set_num_threads(config.TTS_CPU_THREADS)
            self._model = KModel(repo_id=config.TTS_REPO).eval()
        if lang not in self._pipes:
            self._pipes[lang] = KPipeline(
                lang_code=self.LANG_CODES[lang], repo_id=config.TTS_REPO, model=self._model
            )
        return self._pipes[lang]

    def chunks(self, text: str, lang: str, voice: str, speed: float) -> Iterable[Chunk]:
        with self._lock:
            pipe = self._pipe(lang)
            vocab = self._model.vocab
            out = []
            for r in pipe(text, voice=voice, speed=speed):
                if r.audio is None:
                    continue
                spoken = "".join(c for c in r.phonemes if c in vocab)
                timed = _durations(spoken, r.pred_dur)
                out.append(Chunk(r.audio.numpy(), spoken, timed, backend="torch"))
            return out


class OnnxSynth:
    """The same Kokoro-82M weights converted to ONNX (onnx-community, Apache-2.0), run by
    onnxruntime on the CPU: the fallback backend. Text to phonemes and chunking are Kokoro's own
    pipeline with no model, so both backends speak the same phonemes. The timestamped export
    also returns each phoneme's duration."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._session = None
        self._vocab: dict[str, int] = {}
        self._pipes: dict[str, object] = {}
        self._voices: dict[str, np.ndarray] = {}

    def _load(self, lang: str, voice: str):  # noqa: ANN202
        import json

        import onnxruntime as ort
        from huggingface_hub import hf_hub_download
        from kokoro import KPipeline

        if self._session is None:
            path = hf_hub_download(config.TTS_ONNX_REPO, config.TTS_ONNX_FILE)
            options = ort.SessionOptions()
            options.intra_op_num_threads = config.TTS_CPU_THREADS
            self._session = ort.InferenceSession(
                path, sess_options=options, providers=["CPUExecutionProvider"]
            )
            cfg = hf_hub_download(config.TTS_REPO, "config.json")
            self._vocab = json.loads(Path(cfg).read_text(encoding="utf-8"))["vocab"]
        if lang not in self._pipes:
            code = KokoroSynth.LANG_CODES[lang]
            self._pipes[lang] = KPipeline(lang_code=code, repo_id=config.TTS_REPO, model=False)
        if voice not in self._voices:
            path = hf_hub_download(config.TTS_ONNX_REPO, f"voices/{voice}.bin")
            self._voices[voice] = np.fromfile(path, dtype=np.float32).reshape(-1, 1, 256)
        return self._pipes[lang]

    def chunks(self, text: str, lang: str, voice: str, speed: float) -> Iterable[Chunk]:
        with self._lock:
            pipe = self._load(lang, voice)
            pack = self._voices[voice]
            out = []
            for r in pipe(text, voice=None):
                spoken = "".join(c for c in r.phonemes if c in self._vocab)
                if not spoken:
                    continue
                ids = [0, *(self._vocab[c] for c in spoken), 0]
                style = pack[min(len(spoken) - 1, len(pack) - 1)]
                wav, dur = self._session.run(
                    None,
                    {
                        "input_ids": np.array([ids], dtype=np.int64),
                        "style": style,
                        "speed": np.array([speed], dtype=np.float32),
                    },
                )
                timed = _durations(spoken, dur)
                out.append(Chunk(wav.reshape(-1), spoken, timed, backend="onnx"))
            return out


class FallbackSynth:
    """The first backend that works: PyTorch, then ONNX. A backend that fails is skipped
    for that request and noted; it is tried again on the next one."""

    def __init__(self, backends: list[Synth]) -> None:
        self.backends = backends
        self.failures: list[str] = []

    def chunks(self, text: str, lang: str, voice: str, speed: float) -> Iterable[Chunk]:
        last: Exception | None = None
        for b in self.backends:
            try:
                return list(b.chunks(text, lang, voice, speed))
            except Exception as e:  # noqa: BLE001  fall through to the next backend
                self.failures.append(f"{type(b).__name__}: {type(e).__name__}")
                last = e
        raise last if last else RuntimeError("no backend")


def default_synth() -> Synth:
    return FallbackSynth([KokoroSynth(), OnnxSynth()])


def _durations(phonemes: str, pred_dur) -> list[Timed] | None:  # noqa: ANN001
    """Kokoro's pred_dur: one duration (in frames of TTS_FRAME_SECONDS, already scaled by the
    speed) per input id, the first and last being the start and end pads. One id per phoneme
    character the model knows (`phonemes` holds only those)."""
    if pred_dur is None:
        return None
    frames = [float(x) for x in pred_dur.reshape(-1)]
    if len(frames) != len(phonemes) + 2:
        return None
    out = []
    t = frames[0] * config.TTS_FRAME_SECONDS
    for ph, f in zip(phonemes, frames[1:-1], strict=True):
        out.append(Timed(ph, t))
        t += f * config.TTS_FRAME_SECONDS
    return out
