"""The child app's routes (/app), on the playground's server and engine. One child at a time
uses a device: the current sitting holds that child's GI. Everything a child says goes through
the same engine as the playground (extraction, memory, the voice, the verifier). Nicknames stay
in the profiles file and are spoken from a local template; no prompt ever holds one.

Pip checks an idea with the engine's quiz moment: Pip answers a question of the topic's pack
from its own memory (verified), and the child says whether that is right. The system's grade
stays in the log; the child never sees a mark."""

from __future__ import annotations

import base64
import binascii
import json
import re
import shutil
import threading
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

import yaml
from fastapi import BackgroundTasks, FastAPI, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field

from gi_engine.childapp import config
from gi_engine.childapp import notebook as nb
from gi_engine.childapp.profiles import Profile, ProfileError, ProfileIn, Profiles
from gi_engine.events import EventKind
from gi_engine.locales import Locales
from gi_engine.memory.models import Language, Status
from gi_engine.playground import companion
from gi_engine.playground import config as pg_config
from gi_engine.playground.after_reply import AfterReply
from gi_engine.playground.early_speech import EarlySpeech
from gi_engine.playground.listen import Heard, ListenError, check_wav
from gi_engine.playground.reactions import ReactionIn, ReactionLog
from gi_engine.playground.session import Meta, PlaygroundGI, Settings
from gi_engine.playground.speak_gate import Activity
from gi_engine.store.memory import InMemoryStore
from gi_engine.voice import config as voice_config
from gi_engine.voice.config import FAST_BACKEND_PREFIX as FAST_PREFIX
from gi_engine.voice.fast import FastPaths
from gi_engine.voice.questions import TurnRules


def app_strings(language: str) -> dict[str, str]:
    path = config.LOCALES_DIR / f"{config.APP_LOCALE_PREFIX}{language}.yaml"
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return {str(k): str(v) for k, v in data.items()}


def spoken_lines() -> dict[str, list[str]]:
    """Per language: the app's fixed lines Pip says (say_ keys), the fast lines and thinking
    sounds, and Pip's question lines, for the kept audio."""
    locales = Locales()
    fast = FastPaths(locales).all_lines()
    rules = TurnRules(locales)
    out = {}
    for lang in Language:
        said = [v for k, v in app_strings(lang.value).items() if k.startswith(config.SPOKEN_PREFIX)]
        questions = [
            q for kind in voice_config.QUESTION_KINDS for q in rules.lines(kind, lang.value)
        ]
        thanks = [locales.text(lang.value, voice_config.REACT_THANKS_KEY)]
        out[lang.value] = said + fast.get(lang.value, []) + questions + thanks
    return out


def thinking_sounds() -> dict[str, list[str]]:
    return {
        lang.value: list(FastPaths().lines(voice_config.FAST_SOUNDS, lang.value))
        for lang in Language
    }


def topics() -> list[dict[str, Any]]:
    data = yaml.safe_load(config.TOPICS_FILE.read_text(encoding="utf-8")) or {}
    return list(data.get("topics") or [])


def toolboxes() -> dict[str, dict[str, Any]]:
    data = yaml.safe_load(config.MAT_FILE.read_text(encoding="utf-8")) or {}
    return {k: {"id": k, **v} for k, v in (data.get("toolboxes") or {}).items()}


MAT_NAME = re.compile(r"^\d{1,6}\.png$")


def snapshot_png(data_url: str) -> bytes:
    """The mat's snapshot as PNG bytes; ValueError when it is not a small PNG."""
    if not data_url.startswith(config.MAT_SNAPSHOT_PREFIX):
        raise ValueError("not a PNG data URL")
    try:
        raw = base64.b64decode(data_url[len(config.MAT_SNAPSHOT_PREFIX) :], validate=True)
    except (binascii.Error, ValueError) as e:
        raise ValueError("not base64") from e
    if not raw.startswith(config.PNG_MAGIC) or len(raw) > config.MAT_SNAPSHOT_MAX_BYTES:
        raise ValueError("not a small PNG")
    return raw


@dataclass
class Engine:
    """What the child app uses from the playground's server."""

    build: Callable[[Meta, InMemoryStore, Path], PlaygroundGI]
    act: Callable[[Callable[[], Any]], Any]
    lock: threading.Lock
    clock: Callable[[], datetime]
    data_dir: Path
    static: Path
    speak_setting: Callable[[str, str | None], str | None]
    early: EarlySpeech
    after_reply: AfterReply
    reaction_log: ReactionLog
    pip_cues: dict[str, Any]
    server_status: Callable[[], dict[str, dict[str, Any]]]
    transcribe: Callable[[bytes, str], Heard]
    activity: Activity = field(default_factory=Activity)  # pauses background audio


@dataclass
class Sitting:
    """One child's time with Pip, from choosing a tile to goodbye."""

    profile: Profile
    gi: PlaygroundGI
    started_at: datetime  # the GI's clock at the start: what was taught "today" is after it
    stage_at_start: int
    topic: str | None = None
    teach_turns: int = 0  # teaching turns since the last check
    last_check: str | None = None
    extra: dict[str, Any] = field(default_factory=dict)


class Start(BaseModel):
    profile_id: str = Field(max_length=12)


class Speak(BaseModel):
    speak_voice: str | None = Field(default=None, max_length=40)


class MatIn(BaseModel):
    """What the child showed on the teaching mat: its snapshot (the sentence is the text)."""

    snapshot: str | None = Field(default=None, max_length=config.MAT_SNAPSHOT_MAX_CHARS)


class TeachIn(Speak):
    text: str = Field(min_length=1, max_length=2000)
    mat: MatIn | None = None


class TopicIn(BaseModel):
    topic: str = Field(max_length=40)


class CheckAnswer(BaseModel):
    answer: Literal["yes", "no"]


class LanguageIn(BaseModel):
    language: Language


def mount(app: FastAPI, eng: Engine) -> None:
    root = eng.data_dir / config.CHILDREN_DIR_NAME
    profiles = Profiles(root)
    static = eng.static / config.STATIC_DIR_NAME
    page = static / "index.html"
    now: dict[str, Sitting] = {}
    strings = {lang.value: app_strings(lang.value) for lang in Language}
    topic_list = topics()
    mats = toolboxes()
    sounds = thinking_sounds()

    def build(meta: Meta, store: InMemoryStore) -> PlaygroundGI:
        g = eng.build(meta, store, root)
        g.fast = config.FAST_TURNS
        g.shadow = config.SHADOW_VERIFY
        return g

    def sitting() -> Sitting:
        if "s" not in now:
            raise HTTPException(409, "choose who is teaching first")
        return now["s"]

    def profile(pid: str) -> Profile:
        if not Profiles.valid_id(pid):
            raise HTTPException(404, "no such child")
        try:
            return profiles.get(pid)
        except ProfileError as e:
            raise HTTPException(404, "no such child") from e

    def settings_for(p: Profile, base: Settings | None = None) -> Settings:
        fields = (base.model_dump() if base else {}) | {
            "language": p.language,
            "age_band": p.age_band,
            "child_reactions": p.conditions.child_reactions,
            "voice": p.conditions.voice,
        }
        return Settings(**fields)

    def open_gi(p: Profile) -> tuple[PlaygroundGI, bool]:
        gi_dir = root / p.gi_id
        if (gi_dir / pg_config.META_FILE).is_file():
            meta = PlaygroundGI.read_meta(gi_dir)
            meta.settings = settings_for(p, meta.settings)
            g = build(meta, PlaygroundGI.read_store(gi_dir))
            return g, True
        t = eng.clock()
        meta = Meta(gi_id=p.gi_id, created_at=t, settings=settings_for(p), clock=t)
        g = build(meta, InMemoryStore())
        g.save()
        return g, False

    def live_items(g: PlaygroundGI) -> list:  # noqa: ANN202
        items = [i for i in g.memory.items(g.agent_id) if i.status != Status.SUPERSEDED]
        return sorted(items, key=lambda i: (i.created_at, i.id))

    def reply(g: PlaygroundGI, entry: dict[str, Any] | None) -> dict[str, Any]:
        out: dict[str, Any] = {"growth": companion.growth(g.brain())}
        if entry is not None:
            # Pip's face only: the team's reasons (memory ids, recall strength, grades) stay
            # in the log.
            face = {k: entry["pip"].get(k) for k in ("mood", "energy", "turn")}
            light = entry["pip"].get("reaction")
            face["reaction"] = {k: light[k] for k in ("name", "symbols")} if light else None
            out.update(text=entry["gi"], pip=face, voice_offline=entry["voice"]["offline"])
        else:
            out.update(text=None, pip=None, voice_offline=False)
        return out

    def spoken(
        g: PlaygroundGI, voice: str | None, run: Callable[[], dict[str, Any]]
    ) -> dict[str, Any]:
        """A turn whose reply gets early audio: verified sentences only, a rejected draft's
        waiting audio cancelled at once, then the reply's parts queued in order."""
        lang = g.lang.value
        voice = eng.speak_setting(lang, voice)
        if voice is not None:
            g.speech_hooks = (
                lambda text: eng.early.start(text, lang, voice),
                lambda texts: eng.early.reject(texts, lang, voice),
            )
        try:
            entry = run()
        finally:
            g.speech_hooks = None
        if voice is not None:
            eng.early.keep_only(entry["gi"], lang, voice)
        return entry

    # ---- pages ---------------------------------------------------------------------------
    @app.get("/app", response_class=HTMLResponse)
    def child_page() -> HTMLResponse:
        return HTMLResponse(page.read_bytes(), headers={"Cache-Control": "no-cache"})

    @app.get("/app/sw.js")
    def service_worker() -> FileResponse:
        return FileResponse(
            static / "sw.js",
            media_type="text/javascript",
            headers={"Cache-Control": "no-cache", "Service-Worker-Allowed": "/"},
        )

    @app.get("/app/manifest.webmanifest")
    def app_manifest() -> JSONResponse:
        icon = "/companion-art/icon/gi-app-icon-v2.png"
        body = {
            "name": strings["en"]["app_title"],
            "short_name": strings["en"]["app_title"],
            "start_url": "/app",
            "scope": "/app",
            "display": "standalone",
            "orientation": "any",
            "background_color": "#f6efe4",
            "theme_color": "#6f4a33",
            "icons": [
                {"src": icon, "sizes": "1024x1024", "type": "image/png", "purpose": "any"},
                {
                    "src": "/companion-art/icon/gi-app-icon-v2-android.png",
                    "sizes": "1024x1024",
                    "type": "image/png",
                    "purpose": "maskable",
                },
            ],
        }
        return JSONResponse(body, media_type="application/manifest+json")

    app.mount("/app/static", StaticFiles(directory=static), name="app-static")

    @app.get("/app/api/boot")
    def boot() -> dict[str, Any]:
        cues = {k: eng.pip_cues.get(k) for k in ("wake", "tap", "goodbye", "reactions")}
        return {
            "languages": [lang.value for lang in Language],
            "strings": strings,
            "topics": [
                {"id": t["id"], "image": t["image"], "mat": t.get("mat")} for t in topic_list
            ],
            "mats": mats,
            "colours": config.COLOURS,
            "animals": list(config.ANIMALS),
            "age_bands": list(pg_config.AGE_BANDS),
            "voices": list(pg_config.VOICES),
            "tts": {lang: s[0]["id"] for lang, s in pg_config.TTS_VOICES.items()},
            "cues": cues | {"touch_hint": {k: v["touch_me"] for k, v in strings.items()}},
            "profiles": [p.public() for p in profiles.all()],
            "gate": {"hold_s": config.GATE_HOLD_S, "sum_max": config.GATE_SUM_MAX},
            "sounds": sounds,
            "speech_languages": list(config.SPEECH_LANGUAGES),
        }

    # ---- a child's sitting ---------------------------------------------------------------
    @app.post("/app/api/start")
    def start(body: Start) -> dict[str, Any]:
        p = profile(body.profile_id)
        if (current := now.get("s")) is not None:
            eng.after_reply.settle(current.gi)  # an open sitting's teaching is kept
        eng.after_reply.quiesce()  # an earlier sitting's work saved before the GI is read

        def run() -> dict[str, Any]:
            g, existed = open_gi(p)
            if existed:
                g.catch_up(eng.clock())
            items = live_items(g)
            eng.activity.sitting = True
            now["s"] = Sitting(
                profile=p,
                gi=g,
                started_at=g.clock.now(),
                stage_at_start=companion.growth(g.brain())["stage"],
            )
            return {
                "profile": p.public(),
                "conditions": p.conditions.model_dump(exclude={"voice"}),
                "first_time": not p.met,
                "returning": bool(items),
                "growth": companion.growth(g.brain()),
            }

        return eng.act(run)

    @app.post("/app/api/met")
    def met() -> dict[str, Any]:
        s = sitting()
        s.profile = profiles.update(s.profile.id, met=True)
        return {"met": True}

    @app.post("/app/api/welcome")
    def welcome(body: Speak, background: BackgroundTasks) -> dict[str, Any]:
        def run() -> dict[str, Any]:
            s = sitting()
            g = s.gi
            before = [i for i in live_items(g) if i.created_at < s.started_at]
            last = before[-config.RETURN_RECALL_ITEMS :]
            if not last:
                return reply(g, None)
            prompt = strings[g.lang.value]["prompt_return"]
            cue = " ".join(i.claim for i in last)
            return reply(g, spoken(g, body.speak_voice, lambda: g.moment("welcome", prompt, cue)))

        out = eng.act(run)
        if (s := now.get("s")) is not None:
            eng.after_reply.schedule(background, s.gi)  # the shadow check, after the reply
        return out

    @app.post("/app/api/topic")
    def topic(body: TopicIn) -> dict[str, Any]:
        found = [t for t in topic_list if t["id"] == body.topic]
        if not found:
            raise HTTPException(404, "no such topic")

        def run() -> dict[str, Any]:
            s = sitting()
            s.gi.set_pack(found[0].get("pack"))
            s.gi.save()
            s.topic, s.teach_turns = body.topic, 0
            return {"topic": body.topic}

        return eng.act(run)

    def keep_snapshot(s: Sitting, data_url: str | None) -> str | None:
        if not data_url:
            return None
        try:
            png = snapshot_png(data_url)
        except ValueError as e:
            raise HTTPException(422, f"mat snapshot: {e}") from e
        folder = root / s.profile.gi_id / config.MAT_DIR_NAME
        folder.mkdir(parents=True, exist_ok=True)
        name = f"{len(s.gi.meta.history)}.png"
        (folder / name).write_bytes(png)
        return name

    @app.post("/app/api/teach")
    def teach(body: TeachIn, background: BackgroundTasks) -> dict[str, Any]:
        def run() -> dict[str, Any]:
            s = sitting()
            g = s.gi
            shown = keep_snapshot(s, body.mat.snapshot if body.mat else None)
            entry = spoken(g, body.speak_voice, lambda: g.teach(body.text))
            # The app's own notes on the turn: its topic, and the mat the child showed.
            entry["app"] = {"topic": s.topic} | ({"mat": shown} if shown else {})
            g.save()
            # A teaching turn: items stored, or Pip's question after a teaching whose
            # extraction is still running.
            asked = entry["details"].get("backend") == f"{FAST_PREFIX}{voice_config.FAST_QUESTION}"
            if asked or any(c.get("item_id") for c in entry["extracted"]):
                s.teach_turns += 1
            due = (
                g.pack is not None
                and s.teach_turns >= config.CHECK_AFTER_TEACH_TURNS
                and bool(live_items(g))
            )
            return reply(g, entry) | {"check_due": due}

        out = eng.act(run)
        eng.after_reply.schedule(background, now["s"].gi)  # the pack judge, after the reply
        return out

    @app.post("/app/api/check")
    def check(body: Speak, background: BackgroundTasks) -> dict[str, Any]:
        def run() -> dict[str, Any]:
            s = sitting()
            g = s.gi
            if g.pack is None:
                raise HTTPException(409, "this topic has no checks")
            entry = spoken(g, body.speak_voice, lambda: g.quiz())
            s.teach_turns, s.last_check = 0, entry["question_id"]
            claims = [x for x in entry["details"]["sentences"] if x["type"] == "claim"]
            # The question and Pip's own answer only: the grade and the answer key stay in
            # the log (system side) and never reach the child's screen.
            return reply(g, entry) | {"question": entry["child"], "has_claims": bool(claims)}

        out = eng.act(run)
        eng.after_reply.schedule(background, now["s"].gi)  # grading, after the reply
        return out

    @app.get("/app/api/growth")
    def growth() -> dict[str, Any]:
        """Pip's growth once the last turn has settled (its extraction stored)."""

        if (s := now.get("s")) is not None:
            eng.after_reply.settle(s.gi)  # without the lock: the next turn need not wait

        def run() -> dict[str, Any]:
            g = sitting().gi
            g.settle(wait=False)
            return {"growth": companion.growth(g.brain())}

        return eng.act(run)

    @app.get("/app/api/mat/{name}")
    def mat_snapshot(name: str) -> FileResponse:
        """A snapshot of the current child's mat (only that child's, only on this computer)."""
        s = sitting()
        if not MAT_NAME.match(name):
            raise HTTPException(404, "no such snapshot")
        path = root / s.profile.gi_id / config.MAT_DIR_NAME / name
        if not path.is_file():
            raise HTTPException(404, "no such snapshot")
        return FileResponse(path, media_type="image/png", headers={"Cache-Control": "no-store"})

    notebook_words = nb.NotebookWords.load()

    def origins(g: PlaygroundGI) -> dict[str, dict[str, Any]]:
        """Each memory item's topic and mat snapshot, from the app's notes on its turn."""
        out: dict[str, dict[str, Any]] = {}
        for h in g.meta.history:
            note = h.get("app")
            if not note:
                continue
            mat = note.get("mat")
            for x in h.get("extracted") or []:
                if x.get("item_id"):
                    out[x["item_id"]] = {
                        "topic": note.get("topic"),
                        "snapshot": f"/app/api/mat/{mat}" if mat else None,
                    }
        return out

    @app.get("/app/api/notebook")
    def notebook() -> dict[str, Any]:
        """Pip's notebook page: from Pip's memory (the child's words, recall strength,
        corrections) and, after the child's own question, Pip trying the child's rule on it.
        A check's question comes from a pack, so a check is never drawn."""

        if (s := now.get("s")) is not None:
            eng.after_reply.settle(s.gi)

        def run() -> dict[str, Any]:
            s = sitting()
            if not s.profile.conditions.notebook:
                return {"notebook": None}
            g = s.gi
            g.settle(wait=False)
            brain = g.brain()
            last = g.meta.history[-1] if g.meta.history else None
            tried = None
            if last is not None and last["kind"] == "teach" and "?" in last["child"]:
                cited = {
                    i
                    for x in last.get("details", {}).get("sentences", [])
                    if x["type"] == "claim"
                    for i in x["memory_ids"]
                }
                if cited:
                    said = " ".join(
                        x["text"] for x in last["details"]["sentences"] if x["type"] == "claim"
                    )
                    taught = [b["child_words"] for b in brain if b["id"] in cited]
                    tried = (last["child"], said, taught)
            page = nb.page(brain, g.lang.value, notebook_words, tried, origins(g))
            return {"notebook": page}

        return eng.act(run)

    @app.post("/app/api/check/answer")
    def check_answer(body: CheckAnswer) -> dict[str, Any]:
        def run() -> dict[str, Any]:
            s = sitting()
            g = s.gi
            g.events.append(
                EventKind.QUIZ_ANSWER,
                {"answer_kind": "child_check", "question_id": s.last_check, "answer": body.answer},
                agent_id=g.agent_id,
                session_id=g.session.session_id,
            )
            g.save()
            return {"line": "say_check_thanks" if body.answer == "yes" else "say_check_teach"}

        return eng.act(run)

    @app.post("/app/api/finish")
    def finish(body: Speak) -> dict[str, Any]:
        if (current := now.get("s")) is not None:
            eng.after_reply.settle(current.gi)  # today's items, waited for without the lock

        def run() -> dict[str, Any]:
            s = sitting()
            g = s.gi
            g.settle()  # the last teaching's items are today's too
            # Today's items in the order they were taught; the recap is built from them word
            # for word, no model (voice/recap.py).
            today = [
                i
                for i in g.memory.items(g.agent_id)
                if i.status != Status.SUPERSEDED and i.created_at >= s.started_at
            ]
            prompt = strings[g.lang.value]["prompt_recap"]
            entry = spoken(g, body.speak_voice, lambda: g.recap(today, prompt))
            g.save()
            out = reply(g, entry)
            out["grew"] = out["growth"]["stage"] > s.stage_at_start
            now.pop("s", None)
            eng.activity.sitting = False
            return out

        return eng.act(run)

    @app.post("/app/api/language")
    def language(body: LanguageIn) -> dict[str, Any]:
        # The GI is read back from disk: everything it was still storing is saved first.
        if (current := now.get("s")) is not None:
            eng.after_reply.settle(current.gi)
        eng.after_reply.quiesce()

        def run() -> dict[str, Any]:
            s = sitting()
            s.profile = profiles.update(s.profile.id, language=body.language)
            s.gi.settle()
            s.gi.save()
            gi_dir = root / s.profile.gi_id
            meta = PlaygroundGI.read_meta(gi_dir)
            meta.settings = settings_for(s.profile, meta.settings)
            s.gi = build(meta, PlaygroundGI.read_store(gi_dir))
            if s.topic:
                found = [t for t in topic_list if t["id"] == s.topic]
                s.gi.set_pack(found[0].get("pack") if found else None)
            s.gi.save()
            return {"language": body.language.value}

        return eng.act(run)

    @app.post("/app/api/reactions")
    def reaction(body: ReactionIn) -> dict[str, Any]:
        s = now.get("s")
        with eng.lock:
            return eng.reaction_log.record(body, s.gi if s else None)

    # ---- talking to Pip ------------------------------------------------------------------
    # One utterance as 16 kHz mono WAV, held in memory for one transcription on our own server
    # and dropped: never stored, never logged, never sent elsewhere. Only the text comes back,
    # into the child's text box; it becomes teaching only when the child sends it.
    @app.post("/app/api/listen")
    async def hear(request: Request) -> dict[str, Any]:
        s = sitting()
        p, lang = s.profile, s.profile.language.value
        if not (p.conditions.speech_input and p.consent is not None):
            raise HTTPException(403, "talking to Pip is off for this child")
        if lang not in config.SPEECH_LANGUAGES:
            raise HTTPException(403, f"talking to Pip is not on in {lang} yet")
        audio = await request.body()
        if len(audio) > config.LISTEN_MAX_BYTES:
            raise HTTPException(413, "too long")
        try:
            check_wav(audio)
        except ListenError as e:
            raise HTTPException(422, str(e)) from e
        try:
            heard = await run_in_threadpool(eng.transcribe, audio, lang)
        except ListenError as e:
            raise HTTPException(503, "listening offline") from e
        finally:
            del audio
        return {"text": heard.text}

    # ---- grown-ups -----------------------------------------------------------------------
    @app.get("/app/api/grownup/status")
    def status() -> dict[str, Any]:
        """For grown-ups only: are Pip's voice and listening servers answering, and does any
        child need them (our voice for Pip's words; listening for talking to Pip)."""
        kids = profiles.all()
        needed = {
            "voice": any(p.conditions.voice == "local" for p in kids),
            "listening": any(p.conditions.speech_input for p in kids),
        }
        return {
            k: {"up": bool(v["up"]), "needed": needed.get(k, False), "note": v.get("note", "")}
            for k, v in eng.server_status().items()
        }

    @app.get("/app/api/grownup/profiles")
    def all_profiles() -> list[dict[str, Any]]:
        return [p.model_dump(mode="json") for p in profiles.all()]

    @app.post("/app/api/grownup/profiles")
    def add_profile(body: ProfileIn) -> dict[str, Any]:
        try:
            return profiles.create(body, eng.clock()).model_dump(mode="json")
        except ProfileError as e:
            raise HTTPException(400, str(e)) from e

    @app.patch("/app/api/grownup/profiles/{pid}")
    def edit_profile(pid: str, body: ProfileIn) -> dict[str, Any]:
        profile(pid)

        def run() -> dict[str, Any]:
            p = profiles.update(pid, body)
            s = now.get("s")
            if s is not None and s.profile.id == pid:
                s.profile = p
                s.gi.meta.settings.child_reactions = p.conditions.child_reactions
                s.gi.set_voice(p.conditions.voice)
                s.gi.save()
            return p.model_dump(mode="json")

        try:
            return eng.act(run)
        except ProfileError as e:
            raise HTTPException(400, str(e)) from e

    @app.delete("/app/api/grownup/profiles/{pid}")
    def delete_profile(pid: str) -> dict[str, Any]:
        p = profile(pid)

        def run() -> dict[str, Any]:
            s = now.get("s")
            if s is not None and s.profile.id == pid:
                now.pop("s", None)
            profiles.delete(pid)
            gi_dir = (root / p.gi_id).resolve()
            if gi_dir.parent == root.resolve() and gi_dir.is_dir():
                shutil.rmtree(gi_dir)
            return {"deleted": pid}

        return eng.act(run)

    def child_log(p: Profile) -> tuple[Meta, list[dict[str, Any]]]:
        gi_dir = root / p.gi_id
        if not (gi_dir / pg_config.META_FILE).is_file():
            raise HTTPException(404, "nothing recorded for this child yet")
        meta = PlaygroundGI.read_meta(gi_dir)
        events = [dict(e) for e in PlaygroundGI.read_store(gi_dir).events()]
        return meta, events

    def shadow_rows(p: Profile) -> list[dict[str, Any]]:
        return PlaygroundGI.read_shadow_report(root / p.gi_id)

    @app.get("/app/api/grownup/shadow")
    def shadow_report() -> dict[str, Any]:
        """The team's report (pilot): every sentence code settled that the verify model,
        re-checking it after the reply, would have typed otherwise or blocked."""
        eng.after_reply.quiesce()  # every reply's shadow check done
        with eng.lock:
            rows = [{"profile_id": p.id} | r for p in profiles.all() for r in shadow_rows(p)]
        return {
            "disagreements": rows,
            "would_block": sum(bool(r["would_block"]) for r in rows),
            "kind_differs": sum(bool(r["kind_differs"]) for r in rows),
        }

    @app.get("/app/api/grownup/profiles/{pid}/sessions")
    def sessions(pid: str) -> list[dict[str, Any]]:
        p = profile(pid)
        if not (root / p.gi_id / pg_config.META_FILE).is_file():
            return []
        with eng.lock:
            _, events = child_log(p)
        out: dict[str, dict[str, Any]] = {}
        for e in events:
            sid = e.get("session_id")
            if sid:
                s = out.setdefault(sid, {"session_id": sid, "started": e["ts"], "events": 0})
                s["events"] += 1
        return list(out.values())

    @app.get("/app/api/grownup/profiles/{pid}/export")
    def export(
        pid: str, session: str | None = Query(None, pattern=r"^[A-Za-z0-9_-]{1,40}$")
    ) -> Response:
        """A child's log for research: the GI's turns and its append-only event log, keyed by
        the profile id and the GI id. The nickname is left out."""
        p = profile(pid)
        eng.after_reply.quiesce()  # the log complete: work after the last reply included
        with eng.lock:
            meta, events = child_log(p)
        if session is not None:
            events = [e for e in events if e.get("session_id") == session]
        body = {
            "profile_id": p.id,
            "gi_id": p.gi_id,
            "exported_at": eng.clock().isoformat(),
            "session": session,
            "language": p.language.value,
            "age_band": p.age_band,
            "consent": p.consent.model_dump(mode="json") if p.consent else None,
            "conditions": p.conditions.model_dump(),
            "settings": meta.settings.model_dump(mode="json"),
            "history": meta.history if session is None else [],
            "events": events,
            "shadow_disagreements": [
                r for r in shadow_rows(p) if session is None or r["session_id"] == session
            ],
        }
        name = f"{p.gi_id}{'-' + session if session else ''}-log.json"
        return Response(
            json.dumps(body, ensure_ascii=False, indent=1),
            media_type="application/json",
            headers={"Content-Disposition": f'attachment; filename="{name}"'},
        )
