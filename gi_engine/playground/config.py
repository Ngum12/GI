"""Playground constants. A team tool on one machine: it listens on loopback only."""

from __future__ import annotations

from gi_engine.sim.config import PROJECT_ROOT

HOST = "127.0.0.1"  # never another interface: the server holds the API key
LOOPBACK = ("127.0.0.1", "::1")
DEFAULT_PORT = 8765
DATA_DIR = PROJECT_ROOT / "data" / "playground"
PACKS_DIR = PROJECT_ROOT / "content" / "packs"
STATIC_DIR_NAME = "static"
# Pip, the GI's character beside the chat: one image per pose, cropped from
# design/characters/concepts/gi-char-pip-expressions-v1.png.
PIP_DIR_NAME = "pip"
PIP_POSES = ("listening", "thinking", "confused", "celebrating", "forgetting", "pointing")
# Per-stage timings of a turn: stage -> LLM role (retrieval and embedding is timed apart).
STAGE_ROLES = {"extraction": "extract", "voice": "voice", "verify": "verify", "judge": "judge"}
# Pip's body engine (/rig, /pip-lab): the art kit parts, and the rig the engine reads (pivots,
# placement, scale), written by the rig editor.
PIP_KIT_DIR = PROJECT_ROOT / "design" / "characters" / "kits"
PIP_KIT_GROUPS = ("body", "face", "hands", "mouth")
PIP_RIG_FILE = PROJECT_ROOT / "design" / "characters" / "pip-rig.json"
PIP_RIG_MAX_PARTS = 200
PIP_CUES_FILE = PROJECT_ROOT / "content" / "locales" / "pip_cues.yaml"
# Character packs: the human characters of the body engine. One folder each under
# design/characters/packs: character.json (name, art kit, settings) and rig.json (written by the
# rig editor). Pip keeps its own kit and rig file above.
CHARACTER_PACKS_DIR = PROJECT_ROOT / "design" / "characters" / "packs"
CHARACTER_KIT_GROUPS = (
    "body-front",
    "body-3q",
    "face-front",
    "face-3q",
    "mouth-front",
    "mouth-3q",
    "hands-palm",
    "hands-back",
    "hands-teach",
)
CHARACTER_RIG_MAX_PARTS = 600

# Age band -> child age given to the voice (it sets sentence limits).
AGE_BANDS: dict[str, int] = {"6-8": 7, "9-11": 10}
DEFAULT_AGE_BAND = "9-11"
DEFAULT_SEED = 7

MINUTES_PER_TURN = 1
WAKE_HOUR = 9  # "sleep" moves the clock to this hour of a later day
SESSION_PREFIX = "pg-s"
META_FILE = "meta.json"
STORE_DIR = "store"

# Pip's sound voice (/tts): Kokoro-82M on this machine's CPU (Apache-2.0; licences in
# docs/voice-licences.md). Young-learner settings, four per language: a base voice, a small
# pitch raise and a speed. Pitch is capped: past +3 semitones it starts to sound like a chipmunk.
TTS_REPO = "hexgrad/Kokoro-82M"
# Fallback backend: the same weights exported to ONNX with phoneme durations (onnxruntime,
# CPU). The PyTorch model above is the main backend: on this PC it measured about twice as fast.
TTS_ONNX_REPO = "onnx-community/Kokoro-82M-v1.0-ONNX-timestamped"
TTS_ONNX_FILE = "onnx/model.onnx"  # full precision: the same voice as the PyTorch model
TTS_FRAME_SECONDS = 600 / 24_000  # one Kokoro duration frame: 600 samples at 24 kHz
TTS_MAX_SEMITONES = 3.0
TTS_CHUNK_GAP = 0.12  # seconds of silence between Kokoro's text chunks
TTS_MAX_CHARS = 1200
TTS_WARM_UP_TEXT = "Pip."  # spoken (not played) once per language at server start
# English bases were picked by measured median pitch in the gender-neutral band (about 145-180 Hz):
# af_sky 155, am_eric 159, af_aoede 168, af_alloy 145. Kokoro has one French voice, ff_siwis
# (211 Hz, CC BY 4.0, SIWIS), so the French settings vary only its pitch and speed.
TTS_VOICES: dict[str, tuple[dict, ...]] = {
    "en": (
        {
            "id": "en-sky",
            "label": "Sky (+0, 1.05x)",
            "voice": "af_sky",
            "semitones": 0,
            "speed": 1.05,
        },
        {
            "id": "en-eric",
            "label": "Eric (+2, 1.0x)",
            "voice": "am_eric",
            "semitones": 2,
            "speed": 1.0,
        },
        {
            "id": "en-aoede",
            "label": "Aoede (+2, 1.05x)",
            "voice": "af_aoede",
            "semitones": 2,
            "speed": 1.05,
        },
        {
            "id": "en-alloy",
            "label": "Alloy (+3, 1.1x)",
            "voice": "af_alloy",
            "semitones": 3,
            "speed": 1.1,
        },
    ),
    "fr": (
        {
            "id": "fr-siwis",
            "label": "Siwis (+0, 1.0x)",
            "voice": "ff_siwis",
            "semitones": 0,
            "speed": 1.0,
        },
        {
            "id": "fr-siwis-2",
            "label": "Siwis (+2, 1.0x)",
            "voice": "ff_siwis",
            "semitones": 2,
            "speed": 1.0,
        },
        {
            "id": "fr-siwis-2f",
            "label": "Siwis (+2, 1.1x)",
            "voice": "ff_siwis",
            "semitones": 2,
            "speed": 1.1,
        },
        {
            "id": "fr-siwis-3",
            "label": "Siwis (+3, 1.05x)",
            "voice": "ff_siwis",
            "semitones": 3,
            "speed": 1.05,
        },
    ),
}
