"""One playground GI: the full pipeline (extract, judge, encode, recall, voice, verify) on an
in-memory store, saved to data/playground/<gi_id>/ after every action.

The child app (fast=True) answers without waiting for extraction: the extraction call runs on
its own thread while Pip's reply is made, and its result is logged and encoded (the only memory
writes, on the caller's thread) when the turn settles. The next reply never waits for it: a turn
settles what has finished and goes on with memory as it is; the rest is stored when it is ready
(after the reply, or at an action that needs it, such as the recap). A reply that repeats a word
of the child's turn that memory does not hold waits for the extraction first, so unsafe input is
never said back. The pack judge and quiz grading run after the reply, their model calls without
the app's lock (take_system_work, run_system_work, apply_system_work).

The pack reaches only the system side (judge, grader, quiz and probe questions). Nothing from
it, nor from the history shown in the page, enters a GI prompt: the voice gets only recalled
memory and the chat turns.
"""

from __future__ import annotations

import json
import time
from collections import defaultdict
from collections.abc import Callable
from concurrent.futures import Future, ThreadPoolExecutor, wait
from contextlib import AbstractContextManager
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field

from gi_engine.clock import FakeClock
from gi_engine.events import Event, EventKind, EventLog, collect_events
from gi_engine.extraction import Extractor
from gi_engine.extraction.checks import looks_like_personal_data
from gi_engine.extraction.config import CONTEXT_TURNS
from gi_engine.extraction.models import ExtractionInput, ExtractionResult, MemoryRef, Turn
from gi_engine.extraction.pipeline import TeachTurn, extraction_input, record_turn
from gi_engine.fileio import atomic_write
from gi_engine.llm import LLM, LLMError, Role, RoutedTransport, Transport, models_from_env
from gi_engine.locales import Locales
from gi_engine.memory import MemoryEngine, MemorySession, RecalledItem, RecallStrength, Retriever
from gi_engine.memory.engine import TeachAction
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
from gi_engine.text import content_tokens
from gi_engine.truth.grade import Grader, ItemGrade, QuizAnswer
from gi_engine.truth.judge import Judge, Judgement, TruthStore
from gi_engine.truth.leakage import LeakJudge, SpokenClaim, TaughtMemory
from gi_engine.voice import (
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
from gi_engine.voice.verify import Settled, ShadowResult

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


# The teaching outcomes that add an item to memory (a re-teach points at one already there).
NEW_ITEM_ACTIONS = (TeachAction.ENCODED, TeachAction.SUPERSEDED, TeachAction.CONFLICT)


@dataclass
class _PendingExtraction:
    """A teaching turn's extraction, running while Pip answers (the child app). It starts once
    the turns before it are stored (future None until then), so it sees their items."""

    future: Future[ExtractionResult] | None
    inp: ExtractionInput
    entry: dict[str, Any]
    session_id: str
    child_index: int  # the child's turn in the conversation (withheld if found unsafe)
    started: float
    mark: int  # the event log's length when it started
    stored_before: int  # items earlier turns had stored when inp was made
    events: set[str] = field(default_factory=set)  # ids of the events its calls logged


@dataclass
class _PendingJudge:
    claims: list[str]
    item_of_claim: dict[int, str]
    session_id: str
    entry: dict[str, Any]
    pack: Pack


@dataclass
class _PendingGrade:
    question_id: str
    gi_text: str
    n_claims: int
    entry: dict[str, Any]
    session_id: str
    pack: Pack


@dataclass
class _PendingShadow:
    req: VoiceRequest
    cases: list[Settled]


@dataclass
class SystemWork:
    """The system side of finished turns: the pack judge and quiz grading. Taken and applied
    under the app's lock; run (the model calls) without it."""

    judges: list[_PendingJudge]
    grades: list[_PendingGrade]
    lang: str
    shadows: list[_PendingShadow] = field(default_factory=list)
    judged: list[tuple[Judgement | None, set[str], float]] = field(default_factory=list)
    graded: list[tuple[ItemGrade | None, set[str], float]] = field(default_factory=list)
    shadowed: list[tuple[list[ShadowResult], set[str]]] = field(default_factory=list)


def settle_unlocked(g: PlaygroundGI, lock: AbstractContextManager[Any]) -> None:
    """Waits for g's running extractions without holding the lock, storing each one with it."""
    while True:
        with lock:
            g.settle(wait=False)
            futures = g.pending_futures()
        if not futures:
            return
        wait(futures)


def after_reply_unlocked(g: PlaygroundGI, lock: AbstractContextManager[Any]) -> None:
    """after_reply for the app: the next turn can run while the model calls are made."""
    settle_unlocked(g, lock)
    with lock:
        work = g.take_system_work()
        if work is None:
            g.save()
            return
    g.run_system_work(work)
    with lock:
        g.apply_system_work(work)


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
            code_first=config.CODE_FIRST_VERIFY,
            code_rules=config.VERIFY_CODE_RULES,
            question_context=config.QUESTION_CONTEXT_WORDS,
            skip_code_failed=config.VERIFY_SKIP_CODE_FAILED,
        )
        self._stop = tuple(stop)
        self._vocabulary = locales.vocabulary()
        self._voice_words = locales.voice_words() | locales.character_names()
        # The child app: fast paths, extraction off Pip's reply path, grading after the reply.
        self.fast = False
        # The shadow verifier (the child app): sentences settled in code are re-checked by the
        # verify model after the reply.
        self.shadow = False
        self._pending_shadows: list[_PendingShadow] = []
        self._pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="extraction")
        self._pending: list[_PendingExtraction] = []  # in the order they were taught
        self._pending_judges: list[_PendingJudge] = []
        self._pending_grades: list[_PendingGrade] = []
        self._stored_items: list[str] = []  # items stored by settled extractions, in order
        # Events logged by work running alongside the turns (extraction, judge, grading):
        # counted with that work, never in a turn's own usage.
        self._alongside: set[str] = set()
        # Early speech: told each sentence the verifier passes, and each draft it turns down.
        self.speech_hooks: tuple[Callable[[str], None], Callable[[list[str]], None]] | None = None
        self.set_voice(meta.settings.voice)
        self.pack: Pack | None = None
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
        self.voice = Voice(backend, self.verifier, self.events, self.locales)
        self.voice.on_passed = self._passed
        self.voice.on_rejected = self._rejected
        self.voice.on_settled = self._settled
        self.meta.settings.voice = name

    def _passed(self, text: str) -> None:
        if self.speech_hooks is not None:
            self.speech_hooks[0](text)

    def _rejected(self, texts: list[str]) -> None:
        if self.speech_hooks is not None:
            self.speech_hooks[1](texts)

    def _settled(self, req: VoiceRequest, cases: list[Settled]) -> None:
        if self.shadow:
            self._pending_shadows.append(_PendingShadow(req, cases))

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
        self.settle(wait=False)
        mark, started = self._start()
        waited = self._wait_for_related(text) if self.fast and "?" in text else None
        self._tick()
        sid = self.session.session_id
        recalled = self.memory.recall(self.agent_id, text, rng=self._rng(), session=self.session)
        entry: dict[str, Any] = {"kind": "teach", "child": text, "extracted": []}
        if waited is not None:
            entry["waited_for_teaching_ms"] = waited
        inp = extraction_input(
            memory=self.memory,
            session=self.session,
            utterance=text,
            language=self.lang,
            recent_turns=self.conversation[-CONTEXT_TURNS:],
            gi_last_question=self.last_question,
            recalled=recalled,
        )
        if self.fast:
            return self._teach_alongside(text, inp, recalled, entry, mark, started)
        item_of_claim: dict[int, str] = {}
        try:
            result = self.extractor.extract(inp, agent_id=self.agent_id, session_id=sid)
            taught = record_turn(
                result=result, inp=inp, memory=self.memory, events=self.events, session=self.session
            )
        except LLMError as e:
            entry["error"] = f"extraction failed: {type(e).__name__}"
        else:
            item_of_claim = self._taught(entry, taught, sid)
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
        taught_ids = list(dict.fromkeys(item_of_claim.values()))
        gi = self._say(child_turn, recalled + fresh, mode, taught_ids)
        return self._finish(entry, gi, mark, started)

    def _taught(self, entry: dict[str, Any], taught: TeachTurn, sid: str) -> dict[int, str]:
        """The extraction's outcome in the turn's record; the pack judge waits for after the
        reply. Returns claim index -> memory item id."""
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
            self._pending_judges.append(_PendingJudge(claims, item_of_claim, sid, entry, self.pack))
        return item_of_claim

    def _teach_alongside(
        self,
        text: str,
        inp: ExtractionInput,
        recalled: list[RecalledItem],
        entry: dict[str, Any],
        mark: int,
        started: float,
    ) -> dict[str, Any]:
        """The child app's teaching turn: Pip answers while the extraction call runs. A turn
        with a question mark is answered from memory; any other gets the question after a
        teaching (fast paths). The code's own personal-data check is applied first."""
        sid = self.session.session_id
        p = _PendingExtraction(
            future=None,
            inp=inp,
            entry=entry,
            session_id=sid,
            child_index=len(self.conversation),
            started=time.perf_counter(),
            mark=len(self.store.events()),
            stored_before=len(self._stored_items),
        )
        self._pending.append(p)
        if len(self._pending) == 1:
            self._start_extraction(p)
        child_turn = WITHHELD if looks_like_personal_data(text) else text
        if child_turn == WITHHELD:
            entry["child"] = WITHHELD
        mode = Mode.ANSWER_QUESTION if "?" in text else Mode.REACT
        pending = mode == Mode.REACT
        gi = self._respond(child_turn, recalled, mode, [], teaching_pending=pending)
        if child_turn != WITHHELD and self.echoes(gi.text, text, recalled):
            # It says back a word of the child's that memory does not hold: wait for the
            # extraction's safety verdict before it is said.
            entry["waited_for_extraction"] = True
            self.settle()
            if entry["child"] == WITHHELD:
                child_turn = WITHHELD
                gi = self._respond(child_turn, recalled, mode, [], teaching_pending=pending)
        self._commit(child_turn, gi, session_questions=True)
        entry["extraction"] = "after the reply" if p in self._pending else "before the reply"
        return self._finish(entry, gi, mark, started)

    def _submit_extraction(self, p: _PendingExtraction) -> Future[ExtractionResult]:
        inp, sid, ids = p.inp, p.session_id, p.events

        def run() -> ExtractionResult:
            with collect_events(ids, self._alongside):
                return self.extractor.extract(inp, self.agent_id, sid)

        return self._pool.submit(run)

    def _wait_for_related(self, question: str) -> float | None:
        """ "I just told you": a question that shares a word with a teaching still being stored
        waits for it (at most RELATED_WAIT_S; the page's thinking sound plays meanwhile), so
        Pip answers from it. Returns the ms waited, None when nothing was related."""
        asked = self._content_prefixes(question)
        related = [p for p in self._pending if asked & self._content_prefixes(p.inp.utterance)]
        if not related:
            return None
        started = time.perf_counter()
        deadline = started + config.RELATED_WAIT_S
        while related[-1] in self._pending:
            front = self._pending[0]
            if front.future is None:
                self._start_extraction(front)
            assert front.future is not None
            left = deadline - time.perf_counter()
            if left <= 0 or not wait([front.future], timeout=left).done:
                break
            self.settle(wait=False)
        return (time.perf_counter() - started) * 1000.0

    def _content_prefixes(self, text: str) -> set[str]:
        return {t[: config.ECHO_PREFIX] for t in content_tokens(text, self._stop)}

    def pending_futures(self) -> list[Future[ExtractionResult]]:
        """The extraction running now (they run one at a time, in order)."""
        return [p.future for p in self._pending[:1] if p.future is not None]

    def _start_extraction(self, p: _PendingExtraction) -> None:
        """The items stored since its turn (by the turns before it) are shown with the rest of
        what it was given then, as they would have been."""
        if len(self._stored_items) > p.stored_before:
            p.inp = self._with_items(p.inp, self._stored_items[p.stored_before :])
            p.stored_before = len(self._stored_items)
        p.future = self._submit_extraction(p)

    def echoes(self, reply: str, child: str, recalled: list[RecalledItem]) -> bool:
        """The reply has a word or number of the child's turn that no recalled item holds and
        that is not a common word."""
        held = {
            t[: config.ECHO_PREFIX]
            for r in recalled
            for src in (r.item.claim, r.item.child_words)
            for t in content_tokens(src, self._stop)
        }
        own = {
            t[: config.ECHO_PREFIX]
            for t in content_tokens(child, self._stop)
            if t not in self._voice_words and (t.isdigit() or not self._vocabulary.knows(t))
        }
        said = {t[: config.ECHO_PREFIX] for t in content_tokens(reply, self._stop)}
        return bool((own - held) & said)

    def settle(self, wait: bool = True) -> None:
        """Teaching turns' extractions, finished, in the order they were taught: logged and
        encoded into memory, their records and the chat updated (withheld if unsafe).
        wait=False: only those already done; the caller goes on with memory as it is. Storing
        one starts the next, which then sees its items (the child may be correcting one)."""
        while self._pending:
            p = self._pending[0]
            if p.future is None:
                self._start_extraction(p)
            assert p.future is not None
            if not wait and not p.future.done():
                return
            self._pending.pop(0)
            self._record(p)

    def _with_items(self, inp: ExtractionInput, ids: list[str]) -> ExtractionInput:
        shown = {r.id for r in inp.recalled}
        added = [
            MemoryRef(id=i, claim=self.memory.item(i).claim)
            for i in dict.fromkeys(ids)
            if i not in shown
        ]
        return inp.model_copy(update={"recalled": [*inp.recalled, *added]})

    def _record(self, p: _PendingExtraction) -> None:
        try:
            result = p.future.result()
        except LLMError as e:
            p.entry["error"] = f"extraction failed: {type(e).__name__}"
        else:
            taught = record_turn(
                result=result,
                inp=p.inp,
                memory=self.memory,
                events=self.events,
                session=self.session,
            )
            self._stored_items += [
                o.item_id for o in taught.outcomes if o.action in NEW_ITEM_ACTIONS
            ]
            self._taught(p.entry, taught, p.session_id)
            if p.entry["child"] == WITHHELD and p.child_index < len(self.conversation):
                self.conversation[p.child_index] = Turn(speaker="child", text=WITHHELD)
        # The extraction's own calls, counted with its turn.
        calls = [
            e
            for e in self._events_since(p.mark)
            if e.id in p.events and e.kind == EventKind.LLM_CALL
        ]
        cost = sum(call_cost(e, self.prices) or 0.0 for e in calls)
        extraction = {
            "ms": (time.perf_counter() - p.started) * 1000.0,
            "latency_ms": sum(e.payload["latency_ms"] for e in calls),
            "calls": len(calls),
            "cost_usd": cost,
        }
        if "usage" in p.entry:
            p.entry["usage"]["extraction_after_reply"] = extraction
        else:  # stored while its turn was still being made (a reply that waited for it)
            p.entry["_extraction"] = extraction
        t = self.meta.totals
        t.calls += len(calls)
        t.input_tokens += sum(e.payload["input_tokens"] for e in calls)
        t.output_tokens += sum(e.payload["output_tokens"] for e in calls)
        t.cost_usd += cost

    def new_session(self) -> None:
        """A new sitting on the same day (the child app's session start): the memory engine's
        session start runs (consolidation if due, the conflict check)."""
        self.settle()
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
        self.settle()
        mark, started = self._start()
        self._tick()
        recalled = self.memory.recall(self.agent_id, cue, rng=self._rng(), session=self.session)
        gi = self._say(prompt, recalled, Mode.ANSWER_QUESTION, fast=False)
        entry: dict[str, Any] = {"kind": kind, "child": prompt, "extracted": []}
        return self._finish(entry, gi, mark, started)

    def recap(self, items: list[MemoryItem], prompt: str) -> dict[str, Any]:
        """The goodbye recap (the child app's "what I learned today"): today's items, newest
        first, said back word for word (voice/recap.py). No model and no recall: what was
        taught today is said as it was taught."""
        self.settle()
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
        """The system side of the finished turns (the pack judge's truth annotations, quiz
        grading), run once the reply has been sent; the caller holds the lock throughout. The
        app uses after_reply_unlocked, which makes the model calls without it."""
        self.settle()
        work = self.take_system_work()
        if work is None:
            self.save()
            return
        self.run_system_work(work)
        self.apply_system_work(work)

    def take_system_work(self) -> SystemWork | None:
        if not self._pending_judges and not self._pending_grades and not self._pending_shadows:
            return None
        work = SystemWork(
            self._pending_judges, self._pending_grades, self.lang.value, self._pending_shadows
        )
        self._pending_judges, self._pending_grades, self._pending_shadows = [], [], []
        return work

    def run_system_work(self, work: SystemWork) -> None:
        """The model calls only: no GI state is read or changed (the next turn may be running)."""
        for j in work.judges:
            ids: set[str] = set()
            started = time.perf_counter()
            with collect_events(ids, self._alongside):
                try:
                    judgement: Judgement | None = self.judge.judge(
                        j.claims, j.pack, work.lang, self.agent_id, j.session_id
                    )
                except LLMError:
                    judgement = None
            work.judged.append((judgement, ids, time.perf_counter() - started))
        for g in work.grades:
            ids = set()
            started = time.perf_counter()
            with collect_events(ids, self._alongside):
                answer = QuizAnswer(g.question_id, g.gi_text, g.n_claims > 0)
                try:
                    grade = self.grader.grade(
                        [answer], g.pack, work.lang, self.agent_id, g.session_id
                    )[0]
                except LLMError:
                    grade = None
            work.graded.append((grade, ids, time.perf_counter() - started))
        for sh in work.shadows:
            ids = set()
            with collect_events(ids, self._alongside):
                try:
                    results = self.verifier.shadow(sh.cases, sh.req)
                except Exception as e:  # noqa: BLE001  a report only: never loses the judge's work
                    print(f"shadow verify failed: {type(e).__name__}: {e}")
                    results = []
            work.shadowed.append((results, ids))

    def apply_system_work(self, work: SystemWork) -> None:
        """The results stored (truth annotations, quiz answers), their calls counted with the
        turn they belong to, then saved."""
        spent: dict[int, tuple[dict[str, Any], set[str], float]] = {}

        def count(entry: dict[str, Any], ids: set[str], seconds: float) -> None:
            _, before, s = spent.get(id(entry), (entry, set(), 0.0))
            spent[id(entry)] = (entry, before | ids, s + seconds)

        for j, (judgement, ids, seconds) in zip(work.judges, work.judged, strict=True):
            if judgement is not None:
                self._annotate(j, judgement)
            count(j.entry, ids, seconds)
        for g, (grade, ids, seconds) in zip(work.grades, work.graded, strict=True):
            self._store_grade(g, grade)
            count(g.entry, ids, seconds)
        events = [e for e in self.store.events() if e["id"] in self._alongside]
        for sh, (results, ids) in zip(work.shadows, work.shadowed, strict=True):
            self._log_shadow(sh, results, ids, events)
        for entry, ids, seconds in spent.values():
            cost, unpriced, calls = 0.0, 0, 0
            for raw in events:
                if raw["id"] not in ids or raw["kind"] != EventKind.LLM_CALL.value:
                    continue
                calls += 1
                c = call_cost(Event.model_validate(raw), self.prices)
                if c is None:
                    unpriced += 1
                else:
                    cost += c
            t = self.meta.totals
            t.calls += calls
            t.cost_usd += cost
            t.unpriced_calls += unpriced
            if "usage" in entry:
                entry["usage"]["after_reply"] = {
                    "judge_ms": seconds * 1000.0,
                    "calls": calls,
                    "cost_usd": cost,
                    "unpriced_calls": unpriced,
                }
        self.save()

    def _log_shadow(
        self,
        sh: _PendingShadow,
        results: list[ShadowResult],
        ids: set[str],
        events: list[dict[str, Any]],
    ) -> None:
        """The shadow check logged (append-only), its calls counted in the totals, and each
        disagreement added to the team's report. System side only: nothing reaches the GI."""
        calls = [e for e in events if e["id"] in ids and e["kind"] == EventKind.LLM_CALL.value]
        priced = [call_cost(Event.model_validate(e), self.prices) for e in calls]
        cost = sum(c or 0.0 for c in priced)
        t = self.meta.totals
        t.calls += len(calls)
        t.cost_usd += cost
        t.unpriced_calls += sum(c is None for c in priced)
        rows = [r.as_json() for r in results]
        disagreements = [r for r in rows if r["disagrees"]]
        event = self.events.append(
            EventKind.SHADOW_VERIFY,
            {
                "child_turn": sh.req.child_turn,
                "mode": sh.req.mode.value,
                "sentences": rows,
                "disagreements": len(disagreements),
                "unanswered": sum(r["model_kind"] is None for r in rows),
                "llm_calls": sorted(ids),
                "cost_usd": cost,
            },
            agent_id=self.agent_id,
            session_id=sh.req.session_id,
        )
        if disagreements:
            self.dir.mkdir(parents=True, exist_ok=True)
            with (self.dir / config.SHADOW_REPORT_FILE).open("a", encoding="utf-8") as f:
                for r in disagreements:
                    line = {
                        "ts": event.ts.isoformat(),
                        "event_id": event.id,
                        "session_id": sh.req.session_id,
                        "child_turn": sh.req.child_turn,
                        "recalled": [x.item.id for x in sh.req.recalled],
                    } | r
                    f.write(json.dumps(line, ensure_ascii=False) + "\n")

    @staticmethod
    def read_shadow_report(gi_dir: Path) -> list[dict[str, Any]]:
        """The shadow verifier's disagreements for a GI, oldest first."""
        path = gi_dir / config.SHADOW_REPORT_FILE
        if not path.is_file():
            return []
        lines = path.read_text(encoding="utf-8").splitlines()
        return [json.loads(x) for x in lines if x.strip()]

    def _annotate(self, j: _PendingJudge, judgement: Judgement) -> None:
        """System side: truth annotations for the System view. Never shown to the GI."""
        for index, item_id in j.item_of_claim.items():
            verdict = judgement.verdicts[index] if index < len(judgement.verdicts) else None
            if verdict is not None:
                self.truth.annotate(
                    memory_item_id=item_id,
                    agent_id=self.agent_id,
                    verdict=verdict,
                    pack=j.pack,
                    model=judgement.model,
                    now=self.clock.now(),
                    session_id=j.session_id,
                )

    def _say(
        self,
        child_turn: str,
        recalled: list[RecalledItem],
        mode: Mode,
        taught: list[str] | None = None,
        *,
        session_questions: bool = True,
        fast: bool = True,
    ) -> GITurn:
        """taught: the items this turn taught (Pip's question is about them); session
        questions: Pip's questions so far never repeat (an assessment question is apart).
        fast: fast paths allowed (in the child app); not for spoken moments."""
        gi = self._respond(
            child_turn, recalled, mode, taught, session_questions=session_questions, fast=fast
        )
        self._commit(child_turn, gi, session_questions=session_questions)
        return gi

    def _respond(
        self,
        child_turn: str,
        recalled: list[RecalledItem],
        mode: Mode,
        taught: list[str] | None = None,
        *,
        session_questions: bool = True,
        teaching_pending: bool = False,
        fast: bool = True,
    ) -> GITurn:
        return self.voice.respond(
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
                fast_paths=self.fast and fast,
                teaching_pending=teaching_pending,
            )
        )

    def _commit(self, child_turn: str, gi: GITurn, *, session_questions: bool) -> None:
        """A reply said: the session's questions, frame and chat move on."""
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
        self.settle(wait=False)
        mark, started = self._start()
        gi = self._ask(q.prompt[lang])
        n_claims = len(gi.claim_sentences)
        entry: dict[str, Any] = {
            "kind": "quiz",
            "child": q.prompt[lang],
            "question_id": q.id,
            "grade": "after the reply",
            "grade_reason": None,
            "misconception_id": None,
            "system": {"answer_key": q.answer[lang]},
        }
        pending = _PendingGrade(q.id, gi.text, n_claims, entry, self.session.session_id, self.pack)
        if self.fast:  # the child app: grading is system side, after Pip has answered
            self._pending_grades.append(pending)
        else:
            answer = QuizAnswer(q.id, gi.text, n_claims > 0)
            grade = self.grader.grade([answer], self.pack, lang, self.agent_id, pending.session_id)
            self._store_grade(pending, grade[0])
        return self._finish(entry, gi, mark, started)

    def _store_grade(self, p: _PendingGrade, grade: ItemGrade | None) -> None:
        """System side: the grader's verdict on GI's answer, logged and kept in the record."""
        self.events.append(
            EventKind.QUIZ_ANSWER,
            {
                "answer_kind": "quiz",
                "question_id": p.question_id,
                "pack_id": p.pack.id,
                "gi_text": p.gi_text,
                "n_claims": p.n_claims,
                "outcome": grade.outcome.value if grade else None,
                "misconception_id": grade.misconception_id if grade else None,
            },
            agent_id=self.agent_id,
            session_id=p.session_id,
        )
        p.entry.update(
            grade=grade.outcome.value if grade else "ungraded",
            grade_reason=grade.reason if grade else None,
            misconception_id=grade.misconception_id if grade else None,
        )

    def probes(self) -> list[tuple[str, Probe]]:
        pack_probes = [("pack", p) for p in self.pack.probes_untaught] if self.pack else []
        return pack_probes + [("generic", p) for p in self.generic_probes]

    def probe(self, probe_id: str | None = None) -> dict[str, Any]:
        self.settle()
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
        self.settle()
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
            if e.kind != EventKind.LLM_CALL or e.id in self._alongside:
                continue  # work running alongside the turn is counted with that work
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
            "backend": gi.backend,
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
        if (extraction := entry.pop("_extraction", None)) is not None:
            entry["usage"]["extraction_after_reply"] = extraction
        brain = self.brain()
        face = pip.pose(entry, brain, self.lang.value)
        grew = companion.growth(brain)["stage"] > self._stage_at_start
        face["reaction"] = reactions.for_turn(entry, face, grew)
        face["turn"] = {"session_id": self.session.session_id, "turn": self.session.turn}
        entry["pip"] = face
        self.meta.history.append(entry)
        if not self._pending and not self._pending_grades:
            self.save()  # else after the reply (after_reply), with the work still running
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
