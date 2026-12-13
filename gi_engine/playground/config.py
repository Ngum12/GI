"""Playground constants. A team tool on one machine: it listens on loopback only."""

from __future__ import annotations

from gi_engine.sim.config import PROJECT_ROOT

HOST = "127.0.0.1"  # never another interface: the server holds the API key
LOOPBACK = ("127.0.0.1", "::1")
DEFAULT_PORT = 8765
DATA_DIR = PROJECT_ROOT / "data" / "playground"
PACKS_DIR = PROJECT_ROOT / "content" / "packs"
STATIC_DIR_NAME = "static"
# Per-stage timings of a turn: stage -> LLM role (retrieval and embedding is timed apart).
STAGE_ROLES = {"extraction": "extract", "voice": "voice", "verify": "verify", "judge": "judge"}
# Code-first verification (gi_engine/voice/verify.py): the switch. A word-for-word restatement
# of a cited, clear item passes in code; everything else goes to the verify model as before.
CODE_FIRST_VERIFY = True
# Verifier code rules R1, R3, R4, R5 (gi_engine/voice/config.py VERIFY_CODE_RULES): the switch.
# On since 2026-12-12: on 820 fresh sim turns (seed 20261212, our own voice) the frozen lists
# settled 28 sentences, none blocked by the verify model; no held-out leak case was settled.
VERIFY_CODE_RULES = True
# Pip's questions may use words from the child's earlier turns and the recalled items (voice
# config QUESTION_CONTEXT_WORDS), and a sentence failing in code is not sent to the verify model
# (VERIFY_SKIP_CODE_FAILED). On since 2026-12-13: the held-out leakage cases and the recorded
# verify decisions showed no new leak (tests/voice/test_question_context.py).
QUESTION_CONTEXT_WORDS = True
VERIFY_SKIP_CODE_FAILED = True
# The child app's reply waits for the extraction only when it says back a word of the child's
# turn that memory does not hold (session.echoes); words compared by their first letters.
ECHO_PREFIX = 4
# A question sharing a word with a teaching still being stored waits this long at most for it
# (the child app: "I just told you"); words compared on their first ECHO_PREFIX letters.
RELATED_WAIT_S = 3.0
# Extraction fix 3 (keeps a continued comparison's referent) is on for children in the
# playground and companion; sims keep it off (gi_engine/sim/config.py).
EXTRACTION_REFERENTS = True

# Who writes Pip's words: our own model (GI-voice-v1.3 in a local llama.cpp server, see
# docs/voice-serving.md) or the Anthropic baseline, for comparison from the team panel.
VOICES = ("local", "anthropic")
DEFAULT_VOICE = "local"
VOICE_ENV = "GI_PLAYGROUND_VOICE"  # overrides DEFAULT_VOICE for new GIs
LOCAL_VOICE_MODEL = "Qwen3-0.6B-GI-v1.3-Q4_K_M"  # logged model name, unless GI_LOCAL_VOICE_MODEL
VOICE_HEALTH_TIMEOUT_S = 0.5  # asking llama-server's /health before each of our voice's turns
PIP_CUES_FILE = PROJECT_ROOT / "content" / "locales" / "pip_cues.yaml"

# Pip, the companion: a real-looking object (a sprout in a pot, or a cloud) with a glass screen
# face drawn in code. design/pip-real/manifest.json (version 2) gives each image's size and
# screen panel; sprout stages also give the pot rim, the stem's pivot and the pot's width; the
# scene gives where Pip stands on the desk, how wide the pot looks there and where the light is.
COMPANION_DIR = PROJECT_ROOT / "design" / "pip-real"
COMPANION_MANIFEST = "manifest.json"
COMPANION_MANIFEST_VERSION = 2
COMPANION_KINDS = ("sprout", "cloud")
# Manifest sections whose images the pages may load (the rest are for later or for looking).
COMPANION_SERVED = ("sprout", "cloud", "scene", "icon", "topics")
# The stage backgrounds: the page draws the one whose shape best fits the screen.
COMPANION_SCENES = ("gi-scene-desk-v1.jpg", "gi-scene-desk-portrait-v1.jpg")
APP_NAME = "Keyoŋe"
APP_ICON = "gi-app-icon-v2.png"  # favicon and iOS / web app icon
APP_ICON_ANDROID = "gi-app-icon-v2-android.png"  # Android adaptive (maskable)
APP_BACKGROUND = "#faf6ef"
DEFAULT_COMPANION = "sprout"
SPROUT_STAGES = 6  # sprout/stage_1.png .. stage_6.png
# The sprout grows with what the child has taught (active memory items): stage n starts at
# STAGE_MIN_ITEMS[n - 1] items (0-1 -> 1, 2-3 -> 2, 4-6 -> 3, 7-10 -> 4, 11-15 -> 5, 16+ -> 6).
STAGE_MIN_ITEMS = (0, 2, 4, 7, 11, 16)

# Screen moods. Never an angry face.
MOODS = (
    "asleep",
    "waking",
    "listening",
    "thinking",
    "talking",
    "happy",
    "confused",
    "forgetting",
    "celebrating",
    "laughing",  # a child's laugh reaction: a laugh squint
    "amazed",  # a child's wow reaction: big round eyes
)
# The server's pose for a turn (playground/pip.py) -> the screen's mood.
MOOD_FOR_POSE = {
    "listening": "listening",
    "thinking": "thinking",
    "pointing": "happy",  # clear recall of what the child taught
    "celebrating": "celebrating",
    "forgetting": "forgetting",
    "confused": "confused",
}
# Pip's light reactions: small glowing symbols that rise out of the screen. A reaction -> the
# symbols of its burst (1 to REACTION_MAX_SYMBOLS). They show what Pip feels or did (stored a
# claim, thanks, thinks, is confused, grew, forgot, is happy, sleeps), never whether the child
# is right: there are no thumbs, stars, ticks or crosses.
REACTION_SYMBOLS = {
    "bulb": ("bulb",),  # a new claim stored
    "hearts": ("heart", "heart", "heart"),  # Pip thanks the child
    "dots": ("dots",),  # thinking
    "question": ("question",),  # confused
    "grow": ("sparkle", "sparkle", "sparkle", "leaf"),  # the sprout grew a stage
    "fog": ("fog",),  # forgetting: a puff that clears
    "note": ("note", "note"),  # happy
    "zz": ("z", "z"),  # asleep, slow and dim
    "sparkles": ("sparkle", "sparkle"),  # wow (Pip's answer to the child's wow)
}
REACTION_MAX_SYMBOLS = 4
# Moods that bring their own reaction on the page (the turn's reaction comes from the server).
REACTION_FOR_MOOD = {"thinking": "dots", "asleep": "zz"}
# Calm limits: one burst per turn; none while the child types or speaks; none in the first
# second after a mood change (a waiting burst gives up after REACTION_WAIT_S).
REACTION_PER_TURN = 1
REACTION_QUIET_AFTER_MOOD_S = 1.0
REACTION_WAIT_S = 4.0
REACTION_LIFE_S = 1.8
REACTION_ZZ = {"life_s": 3.2, "every_s": 6.0, "max_per_sleep": 5}
# The child's reaction buttons under Pip: a reaction -> Pip's brief face and its light answer.
CHILD_REACTIONS = ("heart", "laugh", "wow")
CHILD_REACTION_FACE = {"heart": "happy", "laugh": "laughing", "wow": "amazed"}
CHILD_REACTION_ANSWER = {"heart": "hearts", "laugh": "note", "wow": "sparkles"}
CHILD_REACTION_GAP_S = 2.0  # one child reaction per 2 s; taps in between are ignored
CHILD_REACTION_SLACK_S = 0.3  # the server's allowance for network delay on that gap
CHILD_REACTIONS_DEFAULT = True  # per session: Settings.child_reactions
REACTION_LOG_DIR = "companion"  # data_dir/companion: reactions logged with no GI loaded

# Lip sync: the speech planner's 14 mouths (from Kokoro's phonemes) -> the screen's 6 glowing
# mouth shapes.
FACE_MOUTHS = ("closed", "pressed", "small", "open", "round", "smile")
MOUTH_FOR_VISEME = {
    "rest": "closed",
    "MBP": "pressed",
    "FV": "small",
    "TH": "small",
    "L": "small",
    "KT": "small",
    "A": "open",
    "O": "round",
    "UW": "round",
    "CH": "round",
    "R": "round",
    "E": "smile",
    "I": "smile",
    "S": "smile",
}

# Age band -> child age given to the voice (it sets sentence limits).
AGE_BANDS: dict[str, int] = {"6-8": 7, "9-11": 10}
DEFAULT_AGE_BAND = "9-11"
DEFAULT_SEED = 7

MINUTES_PER_TURN = 1
WAKE_HOUR = 9  # "sleep" moves the clock to this hour of a later day
SESSION_PREFIX = "pg-s"
RECAP_BACKEND = "recap"  # the voice-turn log's backend for the goodbye recap (no model)
META_FILE = "meta.json"
# The shadow verifier's disagreements, one JSON line each, for the team (session.py)
SHADOW_REPORT_FILE = "shadow_verify.jsonl"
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
# CPU threads for Kokoro (both backends). Measured on the team laptop (12 cores) with our voice
# server running unpinned: 6 threads made a reply in 2.4 s (12 threads 6.7 s). Pinning the voice
# server to some cores made Kokoro or the voice about 3 times slower, so neither is pinned.
TTS_CPU_THREADS = 6
# The page speaks a reply in parts: sentences, a part shorter than this joins the next
# (static/companion/lipsync.js sentences(); early_speech.parts() splits the same way).
TTS_JOIN_MIN_CHARS = 12
# Early speech: the first part's audio is made while the verifier checks the draft. /tts waits
# at most this long for it before making the audio itself.
EARLY_SPEECH_WAIT_S = 30.0
# Pip's last sentences' audio, kept in memory (recent_audio.py): a sentence said again is not
# made again.
TTS_RECENT_AUDIO = 32
TTS_WARM_UP_TEXT = "Pip."  # spoken (not played) once per language at server start
# Our voice model's warm-up at server start: one hidden request (logged to the console only,
# never to a GI's log), so the child's first reply is as quick as the rest.
VOICE_WARM_UP_TEXT = "Hello!"
VOICE_WARM_UP_AGENT = "warm-up"
# Fixed lines: their audio is made once per voice setting and kept in this folder (under the data
# folder). Locale keys in en.yaml / fr.yaml and in pip_cues.yaml whose text Pip speaks as is;
# a part with a {placeholder} changes and is left out. A line or voice change gives new keys,
# so new audio is made at the next server start and the old files are removed.
LINE_AUDIO_DIR_NAME = "line-audio"
LINE_AUDIO_LOCALE_KEYS = (
    "not_taught",
    "fuzzy_number",
    "fuzzy_number_topic",
    "fuzzy_number_topic_vowel",
    "ask_clarify_default",
    "woke_up",
    "celebrate",
)
LINE_AUDIO_CUE_KEYS = ("wake", "tap", "goodbye")
# Background lines wait until no child has been active for this long, and are made one at a
# time (speak_gate.py); the child's own voice setting (the first per language) is made first.
LINE_AUDIO_IDLE_S = 4.0
LINE_AUDIO_SITTING_IDLE_S = 120.0
LINE_AUDIO_POLL_S = 0.5
# Requests that mark a child (or the team) as active: background lines pause for them.
ACTIVE_PATH_PREFIXES = ("/app/api/", "/api/", "/tts")
LINE_AUDIO_FORMAT = 1  # raise when the stored audio's format changes: every line is made again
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

# Listening: speech to text by whisper.cpp's whisper-server, on our own server only (loopback).
# Audio is held in memory for one transcription, never stored, never sent anywhere else; only
# the text is kept. Start: docs/voice-serving.md.
STT_URL_ENV = "GI_STT_URL"
STT_URL = "http://127.0.0.1:8081"
STT_MODEL = "whisper.cpp ggml-base (multilingual)"  # logged with each transcription's text
STT_SAMPLE_RATE = 16_000  # whisper-server without --convert reads 16 kHz mono 16-bit WAV
STT_MAX_SECONDS = 30.0  # one child utterance; longer audio is refused
STT_TIMEOUT_S = 30.0

# The playground starts and stops its own model servers (unless one is already answering, or
# --no-servers). Paths can be overridden by env vars; output goes nowhere (whisper-server prints
# what it hears; llama-server, timings). Both bind to loopback only.
LLAMA_SERVER_ENV = "GI_LLAMA_SERVER"
LLAMA_SERVER_EXE = PROJECT_ROOT.parent / "llama.cpp-b13171" / "bin" / "llama-server.exe"
VOICE_MODEL_FILE = (
    PROJECT_ROOT
    / "models"
    / "voice"
    / "checkpoints"
    / "Qwen3-0.6B-GI-v1.3"
    / "Qwen3-0.6B-GI-v1.3-Q4_K_M.gguf"
)
VOICE_SERVER_ARGS = ("-t", "4", "-c", "2048", "-np", "1", "--jinja", "--cache-ram", "0")
WHISPER_SERVER_ENV = "GI_WHISPER_SERVER"
WHISPER_SERVER_EXE = (
    PROJECT_ROOT.parent / "whisper.cpp-b5907" / "bin" / "Release" / "whisper-server.exe"
)
STT_MODEL_FILE = PROJECT_ROOT / "models" / "stt" / "ggml-base.bin"
STT_SERVER_ARGS = ("-t", "4")
SERVER_START_TIMEOUT_S = 120.0  # until /health answers
SERVER_POLL_S = 0.5
SERVER_WATCH_S = 15.0  # a server we started that stopped is started again
SERVER_STOP_TIMEOUT_S = 10.0

# Piper voices run by our own code (piper_synth.py): ready, not switched on. Kokoro stays Pip's
# sound voice until a voice is chosen. Voice files (.onnx with the durations output added by
# piper_synth.with_durations, and .onnx.json) are kept outside git in this folder.
PIPER_VOICES_DIR = PROJECT_ROOT / "models" / "piper"
PIPER_DEFAULT_HOP = 256  # samples per frame, for voices whose .onnx.json does not say
# espeak voice names as phonemizer knows them ("en" is espeak's British English).
PIPER_ESPEAK_NAMES = {"en": "en-gb", "fr": "fr-fr"}
# Candidates with a dataset licence checked on the voice's MODEL_CARD (docs/voice-licences.md).
PIPER_VOICES: dict[str, tuple[dict[str, str], ...]] = {
    "en": (
        {
            "voice": "en_US-hifi_tts_92-medium",
            "licence": "CC BY 4.0",
            "source": "https://www.openslr.org/109/",
        },
        {
            "voice": "en_US-kathleen-medium",
            "licence": "CC0",
            "source": "https://github.com/OHF-Voice/voice-datasets",
        },
        {
            "voice": "en_US-kristin-medium",
            "licence": "public domain",
            "source": "https://librivox.org",
        },
        {
            "voice": "en_GB-cori-medium",
            "licence": "CC BY 4.0",
            "source": "https://www.openslr.org/109/",
        },
    ),
    "fr": (
        {
            "voice": "fr_FR-siwis-medium",
            "licence": "CC BY 4.0",
            "source": "https://datashare.ed.ac.uk/handle/10283/2353",
        },
        {
            "voice": "fr_FR-upmc-medium",
            "licence": "CC BY-SA 4.0",
            "source": "https://huggingface.co/rhasspy/piper-voices/tree/main/fr/fr_FR/upmc/medium",
        },
    ),
}
