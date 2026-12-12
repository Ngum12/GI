"""HTTP API and the one HTML page. Single user, loopback only. The API key stays in the
server's environment: no endpoint returns it or any other env value."""

from __future__ import annotations

import mimetypes
import os
import re
import threading
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import yaml
from fastapi import BackgroundTasks, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from gi_engine.childapp import routes as child_routes
from gi_engine.env import api_key_present
from gi_engine.llm import AnthropicTransport, LlamaCppTransport, LLMError, Transport
from gi_engine.locales import Locales
from gi_engine.memory.config import DEFAULT_RETRIEVER, RETRIEVER_ENV
from gi_engine.memory.models import Language
from gi_engine.memory.retrieval import Embedder, LocalEmbedder, build_retriever
from gi_engine.packs.loader import find_pack_files, load_pack
from gi_engine.playground import companion, config, listen, reactions, voices, warm
from gi_engine.playground import tts as pip_tts
from gi_engine.playground.after_reply import AfterReply
from gi_engine.playground.early_speech import EarlySpeech
from gi_engine.playground.line_audio import LineAudio, fixed_parts
from gi_engine.playground.recent_audio import RecentAudio
from gi_engine.playground.session import Meta, PlaygroundError, PlaygroundGI, Settings
from gi_engine.playground.speak_gate import SpeakGate
from gi_engine.sim.metrics import load_prices
from gi_engine.sim.scripts import load_generic_probes

_GI_ID = re.compile(r"^gi-[0-9a-z-]+$")
# Windows may map .js / .mjs to text/plain, which browsers refuse for module scripts.
mimetypes.add_type("text/javascript", ".js")
mimetypes.add_type("text/javascript", ".mjs")


class SpeakText(BaseModel):
    text: str = Field(min_length=1, max_length=config.TTS_MAX_CHARS)
    lang: Language
    voice: str = Field(max_length=40)


class NewGI(BaseModel):
    language: Language
    age_band: str = config.DEFAULT_AGE_BAND
    pack_id: str | None = None
    seed: int = config.DEFAULT_SEED
    voice: str | None = None  # default: voices.default_voice()


class SettingsChange(BaseModel):
    age_band: str | None = None
    pack_id: str | None = None
    clear_pack: bool = False
    child_reactions: bool | None = None
    voice: str | None = None


class Say(BaseModel):
    text: str
    # The page's /tts voice setting when it will speak the reply aloud: early speech.
    speak_voice: str | None = Field(default=None, max_length=40)


class Sleep(BaseModel):
    days: int = 1


class Pick(BaseModel):
    id: str | None = None


def create_app(
    *,
    data_dir: Path = config.DATA_DIR,
    art_dir: Path = config.COMPANION_DIR,
    packs_dir: Path = config.PACKS_DIR,
    transport_factory: Callable[[], Transport] = AnthropicTransport,
    retriever_kind: str | None = None,
    embedder: Embedder | None = None,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    warm_up: bool = False,
    synth_factory: Callable[[], pip_tts.Synth] = pip_tts.default_synth,
    voice_transport_factory: Callable[[], Transport] | None = None,
    voice_up: Callable[[], bool] | None = None,
    default_voice: str | None = None,
    prepare_lines: bool = False,
    server_status: Callable[[], dict[str, dict[str, Any]]] | None = None,
    transcribe: Callable[[bytes, str], listen.Heard] | None = None,
) -> FastAPI:
    """warm_up: load the local embedding model now (hybrid recall), not on the first turn
    that searches a memory: that load took over 30 s inside a turn.
    voice_transport_factory, voice_up: our voice model's llama.cpp server (GI_LOCAL_LLM_URL)
    and whether it answers; default_voice: the voice of new GIs (GI_PLAYGROUND_VOICE).
    prepare_lines: make the fixed lines' audio at start, after the warm-up (the server does).
    server_status: our voice and listening servers' state (servers.Servers.status when the
    playground started them); transcribe: speech to text (listen.transcribe)."""
    app = FastAPI(title="GI playground", docs_url=None, redoc_url=None, openapi_url=None)
    locales = Locales()
    kind = (retriever_kind or os.environ.get(RETRIEVER_ENV) or DEFAULT_RETRIEVER).lower()
    if warm_up and kind == "hybrid" and embedder is None:
        embedder = LocalEmbedder()
        embedder.embed(["warm up"])
    retriever = build_retriever(
        locales.stopwords(), retriever_kind, embedder, locales.query_framing()
    )
    prices = load_prices()
    generic = load_generic_probes()
    lock = threading.Lock()
    current: dict[str, PlaygroundGI] = {}
    static = Path(__file__).parent / config.STATIC_DIR_NAME
    page = (static / "index.html").read_bytes()
    pip_cues = yaml.safe_load(config.PIP_CUES_FILE.read_text(encoding="utf-8")) or {}
    synth: dict[str, pip_tts.Synth] = {}
    reaction_log = reactions.ReactionLog(data_dir, clock)
    voice_url = voices.server_url()
    if voice_transport_factory is None:
        voice_transport_factory = lambda: LlamaCppTransport(voice_url)  # noqa: E731
    if voice_up is None:
        voice_up = lambda: voices.health_check(voice_url)  # noqa: E731
    if server_status is None:

        def server_status() -> dict[str, dict[str, Any]]:
            urls = {"voice": voice_url, "listening": listen.server_url()}
            return {
                name: {"up": voices.health_check(url), "started_here": False, "note": ""}
                for name, url in urls.items()
            }

    new_voice = default_voice or voices.default_voice()
    synth_lock = threading.Lock()
    gate = SpeakGate()  # Kokoro makes one piece of audio at a time; live audio goes first
    app.state.speak_gate = gate

    def get_synth() -> pip_tts.Synth:
        with synth_lock:
            if "s" not in synth:
                synth["s"] = synth_factory()
            return synth["s"]

    recent = RecentAudio()

    def synthesize(text: str, lang: str, voice: str) -> dict[str, Any]:
        if (made := recent.get(text, lang, voice)) is not None:
            return made
        s = get_synth()
        with gate.live():
            made = pip_tts.speak(s, text, lang, voice).as_json()
        recent.keep(text, lang, voice, made)
        return made

    def synthesize_later(text: str, lang: str, voice: str) -> dict[str, Any]:
        s = get_synth()
        with gate.background():
            return pip_tts.speak(s, text, lang, voice).as_json()

    line_audio = LineAudio(
        data_dir / config.LINE_AUDIO_DIR_NAME,
        fixed_parts(locales, pip_cues, child_routes.spoken_lines()),
    )
    app.state.line_audio = line_audio
    early = EarlySpeech(synthesize, kept=lambda *key: line_audio.has(*key) or recent.has(*key))

    @app.middleware("http")
    async def mark_activity(request: Request, call_next):  # noqa: ANN001, ANN202
        if request.url.path.startswith(config.ACTIVE_PATH_PREFIXES):
            gate.activity.touch()
        return await call_next(request)

    def prepare_line_audio() -> None:
        try:
            done = line_audio.prepare(synthesize_later)
            print(f"Pip's fixed lines: {done['lines']} kept, {done['made']} made now.")
        except Exception as e:  # noqa: BLE001  /tts makes these lines itself instead
            print(f"Pip's fixed lines not prepared ({type(e).__name__}).")

    def warm_voice() -> None:
        # Kokoro takes seconds to load: do it now, off the request path, one line per language.
        try:
            for lang, settings in config.TTS_VOICES.items():
                synthesize(config.TTS_WARM_UP_TEXT, lang, settings[0]["id"])
        except Exception as e:  # noqa: BLE001  the page falls back to the browser's voice
            print(f"Pip's voice not ready ({type(e).__name__}); pages use the browser's voice.")

    def start_voice() -> None:
        if warm_up:
            warm_voice()
        if prepare_lines:
            prepare_line_audio()

    shared: dict[str, Transport] = {}

    def api_transport() -> Transport:
        # One transport for the whole app: one API client, its connection kept alive between
        # turns and GIs (a new client per GI opened a new connection each time).
        if "api" not in shared:
            shared["api"] = transport_factory()
        return shared["api"]

    if warm_up:
        # Before Kokoro's warm-up thread starts: loading the API client while it ran made the
        # first turn's extraction call 14 s, and our voice's first request was its slowest.
        print(f"API client: {warm.warm_api(api_transport())}.")
        print(f"Our voice model: {warm.warm_voice(voice_transport_factory(), voice_up, locales)}.")

    if warm_up or prepare_lines:
        threading.Thread(target=start_voice, daemon=True).start()

    def build(meta: Meta, store, root: Path | None = None) -> PlaygroundGI:  # noqa: ANN001
        return PlaygroundGI(
            meta,
            store,
            transport=api_transport(),
            retriever=retriever,
            data_dir=root or data_dir,
            prices=prices,
            generic_probes=generic,
            locales=locales,
            packs_dir=packs_dir,
            voice_transport=voice_transport_factory(),
            voice_up=voice_up,
        )

    def gi() -> PlaygroundGI:
        if "gi" not in current:
            raise HTTPException(409, "start a new GI or load one first")
        return current["gi"]

    def act(fn: Callable[[], Any]) -> Any:
        with lock:
            try:
                return fn()
            except PlaygroundError as e:
                raise HTTPException(400, str(e)) from e
            except LLMError as e:
                raise HTTPException(502, f"model call failed: {type(e).__name__}") from e

    def packs() -> list[dict[str, str]]:
        out = []
        for path in find_pack_files(packs_dir):
            pack = load_pack(path)
            out.append({"id": pack.id, "version": pack.version})
        return sorted(out, key=lambda p: p["id"])

    def saved() -> list[dict[str, Any]]:
        out = []
        for meta_path in sorted(data_dir.glob(f"*/{config.META_FILE}")):
            try:
                meta = PlaygroundGI.read_meta(meta_path.parent)
            except ValueError:
                continue
            out.append(
                {
                    "gi_id": meta.gi_id,
                    "language": meta.settings.language.value,
                    "pack_id": meta.settings.pack_id,
                    "created_at": meta.created_at.isoformat(),
                    "turns": len(meta.history),
                }
            )
        return sorted(out, key=lambda s: s["created_at"], reverse=True)

    app.mount("/static", StaticFiles(directory=static), name="static")

    @app.get("/", response_class=HTMLResponse)
    def index() -> HTMLResponse:
        return HTMLResponse(page)

    @app.get("/api/options")
    def options() -> dict[str, Any]:
        return {
            "languages": [lang.value for lang in Language],
            "age_bands": list(config.AGE_BANDS),
            "default_age_band": config.DEFAULT_AGE_BAND,
            "packs": packs(),
            "saved": saved(),
            "api_key_present": api_key_present(),
            "active": current["gi"].agent_id if "gi" in current else None,
            "pip": {"cues": pip_cues},
            "voices": {lang: list(v) for lang, v in config.TTS_VOICES.items()},
            "word_voices": {"choices": list(config.VOICES), "default": new_voice},
        }

    # The companion page: Pip on its own, as a child meets it (and the team tests it).
    @app.get("/companion", response_class=HTMLResponse)
    def companion_page() -> HTMLResponse:
        return HTMLResponse((static / "companion.html").read_bytes())

    @app.get("/api/companion")
    def companion_manifest() -> dict[str, Any]:
        try:
            manifest = companion.load(art_dir)
        except ValueError as e:
            raise HTTPException(422, f"companion manifest is not valid: {e}") from e
        return {
            **companion.client_settings(),
            "art": companion.page_art(manifest),
            "reactions": reactions.client_settings(),
        }

    # Reactions shown on a page (the child's buttons, Pip's light symbols): logged for research.
    @app.post("/api/reactions")
    def reaction(body: reactions.ReactionIn) -> dict[str, Any]:
        return act(lambda: reaction_log.record(body, current.get("gi")))

    @app.get("/companion-art/{section}/{name}")
    def companion_art(section: str, name: str) -> FileResponse:
        try:
            path = companion.art_file(section, name, art_dir)
        except ValueError as e:
            raise HTTPException(422, f"companion manifest is not valid: {e}") from e
        if path is None:
            raise HTTPException(404, "no such companion image")
        media = companion.MEDIA_TYPES[path.suffix]
        return FileResponse(path, media_type=media, headers={"Cache-Control": "max-age=3600"})

    @app.get("/app.webmanifest")
    def web_manifest() -> JSONResponse:
        try:
            body = companion.web_manifest(art_dir)
        except ValueError as e:
            raise HTTPException(422, f"companion manifest is not valid: {e}") from e
        return JSONResponse(body, media_type="application/manifest+json")

    # Pip's sound voice: text in, WAV and a viseme track out. Nothing is recorded; no audio
    # comes in. Loopback callers only (the server also listens on loopback only).
    @app.post("/tts")
    def tts(body: SpeakText, request: Request) -> dict[str, Any]:
        if request.client is None or request.client.host not in config.LOOPBACK:
            raise HTTPException(403, "loopback only")
        lang = body.lang.value
        try:
            pip_tts.setting(lang, body.voice)
        except KeyError as e:
            raise HTTPException(400, "unknown voice setting") from e
        made = early.take(body.text, lang, body.voice)  # verified text only (keep_only)
        if made is not None:
            return made
        kept = line_audio.get(body.text, lang, body.voice)  # a fixed line, made at start
        if kept is not None:
            return kept
        if (said := recent.get(body.text, lang, body.voice)) is not None:
            return said  # said a moment ago
        try:
            return synthesize(body.text, lang, body.voice)
        except ImportError as e:
            raise HTTPException(503, "Kokoro is not installed") from e

    @app.post("/api/gi")
    def new_gi(body: NewGI) -> dict[str, Any]:
        def run() -> dict[str, Any]:
            now = clock()
            base = f"gi-{now.strftime('%Y%m%d-%H%M%S')}"
            gi_id, n = base, 1
            while (data_dir / gi_id).exists():
                n += 1
                gi_id = f"{base}-{n}"
            settings = Settings(**{**body.model_dump(), "voice": body.voice or new_voice})
            meta = Meta(gi_id=gi_id, created_at=now, settings=settings, clock=now)
            from gi_engine.store.memory import InMemoryStore

            playground = build(meta, InMemoryStore())
            playground.save()
            current["gi"] = playground
            return playground.state()

        return act(run)

    @app.post("/api/gi/{gi_id}/load")
    def load_gi(gi_id: str) -> dict[str, Any]:
        if not _GI_ID.match(gi_id) or not (data_dir / gi_id / config.META_FILE).is_file():
            raise HTTPException(404, "no saved GI with that id")

        def run() -> dict[str, Any]:
            gi_dir = data_dir / gi_id
            meta = PlaygroundGI.read_meta(gi_dir)
            playground = build(meta, PlaygroundGI.read_store(gi_dir))
            playground.save()
            current["gi"] = playground
            return playground.state()

        return act(run)

    @app.get("/api/state")
    def state() -> dict[str, Any]:
        return act(lambda: gi().state())

    @app.post("/api/settings")
    def settings(body: SettingsChange) -> dict[str, Any]:
        def run() -> dict[str, Any]:
            g = gi()
            if body.age_band is not None:
                g.set_age_band(body.age_band)
            if body.clear_pack:
                g.set_pack(None)
            elif body.pack_id is not None:
                g.set_pack(body.pack_id)
            if body.child_reactions is not None:
                g.meta.settings.child_reactions = body.child_reactions
            if body.voice is not None:
                g.set_voice(body.voice)
            g.save()
            return g.state()

        return act(run)

    after_reply = AfterReply(lock)

    def speak_setting(lang: str, voice: str | None) -> str | None:
        if voice is None:
            return None
        try:
            pip_tts.setting(lang, voice)
        except KeyError:
            return None
        return voice

    @app.post("/api/teach")
    def teach(body: Say, background: BackgroundTasks) -> dict[str, Any]:
        def run() -> dict[str, Any]:
            g = gi()
            lang = g.lang.value
            voice = speak_setting(lang, body.speak_voice)
            if voice is not None:
                g.speech_hooks = (
                    lambda text: early.start(text, lang, voice),
                    lambda texts: early.reject(texts, lang, voice),
                )
            try:
                entry = g.teach(body.text)
            finally:
                g.speech_hooks = None
            if voice is not None:
                early.keep_only(entry["gi"], lang, voice)  # only the verified reply's audio
            return {"entry": entry, "state": g.state()}

        out = act(run)
        after_reply.schedule(background, current["gi"])  # the pack judge, after the reply
        return out

    @app.post("/api/sleep")
    def sleep(body: Sleep) -> dict[str, Any]:
        return act(lambda: {"entry": gi().sleep(body.days), "state": gi().state()})

    @app.post("/api/quiz")
    def quiz(body: Pick) -> dict[str, Any]:
        return act(lambda: {"entry": gi().quiz(body.id), "state": gi().state()})

    @app.post("/api/probe")
    def probe(body: Pick) -> dict[str, Any]:
        return act(lambda: {"entry": gi().probe(body.id), "state": gi().state()})

    # The child app (/app): the product, on the same engine. The playground stays the team's.
    child_routes.mount(
        app,
        child_routes.Engine(
            build=build,
            act=act,
            lock=lock,
            clock=clock,
            data_dir=data_dir,
            static=static,
            speak_setting=speak_setting,
            early=early,
            after_reply=after_reply,
            reaction_log=reaction_log,
            pip_cues=pip_cues,
            server_status=server_status,
            transcribe=transcribe or listen.transcribe,
            activity=gate.activity,
        ),
    )

    return app
