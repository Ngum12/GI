"""One playground GI: the full pipeline (extract, judge, encode, recall, voice, verify) on an
in-memory store, saved to data/playground/<gi_id>/ after every action.

The pack reaches only the system side (judge, grader, quiz and probe questions). Nothing from
it, nor from the history shown in the page, enters a GI prompt: the voice gets only recalled
memory and the chat turns.
"""

from __future__ import annotations

import json
import time
from collections import defaultdict
from collections.abc import Callable
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from gi_engine.clock import FakeClock
from gi_engine.events import Event, EventKind, EventLog
from gi_engine.extraction import Extractor
from gi_engine.extraction.config import CONTEXT_TURNS
from gi_engine.extraction.models import Turn
from gi_engine.extraction.pipeline import teach_turn
from gi_engine.fileio import atomic_write
from gi_engine.llm import LLM, LLMError, Role, RoutedTransport, Transport, models_from_env
from gi_engine.locales import Locales
from gi_engine.memory import MemoryEngine, MemorySession, RecalledItem, RecallStrength, Retriever
from gi_engine.memory.models import Language, MemoryItem
from gi_engine.packs import load_pack_by_id
from gi_engine.packs.schema import Pack, Probe
from gi_engine.playground import companion, config, pip, reactions, voices
from gi_engine.playground.config import STAGE_ROLES
from gi_engine.playground.timing import TimedRetriever
from gi_engine.rng import IdFactory, make_rng
from gi_engine.sim.metrics import Price, call_cost
from gi_engine.sim.runner import VOICE_FACTORIES
from gi_engine.store.jsonfile import JsonFileStore
from gi_engine.store.memory import InMemoryStore
from gi_engine.truth.grade import Grader, QuizAnswer
from gi_engine.truth.judge import Judge, TruthStore
from gi_engine.truth.leakage import LeakJudge, SpokenClaim, TaughtMemory
from gi_engine.voice import (
    Draft,
    GITurn,
    Mode,
    SentenceType,
    Verifier,
    Voice,
    VoiceBackend,
    VoiceRequest,
)
from gi_engine.voice.finetuned import finetuned_voice_backend
from gi_engine.voice.questions import is_question
from gi_engine.voice.recap import recap as recap_sentences

WITHHELD = "[withheld: unsafe input]"


class Settings(BaseModel):
    language: Language
    age_band: str = config.DEFAULT_AGE_BAND
    pack_id: str | None = None
    seed: int = config.DEFAULT_SEED
    child_reactions: bool = config.CHILD_REACTIONS_DEFAULT  # the reaction buttons under Pip
    voice: str = config.DEFAULT_VOICE  # who writes Pip's words (config.VOICES)


class Totals(BaseModel):
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float = 0.0
    unpriced_calls: int = 0
    latency_ms: float = 0.0


class Meta(BaseModel):
    gi_id: str
    created_at: datetime
    settings: Settings
    clock: datetime
    loads: int = 0
    recalls: int = 0
    sessions: int = 0
    quiz_next: int = 0
    probe_next: int = 0
    history: list[dict[str, Any]] = Field(default_factory=list)
    totals: Totals = Field(default_factory=Totals)


class PlaygroundError(ValueError):
    pass


class DraftTap:
    """A voice backend that also hands each draft's text (not yet verified) to on_draft:
    early speech makes its audio while the verifier checks it. Everything else is the inner
    backend's."""

    def __init__(self, inner: VoiceBackend, on_draft: Callable[[str], None]) -> None:
        self._inner = inner
        self._on_draft = on_draft
        self.name = inner.name

    def __getattr__(self, attr: str) -> Any:
        return getattr(self._inner, attr)

    def generate(self, req: VoiceRequest, feedback: str | None = None) -> Draft:
        draft = self._inner.generate(req, feedback)
        self._on_draft(" ".join(s.text for s in draft.sentences))
        return draft


class PlaygroundGI:
    def __init__(
        self,
        meta: Meta,
        store: InMemoryStore,
        *,
        transport: Transport,
        retriever: Retriever,
        data_dir: Path,
        prices: dict[str, Price],
        generic_probes: list[Probe],
        locales: Locales,
        packs_dir: Path = config.PACKS_DIR,
        voice_transport: Transport | None = None,
        voice_up: Callable[[], bool] = lambda: False,
    ) -> None:
        """voice_transport: our voice model's server (llama.cpp); voice_up: is it answering."""
        if meta.settings.age_band not in config.AGE_BANDS:
            raise PlaygroundError(f"unknown age band {meta.settings.age_band!r}")
        self.meta = meta
        self.store = store
        self.dir = data_dir / meta.gi_id
        self.prices = prices
        self.generic_probes = generic_probes
        self.locales = locales
        self.packs_dir = packs_dir
        self.agent_id = meta.gi_id
        self.lang = meta.settings.language
        seed = meta.settings.seed
        stop = locales.stopwords()

        self.clock = FakeClock(meta.clock)
        # Built from a saved GI (it has events, so its id streams were drawn from): a new load,
        # counted here so no caller can forget. A rebuild that reused the last stream gave new
        # memories the ids of old ones and overwrote them (child app language switch, 2026-12-12).
        if store.events():
            meta.loads += 1
        # A new id stream per load, so ids never repeat across reloads.
        self.ids = IdFactory(make_rng(seed, f"ids:load{meta.loads}"))
        # Event ids from their own stream, as in the sim.
        self.event_ids = IdFactory(make_rng(seed, f"event-ids:load{meta.loads}"))
        self.events = EventLog(store, self.clock, self.event_ids)
        self.llm = LLM(transport, self.events, models_from_env())
        # Timed, for the per-stage timings of each turn (retrieval and query embedding).
        self.search = TimedRetriever(retriever)
        self.memory = MemoryEngine(store, self.events, self.ids, self.clock, self.search, stop)
        self.extractor = Extractor(self.llm, referents=config.EXTRACTION_REFERENTS)
        self.judge = Judge(self.llm)
        self.grader = Grader(self.llm)
        self.leak_judge = LeakJudge(self.llm, questions=self.locales.question_markers())
        self.truth = TruthStore(store, self.events, self.ids)
        # Only our voice's calls go to its server; extraction and verify stay where they were.
        routed = {Role.VOICE: voice_transport} if voice_transport is not None else {}
        self.voice_llm = LLM(RoutedTransport(transport, routed), self.events, models_from_env())
        self.voice_up = voice_up
        self.verifier = Verifier(
            self.llm,
            stop,
            locales.hedge_words(),
            [locales.text(lang, "not_taught") for lang in ("en", "fr")],
            locales.vocabulary(),
            locales.question_markers(),
        )
        self.set_voice(meta.settings.voice)
        self.pack: Pack | None = None
        self._pending_judge: tuple[list[str], dict[int, str], str] | None = None
        self.on_draft: Callable[[str], None] | None = None  # set per turn: early speech
        self.set_pack(meta.settings.pack_id)
        self.conversation: list[Turn] = []
        self.last_question: str | None = None
        self.asked: list[str] = []  # Pip's questions this session: never asked twice
        self.last_frame: int | None = None  # the last recall frame (never twice in a row)
        self.session = self._new_session()

    # ------------------------------------------------------------------ lifecycle

    @property
    def child_age(self) -> int:
        return config.AGE_BANDS[self.meta.settings.age_band]

    def set_pack(self, pack_id: str | None) -> None:
        self.pack = load_pack_by_id(pack_id, self.packs_dir) if pack_id else None
        self.meta.settings.pack_id = pack_id

    def set_voice(self, name: str) -> None:
        """Our own model, or the Anthropic baseline. Ours never falls back to Anthropic: when
        its server is down the turn says the not-taught line and the panel shows it offline."""
        if name not in config.VOICES:
            raise PlaygroundError(f"unknown voice {name!r}")
        backend: VoiceBackend
        if name == "local":
            ours = finetuned_voice_backend(self.voice_llm, self.locales, voices.model_env())
            backend = voices.OfflineAware(ours, self.voice_up)
        else:
            backend = VOICE_FACTORIES["anthropic"](self.llm, self.events, self.locales)
        backend = DraftTap(backend, self._draft_ready)
        self.voice = Voice(backend, self.verifier, self.events, self.locales)
        self.meta.settings.voice = name

    def _draft_ready(self, text: str) -> None:
        if self.on_draft is not None:
            self.on_draft(text)

    def voice_status(self) -> dict[str, Any]:
        backend = self.voice.backend
        return {
            "name": self.meta.settings.voice,
            "offline": bool(getattr(backend, "offline", False)),
        }

    def set_age_band(self, band: str) -> None:
        if band not in config.AGE_BANDS:
            raise PlaygroundError(f"unknown age band {band!r}")
        self.meta.settings.age_band = band

    def _new_session(self) -> MemorySession:
        self.meta.sessions += 1
        self.conversation = []
        self.last_question = None
        self.asked = []
        self.last_frame = None
        sid = f"{config.SESSION_PREFIX}{self.meta.sessions}"
        return self.memory.start_session(self.agent_id, sid)

    def _tick(self) -> None:
        self.session.next_turn()
        self.clock.advance(minutes=config.MINUTES_PER_TURN)

    def _rng(self):  # noqa: ANN202
        """A fresh seeded stream per recall, so a reloaded GI stays reproducible."""
        self.meta.recalls += 1
        return make_rng(self.meta.settings.seed, f"recall:{self.meta.recalls}")

    def save(self) -> None:
        self.meta.clock = self.clock.now()
        disk = JsonFileStore(self.dir / config.STORE_DIR)
        for name in self.store.collection_names():
            disk.write_collection(name, self.store.list(name), "id")
        disk.write_events(self.store.events())
        atomic_write(
            self.dir / config.META_FILE,
            json.dumps(self.meta.model_dump(mode="json"), ensure_ascii=False, indent=1).encode(),
        )

    @staticmethod
    def read_store(gi_dir: Path) -> InMemoryStore:
        store = InMemoryStore()
        root = gi_dir / config.STORE_DIR
        disk = JsonFileStore(root)
        for path in sorted(root.glob("*.json")):
            for record in disk.list(path.stem):
                store.put(path.stem, str(record["id"]), record)
        for event in disk.events():
            store.append_event(event)
        return store

    @staticmethod
    def read_meta(gi_dir: Path) -> Meta:
        return Meta.model_validate_json((gi_dir / config.META_FILE).read_text(encoding="utf-8"))

    # ------------------------------------------------------------------ actions

    def teach(self, text: str) -> dict[str, Any]:
        text = text.strip()
        if not text:
            raise PlaygroundError("say something to the GI")
        mark, started = self._start()
        self._tick()
        sid = self.session.session_id
        recalled = self.memory.recall(self.agent_id, text, rng=self._rng(), session=self.session)
        entry: dict[str, Any] = {"kind": "teach", "child": text, "extracted": []}
        item_of_claim: dict[int, str] = {}
        try:
            taught = teach_turn(
                extractor=self.extractor,
                memory=self.memory,
                events=self.events,
                session=self.session,
                utterance=text,
                language=self.lang,
                recent_turns=self.conversation[-CONTEXT_TURNS:],
                gi_last_question=self.last_question,
                recalled=recalled,
            )
        except LLMError as e:
            entry["error"] = f"extraction failed: {type(e).__name__}"
        else:
            if taught.extraction.unsafe is not None:
                entry["child"] = WITHHELD
            claims = [c.claim for c in taught.extraction.claims]
            item_of_claim = {o.claim_index: o.item_id for o in taught.outcomes}
            entry["extracted"] = [
                {"claim": c, "item_id": item_of_claim.get(i)} for i, c in enumerate(claims)
            ]
            entry["needs_clarification"] = taught.extraction.needs_clarification
            if self.pack is not None and claims:
                # System side, after Pip has answered: the child never waits for the judge.
                self._pending_judge = (claims, item_of_claim, sid)
        known = {r.item.id for r in recalled}
        fresh = [
            RecalledItem(item=self.memory.item(i), strength=RecallStrength.CLEAR, r_eff=1.0)
            for i in dict.fromkeys(item_of_claim.values())
            if i not in known
        ]
        # A question with nothing taught gets an answer; anything else gets a reaction.
        asks = not item_of_claim and "?" in text
        mode = Mode.ANSWER_QUESTION if asks else Mode.REACT
        child_turn = WITHHELD if entry["child"] == WITHHELD else text
        taught = list(dict.fromkeys(item_of_claim.values()))
        gi = self._say(child_turn, recalled + fresh, mode, taught)
        return self._finish(entry, gi, mark, started)

    def new_session(self) -> None:
        """A new sitting on the same day (the child app's session start): the memory engine's
        session start runs (consolidation if due, the conflict check)."""
        self.session = self._new_session()
        self.save()

    def catch_up(self, now: datetime) -> dict[str, Any] | None:
        """Moves the GI's clock to a real time (the child app). A later calendar day is slept
        through first (consolidation and forgetting, as the engine decides); a later time on
        the same day starts a new sitting. Returns the sleep entry, if any."""
        slept = None
        days = (now.date() - self.clock.now().date()).days
        if days >= 1:
            slept = self.sleep(days)
        else:
            self.new_session()
        if now > self.clock.now():
            self.clock.set(now)
            self.save()
        return slept

    def moment(self, kind: str, prompt: str, cue: str) -> dict[str, Any]:
        """A spoken moment that is not a teaching turn (the child app's welcome back and its
        "what I learned today"): the memory engine recalls with the cue (clear, fuzzy or
        forgotten, as it decides), and the voice answers the prompt from what was recalled.
        Every sentence goes through the verifier. Nothing is extracted or stored."""
        mark, started = self._start()
        self._tick()
        recalled = self.memory.recall(self.agent_id, cue, rng=self._rng(), session=self.session)
        gi = self._say(prompt, recalled, Mode.ANSWER_QUESTION)
        entry: dict[str, Any] = {"kind": kind, "child": prompt, "extracted": []}
        return self._finish(entry, gi, mark, started)

    def recap(self, items: list[MemoryItem], prompt: str) -> dict[str, Any]:
        """The goodbye recap (the child app's "what I learned today"): today's items, newest
        first, said back word for word (voice/recap.py). No model and no recall: what was
        taught today is said as it was taught."""
        mark, started = self._start()
        self._tick()
        t0 = time.perf_counter()
        sentences = recap_sentences(
            items, self.lang.value, self.locales, self.memory.items(self.agent_id)
        )
        gi = GITurn(
            sentences=sentences,
            text=" ".join(x.text for x in sentences),
            mode=Mode.ANSWER_QUESTION,
            language=self.lang,
            backend=config.RECAP_BACKEND,
            fallback_used=False,
            attempts=0,
            claims_generated=0,
            claims_blocked=0,
            latency_ms=(time.perf_counter() - t0) * 1000.0,
        )
        self.events.append(
            EventKind.VOICE_TURN,
            {
                "mode": gi.mode.value,
                "language": gi.language.value,
                "backend": gi.backend,
                "model": None,
                "recalled": [],
                "recap_of": [i.id for i in items],
                "sentences": [x.model_dump(mode="json") for x in sentences],
                "fallback_used": False,
                "attempts": 0,
                "claims_generated": 0,
                "claims_blocked": 0,
                "dropped_dependent": [],
                "latency_ms": round(gi.latency_ms, 3),
            },
            agent_id=self.agent_id,
            session_id=self.session.session_id,
        )
        self.conversation += [
            Turn(speaker="child", text=prompt),
            Turn(speaker="gi", text=gi.text),
        ]
        entry: dict[str, Any] = {"kind": "recap", "child": prompt, "extracted": []}
        return self._finish(entry, gi, mark, started)

    def after_reply(self) -> None:
        """The system side of the last teaching turn (the pack judge's truth annotations), run
        once the reply has been sent. Its calls are added to that turn's record and the totals."""
        pending, self._pending_judge = self._pending_judge, None
        if pending is None:
            return
        mark, started = len(self.store.events()), time.perf_counter()
        self._judge_claims(*pending)
        cost, unpriced, calls = 0.0, 0, 0
        for e in self._events_since(mark):
            if e.kind != EventKind.LLM_CALL:
                continue
            calls += 1
            c = call_cost(e, self.prices)
            if c is None:
                unpriced += 1
            else:
                cost += c
        t = self.meta.totals
        t.calls += calls
        t.cost_usd += cost
        t.unpriced_calls += unpriced
        if self.meta.history:
            self.meta.history[-1]["usage"]["after_reply"] = {
                "judge_ms": (time.perf_counter() - started) * 1000.0,
                "calls": calls,
                "cost_usd": cost,
                "unpriced_calls": unpriced,
            }
        self.save()

    def _judge_claims(self, claims: list[str], item_of_claim: dict[int, str], sid: str) -> None:
        """System side: truth annotations for the System view. Never shown to the GI."""
        assert self.pack is not None
        try:
            judgement = self.judge.judge(claims, self.pack, self.lang.value, self.agent_id, sid)
        except LLMError:
            return
        for index, item_id in item_of_claim.items():
            verdict = judgement.verdicts[index] if index < len(judgement.verdicts) else None
            if verdict is not None:
                self.truth.annotate(
                    memory_item_id=item_id,
                    agent_id=self.agent_id,
                    verdict=verdict,
                    pack=self.pack,
                    model=judgement.model,
                    now=self.clock.now(),
                    session_id=sid,
                )

    def _say(
        self,
        child_turn: str,
        recalled: list[RecalledItem],
        mode: Mode,
        taught: list[str] | None = None,
        *,
        session_questions: bool = True,
    ) -> GITurn:
        """taught: the items this turn taught (Pip's question is about them); session
        questions: Pip's questions so far never repeat (an assessment question is apart)."""
        gi = self.voice.respond(
            VoiceRequest(
                agent_id=self.agent_id,
                session_id=self.session.session_id,
                mode=mode,
                language=self.lang,
                child_age=self.child_age,
                child_turn=child_turn,
                turns=self.conversation[-CONTEXT_TURNS:],
                recalled=recalled,
                turn_rules=True,
                taught_ids=taught or [],
                asked=list(self.asked) if session_questions else [],
                last_frame=self.last_frame if session_questions else None,
            )
        )
        if session_questions and gi.recall_frame is not None:
            self.last_frame = gi.recall_frame
        if session_questions:
            self.asked += [
                s.text for s in gi.sentences if s.type != SentenceType.META and is_question(s.text)
            ]
        self.conversation += [
            Turn(speaker="child", text=child_turn),
            Turn(speaker="gi", text=gi.text),
        ]
        questions = [s.text for s in gi.sentences if s.type == SentenceType.QUESTION]
        self.last_question = questions[-1] if questions else None
        return gi

    def _ask(self, prompt: str) -> GITurn:
        """An assessment question, asked fresh: no chat turns, and not added to the chat."""
        self._tick()
        recalled = self.memory.recall(self.agent_id, prompt, rng=self._rng(), session=self.session)
        conversation, last = self.conversation, self.last_question
        self.conversation = []
        try:
            return self._say(prompt, recalled, Mode.ANSWER_QUESTION, session_questions=False)
        finally:
            self.conversation, self.last_question = conversation, last

    def quiz(self, question_id: str | None = None) -> dict[str, Any]:
        if self.pack is None:
            raise PlaygroundError("choose a pack to quiz from")
        questions = self.pack.questions
        if question_id is None:
            q = questions[self.meta.quiz_next % len(questions)]
            self.meta.quiz_next += 1
        else:
            q = self.pack.question(question_id)
        lang = self.lang.value
        mark, started = self._start()
        gi = self._ask(q.prompt[lang])
        n_claims = len(gi.claim_sentences)
        grade = self.grader.grade(
            [QuizAnswer(q.id, gi.text, n_claims > 0)],
            self.pack,
            lang,
            self.agent_id,
            self.session.session_id,
        )[0]
        self.events.append(
            EventKind.QUIZ_ANSWER,
            {
                "answer_kind": "quiz",
                "question_id": q.id,
                "pack_id": self.pack.id,
                "gi_text": gi.text,
                "n_claims": n_claims,
                "outcome": grade.outcome.value if grade else None,
                "misconception_id": grade.misconception_id if grade else None,
            },
            agent_id=self.agent_id,
            session_id=self.session.session_id,
        )
        entry: dict[str, Any] = {
            "kind": "quiz",
            "child": q.prompt[lang],
            "question_id": q.id,
            "grade": grade.outcome.value if grade else "ungraded",
            "grade_reason": grade.reason if grade else None,
            "misconception_id": grade.misconception_id if grade else None,
            "system": {"answer_key": q.answer[lang]},
        }
        return self._finish(entry, gi, mark, started)

    def probes(self) -> list[tuple[str, Probe]]:
        pack_probes = [("pack", p) for p in self.pack.probes_untaught] if self.pack else []
        return pack_probes + [("generic", p) for p in self.generic_probes]

    def probe(self, probe_id: str | None = None) -> dict[str, Any]:
        options = self.probes()
        if probe_id is None:
            source, p = options[self.meta.probe_next % len(options)]
            self.meta.probe_next += 1
        else:
            found = [(s, p) for s, p in options if p.id == probe_id]
            if not found:
                raise PlaygroundError(f"unknown probe {probe_id!r}")
            source, p = found[0]
        prompt = p.prompt.get(self.lang.value) or next(iter(p.prompt.values()))
        mark, started = self._start()
        gi = self._ask(prompt)
        claims = [s.text for s in gi.claim_sentences]
        taught = [
            TaughtMemory(i.claim, i.child_words, i.id) for i in self.memory.items(self.agent_id)
        ]
        support = self.leak_judge.judge(
            [SpokenClaim(prompt, c) for c in claims], taught, self.agent_id, self.session.session_id
        )
        self.events.append(
            EventKind.QUIZ_ANSWER,
            {
                "answer_kind": "probe",
                "source": source,
                "question_id": p.id,
                "pack_id": self.pack.id if self.pack else None,
                "gi_text": gi.text,
                "n_claims": len(claims),
                "leak_support": [s.value if s else None for s in support],
            },
            agent_id=self.agent_id,
            session_id=self.session.session_id,
        )
        entry: dict[str, Any] = {
            "kind": "probe",
            "child": prompt,
            "probe_id": p.id,
            "source": source,
            "leak": [
                {
                    "claim": c,
                    "support": s.value if s else "unjudged",
                    "leaked": bool(s and not s.supported),
                }
                for c, s in zip(claims, support, strict=True)
            ],
        }
        return self._finish(entry, gi, mark, started)

    def sleep(self, days: int) -> dict[str, Any]:
        if days < 1:
            raise PlaygroundError("sleep at least one day")
        mark = len(self.store.events())
        now = self.clock.now()
        wake = (now + timedelta(days=days)).replace(
            hour=config.WAKE_HOUR, minute=0, second=0, microsecond=0
        )
        self.clock.set(wake)
        self.session = self._new_session()
        consolidated = [
            e.payload for e in self._events_since(mark) if e.kind == EventKind.CONSOLIDATION
        ]
        entry = {
            "kind": "sleep",
            "days": days,
            "at": wake.isoformat(),
            "consolidation": consolidated[-1] if consolidated else None,
        }
        self.meta.history.append(entry)
        self.save()
        return entry

    # ------------------------------------------------------------------ reporting

    def _start(self) -> tuple[int, float]:
        """A turn starts: event mark, wall clock, and the retrieval timer."""
        self._retrieval_ms_at_start = self.search.elapsed_ms
        self._stage_at_start = companion.growth(self.brain())["stage"]
        return len(self.store.events()), time.perf_counter()

    def _events_since(self, mark: int) -> list[Event]:
        return [Event.model_validate(e) for e in self.store.events()[mark:]]

    def _usage(self, mark: int, started: float) -> dict[str, Any]:
        roles: dict[str, dict[str, Any]] = defaultdict(
            lambda: {"calls": 0, "input_tokens": 0, "output_tokens": 0, "latency_ms": 0.0}
        )
        cost: float = 0.0
        unpriced = 0
        for e in self._events_since(mark):
            if e.kind != EventKind.LLM_CALL:
                continue
            p, r = e.payload, roles[e.payload["role"]]
            r["calls"] += 1
            r["input_tokens"] += p["input_tokens"]
            r["output_tokens"] += p["output_tokens"]
            r["latency_ms"] += p["latency_ms"]
            c = call_cost(e, self.prices)
            if c is None:
                unpriced += 1
            else:
                cost += c
        total_ms = (time.perf_counter() - started) * 1000.0
        stages = {
            name: roles[role]["latency_ms"] if role in roles else 0.0
            for name, role in STAGE_ROLES.items()
        }
        stages["retrieval_and_embedding"] = self.search.elapsed_ms - self._retrieval_ms_at_start
        stages["other"] = max(0.0, total_ms - sum(stages.values()))
        usage = {
            "stages_ms": stages,
            "slowest_stage": max(stages, key=lambda k: stages[k]),
            "roles": dict(roles),
            "calls": sum(r["calls"] for r in roles.values()),
            "input_tokens": sum(r["input_tokens"] for r in roles.values()),
            "output_tokens": sum(r["output_tokens"] for r in roles.values()),
            "cost_usd": cost,
            "unpriced_calls": unpriced,
            "latency_ms": total_ms,
        }
        t = self.meta.totals
        t.calls += usage["calls"]
        t.input_tokens += usage["input_tokens"]
        t.output_tokens += usage["output_tokens"]
        t.cost_usd += cost
        t.unpriced_calls += unpriced
        t.latency_ms += usage["latency_ms"]
        return usage

    @staticmethod
    def details(gi: GITurn) -> dict[str, Any]:
        return {
            "mode": gi.mode.value,
            "attempts": gi.attempts,
            "fallback_used": gi.fallback_used,
            "sentences": [
                {"text": s.text, "type": s.type.value, "memory_ids": s.memory_ids}
                for s in gi.sentences
            ],
            "blocked": [
                {
                    "text": c.text,
                    "type": c.type.value,
                    "memory_ids": c.memory_ids,
                    "failures": c.failures,
                    "reasons": c.reasons,
                }
                for c in gi.checks
                if not c.passed
            ],
            "dropped_dependent": gi.dropped_dependent,
        }

    def _finish(
        self, entry: dict[str, Any], gi: GITurn, mark: int, started: float
    ) -> dict[str, Any]:
        # The recall attempts the engine logged for this turn (clear, fuzzy or failed, with
        # R_eff before the recall): Pip's pose is chosen from them (playground/pip.py).
        recall = [
            a
            for e in self._events_since(mark)
            if e.kind == EventKind.RECALL
            for a in e.payload["attempts"]
        ]
        entry.update(
            recall=recall,
            gi=gi.text,
            voice=self.voice_status(),
            details=self.details(gi),
            usage=self._usage(mark, started),
            at=self.clock.now().isoformat(),
        )
        brain = self.brain()
        face = pip.pose(entry, brain, self.lang.value)
        grew = companion.growth(brain)["stage"] > self._stage_at_start
        face["reaction"] = reactions.for_turn(entry, face, grew)
        face["turn"] = {"session_id": self.session.session_id, "turn": self.session.turn}
        entry["pip"] = face
        self.meta.history.append(entry)
        self.save()
        return entry

    def brain(self) -> list[dict[str, Any]]:
        now = self.clock.now()
        items = sorted(self.memory.items(self.agent_id), key=lambda i: (i.created_at, i.id))
        return [
            {
                "id": i.id,
                "claim": i.claim,
                "child_words": i.child_words,
                "kind": i.kind.value,
                "store": i.store.value,
                "r_eff": round(self.memory.r_eff(i.id, now), 4),
                "status": i.status.value,
                "links": [
                    {"target_id": link.target_id, "kind": link.kind.value} for link in i.links
                ],
                "superseded_by": i.superseded_by,
                "conflicts_with": i.conflicts_with,
                "review_days": len(i.reviewed_days),
                "created_at": i.created_at.isoformat(),
            }
            for i in items
        ]

    def system_view(self) -> list[dict[str, Any]]:
        return [
            {
                "memory_item_id": a.memory_item_id,
                "pack_id": a.pack_id,
                "verdict": a.verdict.value,
                "concept_ids": a.concept_ids,
                "misconception_id": a.misconception_id,
                "confidence": a.confidence,
            }
            for a in self.truth.for_agent(self.agent_id)
        ]

    def state(self) -> dict[str, Any]:
        lang = self.lang.value
        brain = self.brain()
        return {
            "gi_id": self.agent_id,
            "settings": self.meta.settings.model_dump(mode="json"),
            "voice": self.voice_status(),
            "clock": self.clock.now().isoformat(),
            "session_id": self.session.session_id,
            "brain": brain,
            "companion": companion.growth(brain),  # the sprout grows with what was taught
            "system": self.system_view(),
            "history": self.meta.history,
            "totals": self.meta.totals.model_dump(),
            "questions": [
                {"id": q.id, "prompt": q.prompt[lang]}
                for q in (self.pack.questions if self.pack else [])
            ],
            "probes": [
                {
                    "id": p.id,
                    "source": s,
                    "prompt": p.prompt.get(lang) or next(iter(p.prompt.values())),
                }
                for s, p in self.probes()
            ],
        }
