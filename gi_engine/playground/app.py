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
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from gi_engine.env import api_key_present
from gi_engine.llm import AnthropicTransport, LLMError, Transport
from gi_engine.locales import Locales
from gi_engine.memory.config import DEFAULT_RETRIEVER, RETRIEVER_ENV
from gi_engine.memory.models import Language
from gi_engine.memory.retrieval import Embedder, LocalEmbedder, build_retriever
from gi_engine.packs.loader import find_pack_files, load_pack
from gi_engine.playground import characters, config
from gi_engine.playground import rig as pip_rig
from gi_engine.playground import tts as pip_tts
from gi_engine.playground.session import Meta, PlaygroundError, PlaygroundGI, Settings
from gi_engine.sim.metrics import load_prices
from gi_engine.sim.scripts import load_generic_probes

_GI_ID = re.compile(r"^gi-[0-9a-z-]+$")
_KIT_FILE = re.compile(r"^pip_[A-Za-z0-9_]{1,60}\.png$")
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


class SettingsChange(BaseModel):
    age_band: str | None = None
    pack_id: str | None = None
    clear_pack: bool = False


class Say(BaseModel):
    text: str


class Sleep(BaseModel):
    days: int = 1


class Pick(BaseModel):
    id: str | None = None


def create_app(
    *,
    data_dir: Path = config.DATA_DIR,
    kit_dir: Path = config.PIP_KIT_DIR,
    rig_file: Path = config.PIP_RIG_FILE,
    packs_dir: Path = config.PACKS_DIR,
    characters_dir: Path = config.CHARACTER_PACKS_DIR,
    transport_factory: Callable[[], Transport] = AnthropicTransport,
    retriever_kind: str | None = None,
    embedder: Embedder | None = None,
    clock: Callable[[], datetime] = lambda: datetime.now(UTC),
    warm_up: bool = False,
    synth_factory: Callable[[], pip_tts.Synth] = pip_tts.default_synth,
) -> FastAPI:
    """warm_up: load the local embedding model now (hybrid recall), not on the first turn
    that searches a memory: that load took over 30 s inside a turn."""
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
    synth_lock = threading.Lock()

    def warm_voice() -> None:
        # Kokoro takes seconds to load: do it now, off the request path, one line per language.
        try:
            with synth_lock:
                synth.setdefault("s", synth_factory())
            for lang, settings in config.TTS_VOICES.items():
                pip_tts.speak(synth["s"], config.TTS_WARM_UP_TEXT, lang, settings[0]["id"])
        except Exception as e:  # noqa: BLE001  the page falls back to the browser's voice
            print(f"Pip's voice not ready ({type(e).__name__}); pages use the browser's voice.")

    if warm_up:
        threading.Thread(target=warm_voice, daemon=True).start()

    def build(meta: Meta, store) -> PlaygroundGI:  # noqa: ANN001
        return PlaygroundGI(
            meta,
            store,
            transport=transport_factory(),
            retriever=retriever,
            data_dir=data_dir,
            prices=prices,
            generic_probes=generic,
            locales=locales,
            packs_dir=packs_dir,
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
            "pip": {"poses": list(config.PIP_POSES), "cues": pip_cues},
            "voices": {lang: list(v) for lang, v in config.TTS_VOICES.items()},
        }

    @app.get("/rig", response_class=HTMLResponse)
    def rig_page(character: str = characters.PIP_ID) -> HTMLResponse:
        # Pip's rig editor, or the human characters' one (?character=<pack id>).
        name = "rig.html" if character == characters.PIP_ID else "human-rig.html"
        return HTMLResponse((static / name).read_bytes())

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
        with synth_lock:
            if "s" not in synth:
                try:
                    synth["s"] = synth_factory()
                except ImportError as e:
                    raise HTTPException(503, "Kokoro is not installed") from e
        try:
            return pip_tts.speak(synth["s"], body.text, lang, body.voice).as_json()
        except ImportError as e:
            raise HTTPException(503, "Kokoro is not installed") from e

    @app.get("/pip-lab", response_class=HTMLResponse)
    def lab_page() -> HTMLResponse:
        return HTMLResponse((static / "pip-lab.html").read_bytes())

    @app.get("/api/pip-kit")
    def kit_files() -> dict[str, list[str]]:
        return {
            group: sorted(p.name for p in (kit_dir / group).glob("pip_*.png"))
            for group in config.PIP_KIT_GROUPS
            if (kit_dir / group).is_dir()
        }

    @app.get("/pip-kit/{group}/{name}")
    def kit_file(group: str, name: str) -> FileResponse:
        path = kit_dir / group / name
        if group not in config.PIP_KIT_GROUPS or not _KIT_FILE.match(name) or not path.is_file():
            raise HTTPException(404, "no such kit part")
        return FileResponse(path, media_type="image/png")

    @app.get("/api/rig")
    def get_rig() -> dict[str, Any]:
        try:
            saved = pip_rig.read(rig_file)
        except ValueError as e:
            raise HTTPException(422, f"rig file is not valid: {e}") from e
        if saved is None:
            raise HTTPException(404, "no rig saved yet")
        return saved.model_dump(mode="json")

    @app.post("/api/rig")
    def save_rig(body: pip_rig.Rig) -> dict[str, Any]:
        with lock:
            try:
                pip_rig.write(body, rig_file)
            except ValueError as e:
                raise HTTPException(400, str(e)) from e
        return {"saved": len(body.parts)}

    # Character packs: the human characters (Pip first, it is not a pack).
    def pack_or_404(cid: str) -> characters.Pack:
        try:
            pack = characters.load(cid, characters_dir)
        except ValueError as e:
            raise HTTPException(422, f"character pack is not valid: {e}") from e
        if pack is None:
            raise HTTPException(404, "no such character")
        return pack

    @app.get("/api/characters")
    def character_list() -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = [{"id": characters.PIP_ID, "name": "Pip", "kind": "pip"}]
        for cid in characters.ids(characters_dir):
            pack = pack_or_404(cid)
            out.append({"id": cid, "name": pack.name, "kind": pack.kind})
        return out

    @app.get("/api/character/{cid}")
    def character(cid: str) -> dict[str, Any]:
        pack = pack_or_404(cid)
        return {
            "id": cid,
            **pack.model_dump(mode="json"),
            "files": characters.kit_files(pack, kit_dir),
        }

    @app.get("/character-kit/{cid}/{group}/{name}")
    def character_kit_file(cid: str, group: str, name: str) -> FileResponse:
        path = characters.kit_file(pack_or_404(cid), group, name, kit_dir)
        if path is None:
            raise HTTPException(404, "no such kit part")
        return FileResponse(path, media_type="image/png")

    @app.get("/api/character/{cid}/rig")
    def get_character_rig(cid: str) -> dict[str, Any]:
        pack_or_404(cid)
        try:
            saved = characters.read_rig(cid, characters_dir)
        except ValueError as e:
            raise HTTPException(422, f"rig file is not valid: {e}") from e
        if saved is None:
            raise HTTPException(404, "no rig saved yet")
        return saved.model_dump(mode="json")

    @app.post("/api/character/{cid}/rig")
    def save_character_rig(cid: str, body: pip_rig.Rig) -> dict[str, Any]:
        pack_or_404(cid)
        with lock:
            try:
                characters.write_rig(cid, body, characters_dir)
            except ValueError as e:
                raise HTTPException(400, str(e)) from e
        return {"saved": len(body.parts)}

    @app.get("/pip/{pose}.png")
    def pip(pose: str) -> FileResponse:
        if pose not in config.PIP_POSES:
            raise HTTPException(404, "no such pose")
        return FileResponse(
            static / config.PIP_DIR_NAME / f"pip-{pose}.png", media_type="image/png"
        )

    @app.post("/api/gi")
    def new_gi(body: NewGI) -> dict[str, Any]:
        def run() -> dict[str, Any]:
            now = clock()
            base = f"gi-{now.strftime('%Y%m%d-%H%M%S')}"
            gi_id, n = base, 1
            while (data_dir / gi_id).exists():
                n += 1
                gi_id = f"{base}-{n}"
            settings = Settings(**body.model_dump())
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
            meta.loads += 1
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
            g.save()
            return g.state()

        return act(run)

    @app.post("/api/teach")
    def teach(body: Say) -> dict[str, Any]:
        return act(lambda: {"entry": gi().teach(body.text), "state": gi().state()})

    @app.post("/api/sleep")
    def sleep(body: Sleep) -> dict[str, Any]:
        return act(lambda: {"entry": gi().sleep(body.days), "state": gi().state()})

    @app.post("/api/quiz")
    def quiz(body: Pick) -> dict[str, Any]:
        return act(lambda: {"entry": gi().quiz(body.id), "state": gi().state()})

    @app.post("/api/probe")
    def probe(body: Pick) -> dict[str, Any]:
        return act(lambda: {"entry": gi().probe(body.id), "state": gi().state()})

    return app
