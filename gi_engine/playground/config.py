"""Playground constants. A team tool on one machine: it listens on loopback only."""

from __future__ import annotations

from gi_engine.sim.config import PROJECT_ROOT

HOST = "127.0.0.1"  # never another interface: the server holds the API key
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

# Age band -> child age given to the voice (it sets sentence limits).
AGE_BANDS: dict[str, int] = {"6-8": 7, "9-11": 10}
DEFAULT_AGE_BAND = "9-11"
DEFAULT_SEED = 7

MINUTES_PER_TURN = 1
WAKE_HOUR = 9  # "sleep" moves the clock to this hour of a later day
SESSION_PREFIX = "pg-s"
META_FILE = "meta.json"
STORE_DIR = "store"
