"""Child app constants. Words live in content/locales/app_<lang>.yaml, topics in
content/app/topics.yaml: no curriculum or country logic here."""

from __future__ import annotations

from gi_engine.memory.config import CLEAR_THRESHOLD
from gi_engine.sim.config import PROJECT_ROOT

LOCALES_DIR = PROJECT_ROOT / "content" / "locales"
APP_LOCALE_PREFIX = "app_"  # app_en.yaml, app_fr.yaml
TOPICS_FILE = PROJECT_ROOT / "content" / "app" / "topics.yaml"
MAT_FILE = PROJECT_ROOT / "content" / "app" / "mat.yaml"  # the teaching mat's toolboxes
STATIC_DIR_NAME = "app"  # gi_engine/playground/static/app
SPOKEN_PREFIX = "say_"  # locale keys Pip says aloud (their audio is made once and kept)

# Children's GIs and profiles: a folder of their own under the playground's data folder.
CHILDREN_DIR_NAME = "children"
PROFILES_FILE = "profiles.json"
GI_PREFIX = "gi-child-"

# Profile tiles: a colour (deep: icon and ring; tint: tile) and an animal icon. Labels are
# locale strings colour_<id> and animal_<id>. Deep colours keep at least 3:1 on their tint.
COLOURS: dict[str, dict[str, str]] = {
    "terracotta": {"deep": "#9a4524", "tint": "#f5e1d6"},
    "leaf": {"deep": "#3f6b2e", "tint": "#e3eedb"},
    "sky": {"deep": "#2f5f86", "tint": "#dce8f2"},
    "sun": {"deep": "#7f5a0d", "tint": "#f6ead0"},
    "plum": {"deep": "#6e3f6a", "tint": "#efe1ee"},
    "clay": {"deep": "#6f4a33", "tint": "#eee3da"},
}
ANIMALS = ("bird", "cat", "dog", "fish", "horse", "rabbit", "butterfly", "cow")
NICKNAME_MAX = 20

# Study conditions a grown-up switches per child.
NOTEBOOK_DEFAULT = True
SPEECH_INPUT_DEFAULT = False  # talking to Pip: off until a grown-up turns it on, with consent
THINKING_SOUNDS_DEFAULT = True  # a short "hmm" the moment the child sends (fast_lines.yaml)
# Fast turns (gi_engine/voice/fast.py, session.py): fixed lines where they fit, extraction off
# Pip's reply path, grading after the reply.
FAST_TURNS = True
# Shadow verifier (pilot): every sentence Pip said that code settled (code first, rules R1-R5) is
# re-checked by the verify model after the reply; disagreements go to the team's report. The
# child never waits for it and nothing the child heard changes.
SHADOW_VERIFY = True
# Languages the microphone works in: each is added after its speech-to-text check on recordings
# (English first; French stays keyboard-only until it is measured).
SPEECH_LANGUAGES = ("en",)
LISTEN_MAX_BYTES = 1_100_000  # 30 s of 16 kHz 16-bit mono, plus the WAV header

# Pip checks an idea (the engine's quiz moment) after this many teaching turns in a topic
# with a pack, when Pip holds at least one memory.
CHECK_AFTER_TEACH_TURNS = 4
# Coming back: Pip tries to recall this many of the last things it was taught.
RETURN_RECALL_ITEMS = 2

# The grown-up gate (a door for small hands, not security): hold, then a sum.
GATE_HOLD_S = 3.0
GATE_SUM_MAX = 9

# Pip's notebook (notebook.py, static/app/notebook.js): its number and picture words per
# language. Groups of things are drawn up to NOTEBOOK_MAX_OBJECTS; a bigger number is the
# child's number on a tile. An item recalled below the clear threshold looks faded.
NOTEBOOK_FILE = LOCALES_DIR / "notebook.yaml"
NOTEBOOK_MAX_OBJECTS = 20
NOTEBOOK_FUZZY_BELOW = CLEAR_THRESHOLD
# A fragment that only says how ("by adding them"): at most this many words, no drawing, and
# linked to the idea it explains. It is shown under that idea, not on a card of its own.
NOTEBOOK_FRAGMENT_MAX_WORDS = 4

# The teaching mat: the small snapshot (PNG) of what the child showed Pip, kept with the GI on
# this computer and shown on the notebook's pages.
MAT_DIR_NAME = "mat"
MAT_SNAPSHOT_MAX_BYTES = 400_000
MAT_SNAPSHOT_MAX_CHARS = MAT_SNAPSHOT_MAX_BYTES * 4 // 3 + 64  # as a base64 data URL
MAT_SNAPSHOT_PREFIX = "data:image/png;base64,"
PNG_MAGIC = b"\x89PNG\r\n\x1a\n"
