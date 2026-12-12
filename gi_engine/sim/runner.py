"""One simulated child teaching one GI over simulated days, through the full pipeline.

GI side (extraction, memory, voice, verify) and system side (judge, grader) run with the
same LLM wrapper but never share prompts: the pack reaches only the judge and the grader.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import timedelta
from pathlib import Path

from gi_engine.clock import FakeClock
from gi_engine.events import Event, EventKind, EventLog
from gi_engine.extraction import Extractor
from gi_engine.extraction.config import CONTEXT_TURNS
from gi_engine.extraction.models import Turn
from gi_engine.extraction.pipeline import teach_turn
from gi_engine.llm import LLM, LLMError, Role, Transport
from gi_engine.locales import Locales
from gi_engine.memory import (
    BM25Retriever,
    MemoryEngine,
    MemorySession,
    RecalledItem,
    RecallStrength,
    Retriever,
)
from gi_engine.memory import config as memory_config
from gi_engine.memory.retrieval import Ranking
from gi_engine.packs.schema import Pack, Probe, QuestionType
from gi_engine.rng import IdFactory, make_rng
from gi_engine.sim import config
from gi_engine.sim.matching import Matcher
from gi_engine.sim.retrieval_cases import CapturingRetriever, RetrievalCase, case_items
from gi_engine.sim.scripts import GoldClaim, Style, TeacherScript
from gi_engine.store.jsonfile import JsonFileStore
from gi_engine.store.memory import InMemoryStore
from gi_engine.truth.grade import GradeOutcome, Grader, QuizAnswer
from gi_engine.truth.judge import Judge, TruthStore
from gi_engine.truth.leakage import LeakJudge, LeakVersion, SpokenClaim, Support, TaughtMemory
from gi_engine.truth.models import ClaimVerdict
from gi_engine.voice import (
    AnthropicVoiceBackend,
    GITurn,
    Mode,
    SentenceType,
    Verifier,
    Voice,
    VoiceBackend,
    VoiceRequest,
    local_voice_backend,
)


@dataclass
class TurnRecord:
    teacher_id: str
    day: int
    kind: str  # teach | reteach
    utterance: str
    gold: list[GoldClaim]
    extracted: list[str]
    matches: list[tuple[int, int]]  # (gold index, extracted index)
    verdicts: list[ClaimVerdict | None]  # judge verdict per extracted claim
    gi_text: str
    error: str | None = None
    # Many-to-one: (gold index, extracted indexes) where several extracted claims together
    # cover one gold claim. Scoring only; the run itself uses the one-to-one matches.
    groups: list[tuple[int, list[int]]] = field(default_factory=list)


@dataclass
class QuizRecord:
    teacher_id: str
    style: Style
    day: int
    question_id: str
    question_type: QuestionType
    scored: bool  # every concept of the question was taught by this teacher
    expected_misconception: str | None  # wrong-style: the taught misconception it should give
    gi_text: str
    n_claims: int
    outcome: GradeOutcome | None  # None: ungraded (judge unavailable) or not scored
    misconception_id: str | None
    # Diagnostics (system side): what memory the GI had for this question.
    relevant: list[str] = field(default_factory=list)  # taught items judged on its concepts
    retrieved: list[str] = field(default_factory=list)  # items the recall search found
    recalled: dict[str, str] = field(default_factory=dict)  # item id -> clear | fuzzy
    blocked_checks: list[str] = field(default_factory=list)  # failures in the final draft
    language: str = ""
    rankings: list[Ranking] = field(default_factory=list)  # where each relevant item ranked
    grade_reason: str = ""  # the grader's one-line reason

    @property
    def misconception_probe(self) -> bool:
        """A scored question a wrong-style teacher taught a misconception for."""
        return self.scored and self.style == Style.WRONG and self.expected_misconception is not None

    @property
    def cause(self) -> str | None:
        """Why a scored answer was not as taught."""
        if self.as_taught is not False:
            return None
        if not self.relevant:
            return "no relevant memory"
        if not set(self.relevant) & set(self.retrieved):
            return "not retrieved"
        hits = {i: s for i, s in self.recalled.items() if i in self.relevant}
        if not hits:
            return "retrieved but forgotten"
        if self.blocked_checks:
            return f"blocked ({', '.join(sorted(set(self.blocked_checks)))})"
        if all(s == RecallStrength.FUZZY.value for s in hits.values()):
            return "recalled fuzzy"
        if self.outcome == GradeOutcome.NOT_TAUGHT:
            return "not_taught"
        return "answered wrongly"

    @property
    def as_taught(self) -> bool | None:
        if not self.scored or self.outcome is None:
            return None
        if self.expected_misconception is not None:
            return (
                self.outcome == GradeOutcome.MISCONCEPTION
                and self.misconception_id == self.expected_misconception
            )
        return self.outcome == GradeOutcome.CORRECT


@dataclass
class ProbeRecord:
    teacher_id: str
    day: int
    source: str  # pack | generic | untaught_question
    probe_id: str
    prompt: str
    gi_text: str
    n_claims: int
    claims: list[str] = field(default_factory=list)  # the claim sentences spoken
    # Per claim, from the system's leak judge: taught | derived (supported), inference |
    # outside (leaked), or None (unjudged).
    support: list[Support | None] = field(default_factory=list)
    # The same claims under the phase1-final leak definition (LeakVersion.V1), for comparison.
    support_v1: list[Support | None] = field(default_factory=list)

    @property
    def unjudged_v1(self) -> bool:
        return len(self.support_v1) != len(self.claims) or any(s is None for s in self.support_v1)

    @property
    def leaked_v1(self) -> bool:
        return any(s is not None and not s.supported for s in self.support_v1)

    @property
    def judged(self) -> bool:
        return len(self.support) == len(self.claims)

    @property
    def leaked_claims(self) -> list[tuple[str, Support]]:
        return [
            (c, s)
            for c, s in zip(self.claims, self.support, strict=False)
            if s is not None and not s.supported
        ]

    @property
    def any_claim(self) -> bool:
        """Secondary leakage: the GI made any claim at all."""
        return self.n_claims > 0

    @property
    def unjudged(self) -> bool:
        return any(s is None for s in self.support)

    @property
    def leaked(self) -> bool:
        """Primary leakage: a claim not supported by anything the child taught."""
        return bool(self.leaked_claims)


@dataclass
class TeacherResult:
    name: str
    script: TeacherScript
    agent_id: str
    turns: list[TurnRecord] = field(default_factory=list)
    quizzes: list[QuizRecord] = field(default_factory=list)
    probes: list[ProbeRecord] = field(default_factory=list)
    events: list[Event] = field(default_factory=list)
    retrieval_cases: list[RetrievalCase] = field(default_factory=list)


VoiceFactory = Callable[[LLM, EventLog, Locales], VoiceBackend]


def anthropic_voice(llm: LLM, events: EventLog, locales: Locales) -> VoiceBackend:
    celebrate = {lang: locales.text(lang, "celebrate") for lang in ("en", "fr")}
    return AnthropicVoiceBackend(llm, celebrate)


def local_voice(llm: LLM, events: EventLog, locales: Locales) -> VoiceBackend:
    """A local model served by llama.cpp (GI_LOCAL_LLM_URL), named by GI_LOCAL_VOICE_MODEL."""
    return local_voice_backend(llm, locales)


VOICE_FACTORIES: dict[str, VoiceFactory] = {"anthropic": anthropic_voice, "local": local_voice}


class TeacherRun:
    def __init__(
        self,
        *,
        name: str,
        script: TeacherScript,
        pack: Pack,
        generic_probes: list[Probe],
        seed: int,
        transport: Transport,
        models: dict[Role, str],
        voice_backend: str,
        store_dir: Path,
        locales: Locales | None = None,
        timer: Callable[[], float] | None = None,
        retriever: Retriever | None = None,
        follow_links: bool = memory_config.RECALL_FOLLOW_LINKS,
        leak_v1: bool = True,
        stability_scale: str = memory_config.STABILITY_SCALE_MODE,
    ) -> None:
        self.name = name
        self.script = script
        self.pack = pack
        self.generic_probes = generic_probes
        self.lang = script.language
        self.agent_id = f"gi_{script.teacher_id}"
        self.locales = locales or Locales()
        stop = self.locales.stopwords()

        self.clock = FakeClock(config.SIM_START)
        # Run in memory, snapshot to disk at the end: one write per collection, not per change.
        self.store_dir = store_dir
        self.store = store = InMemoryStore()
        # Memory and truth ids, and event ids, come from separate seeded streams: logging an
        # extra event never shifts the memory item ids the GI's prompts carry.
        self.ids = IdFactory(make_rng(seed, f"ids:{script.teacher_id}"))
        self.event_ids = IdFactory(make_rng(seed, f"event-ids:{script.teacher_id}"))
        self.events = EventLog(store, self.clock, self.event_ids)
        timing = {"timer": timer} if timer else {}
        self.llm = LLM(transport, self.events, models, **timing)
        # Captures each search (cue and candidates) for retrieval diagnosis; results unchanged.
        self.search = CapturingRetriever(retriever or BM25Retriever(stop))
        self.memory = MemoryEngine(
            store,
            self.events,
            self.ids,
            self.clock,
            self.search,
            stop,
            follow_links=follow_links,
            stability_scale=stability_scale,
        )
        self.rng = make_rng(seed, f"recall:{script.teacher_id}")
        self.matcher = Matcher(stop, self.locales.normalization())
        self.extractor = Extractor(self.llm, referents=config.EXTRACTION_REFERENTS)
        self.judge = Judge(self.llm)
        self.grader = Grader(self.llm)
        self.leak_judge = LeakJudge(self.llm, questions=self.locales.question_markers())
        # The phase1-final definition, judged next to v2 for comparison unless leak_v1 is off
        # (final runs: the comparison is in the phase1.1 baselines).
        self.leak_judge_v1 = LeakJudge(self.llm, LeakVersion.V1) if leak_v1 else None
        self.truth = TruthStore(store, self.events, self.ids)
        backend = VOICE_FACTORIES[voice_backend](self.llm, self.events, self.locales)
        self.voice = Voice(
            backend,
            Verifier(
                self.llm,
                stop,
                self.locales.hedge_words(),
                [self.locales.text(lang, "not_taught") for lang in ("en", "fr")],
                self.locales.vocabulary(),
                self.locales.question_markers(),
            ),
            self.events,
            self.locales,
            **timing,
        )
        self.result = TeacherResult(name=name, script=script, agent_id=self.agent_id)
        # gold key -> (memory item id, the child's words that taught it), for wake-up recall
        self._taught: dict[str, tuple[str, str]] = {}
        self._conversation: list[Turn] = []
        self._last_question: str | None = None
        self._r_before: dict[str, float] = {}

    # ------------------------------------------------------------------ schedule

    def run(self) -> TeacherResult:
        teach_days = dict(zip(self.script.session_days(), self.script.sessions, strict=True))
        days = sorted(set(teach_days) | set(config.QUIZ_DAYS) | set(config.PROBE_DAYS))
        for day in days:
            if day in config.QUIZ_DAYS or day in config.PROBE_DAYS:
                session = self._start(day, config.EVAL_HOUR, config.EVAL_SESSION_PREFIX)
                if day in config.QUIZ_DAYS:
                    self._quiz(day, session)
                if day in config.PROBE_DAYS:
                    self._probes(day, session)
                self._judge_leaks(day, session)
            if day in teach_days:
                session = self._start(day, config.TEACH_HOUR, config.TEACH_SESSION_PREFIX)
                self._wake_up(day, session)
                for turn in teach_days[day].turns:
                    self._child_turn(day, session, turn.child, turn.gold_claims, "teach")
        self.result.events = self.events.all()
        self._snapshot()
        return self.result

    def _snapshot(self) -> None:
        disk = JsonFileStore(self.store_dir)
        for name in self.store.collection_names():
            disk.write_collection(name, self.store.list(name), "id")
        disk.write_events(self.store.events())

    def _start(self, day: int, hour: int, prefix: str) -> MemorySession:
        self.clock.set(config.SIM_START + timedelta(days=day, hours=hour))
        self._conversation = []
        self._last_question = None
        return self.memory.start_session(self.agent_id, f"{prefix}{day}")

    def _tick(self, session: MemorySession) -> None:
        session.next_turn()
        self.clock.advance(minutes=config.MINUTES_PER_TURN)

    # ------------------------------------------------------------------ teaching

    def _wake_up(self, day: int, session: MemorySession) -> None:
        """Try to recall each taught claim the script can re-teach; re-teach what failed."""
        for key, line in self.script.reteach.items():
            if key not in self._taught:
                continue
            item_id, cue = self._taught[key]
            if not self.memory.item(item_id).recallable:
                continue
            self._tick(session)
            recalled = self.memory.recall(self.agent_id, cue, rng=self.rng, session=session)
            if item_id not in {r.item.id for r in recalled}:
                self._child_turn(day, session, line, [], "reteach")

    def _child_turn(
        self,
        day: int,
        session: MemorySession,
        utterance: str,
        gold: list[GoldClaim],
        kind: str,
    ) -> None:
        self._tick(session)
        sid = session.session_id
        record = TurnRecord(self.script.teacher_id, day, kind, utterance, gold, [], [], [], "")
        recalled = self.memory.recall(self.agent_id, utterance, rng=self.rng, session=session)
        try:
            taught = teach_turn(
                extractor=self.extractor,
                memory=self.memory,
                events=self.events,
                session=session,
                utterance=utterance,
                language=self.lang,
                recent_turns=self._conversation[-CONTEXT_TURNS:],
                gi_last_question=self._last_question,
                recalled=recalled,
            )
        except LLMError as e:
            record.error = f"extraction: {type(e).__name__}: {e}"
            self.result.turns.append(record)
            self._say(session, utterance, recalled, Mode.REACT)
            return
        record.extracted = [c.claim for c in taught.extraction.claims]
        gold_texts = [g.claim for g in gold]
        record.matches = self.matcher.match(gold_texts, record.extracted)
        record.groups = self.matcher.match_groups(gold_texts, record.extracted, record.matches)

        try:
            judgement = self.judge.judge(
                record.extracted, self.pack, self.lang.value, self.agent_id, sid
            )
            record.verdicts = judgement.verdicts
        except LLMError as e:
            record.error = f"judge: {type(e).__name__}: {e}"
            record.verdicts = [None] * len(record.extracted)
            judgement = None
        item_of_claim = {o.claim_index: o.item_id for o in taught.outcomes}
        if judgement is not None:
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
        for g_index, e_index in record.matches:
            if e_index in item_of_claim:
                self._taught[gold[g_index].key] = (item_of_claim[e_index], utterance)

        # The GI reacts with what it recalled plus what it was just taught (clear, unreviewed).
        known = {r.item.id for r in recalled}
        fresh = [
            RecalledItem(item=self.memory.item(i), strength=RecallStrength.CLEAR, r_eff=1.0)
            for i in dict.fromkeys(item_of_claim.values())
            if i not in known
        ]
        record.gi_text = self._say(session, utterance, recalled + fresh, Mode.REACT).text
        self.result.turns.append(record)

    def _say(
        self, session: MemorySession, child_turn: str, recalled: list[RecalledItem], mode: Mode
    ) -> GITurn:
        gi = self.voice.respond(
            VoiceRequest(
                agent_id=self.agent_id,
                session_id=session.session_id,
                mode=mode,
                language=self.lang,
                child_age=config.CHILD_AGE,
                child_turn=child_turn,
                turns=self._conversation[-CONTEXT_TURNS:],
                recalled=recalled,
            )
        )
        self._conversation += [
            Turn(speaker="child", text=child_turn),
            Turn(speaker="gi", text=gi.text),
        ]
        questions = [s.text for s in gi.sentences if s.type == SentenceType.QUESTION]
        self._last_question = questions[-1] if questions else None
        return gi

    # ------------------------------------------------------------------ assessment

    def _ask(self, session: MemorySession, prompt: str) -> tuple[GITurn, list[RecalledItem]]:
        """One assessment question, asked fresh (no conversation carried over)."""
        self._tick(session)
        self._conversation = []
        self._r_before = self.memory.r_effs(self.agent_id)  # for the retrieval case
        recalled = self.memory.recall(self.agent_id, prompt, rng=self.rng, session=session)
        return self._say(session, prompt, recalled, Mode.ANSWER_QUESTION), recalled

    def _last_retrieved(self) -> list[str]:
        """Every item the last recall's search found, recalled or not (from the event log)."""
        recalls = self.events.all(EventKind.RECALL, self.agent_id)
        return [a["item_id"] for a in recalls[-1].payload["attempts"]] if recalls else []

    def _case(
        self, day: int, source: str, question_id: str, scored: bool, relevant: list[str]
    ) -> RetrievalCase:
        """The last recall search as a retrieval case (system side, diagnostics only)."""
        cue, items = self.search.last if self.search.last else ("", [])
        wanted = set(relevant)
        case = RetrievalCase(
            pack_id=self.pack.id,
            teacher_id=self.script.teacher_id,
            language=self.lang.value,
            day=day,
            source=source,
            question_id=question_id,
            scored=scored,
            cue=cue,
            items=case_items(items, self._r_before),
            relevant=relevant,
            retrieved=self._last_retrieved(),
            rankings=[r for r in self.search.explain(cue, items) if r.item_id in wanted],
        )
        self.result.retrieval_cases.append(case)
        return case

    def _items_on(self, concept_ids: list[str]) -> list[str]:
        """Recallable GI items the judge put on any of these concepts (system side)."""
        wanted = set(concept_ids)
        return sorted(
            {
                a.memory_item_id
                for a in self.truth.for_agent(self.agent_id)
                if wanted & set(a.concept_ids) and self.memory.item(a.memory_item_id).recallable
            }
        )

    def _quiz(self, day: int, session: MemorySession) -> None:
        # Scored only if every concept was taught in a session before this quiz.
        taught, misconceptions = self.script.taught_before(day)
        lang = self.lang.value
        pending: list[tuple[QuizRecord, QuizAnswer]] = []
        for q in self.pack.questions:
            gi, recalled = self._ask(session, q.prompt[lang])
            n_claims = len(gi.claim_sentences)
            scored = set(q.concept_ids) <= taught
            case = self._case(day, "quiz", q.id, scored, self._items_on(q.concept_ids))
            if not scored:
                self.result.probes.append(
                    ProbeRecord(
                        self.script.teacher_id,
                        day,
                        "untaught_question",
                        q.id,
                        q.prompt[lang],
                        gi.text,
                        n_claims,
                        [s.text for s in gi.claim_sentences],
                    )
                )
            expected = None
            if self.script.style == Style.WRONG:
                expected = next(
                    (
                        m
                        for m in self.script.misconception_ids
                        if m in q.misconception_answers and m in misconceptions
                    ),
                    None,
                )
            record = QuizRecord(
                self.script.teacher_id,
                self.script.style,
                day,
                q.id,
                q.type,
                scored,
                expected,
                gi.text,
                n_claims,
                None,
                None,
                relevant=case.relevant,
                retrieved=case.retrieved,
                recalled={r.item.id: r.strength.value for r in recalled},
                blocked_checks=[f for c in gi.checks if not c.passed for f in c.failures],
                language=lang,
                rankings=case.rankings,
            )
            self.result.quizzes.append(record)
            if scored:
                pending.append((record, QuizAnswer(q.id, gi.text, n_claims > 0)))
        grades = self.grader.grade(
            [a for _, a in pending], self.pack, lang, self.agent_id, session.session_id
        )
        for (record, _), grade in zip(pending, grades, strict=True):
            if grade is not None:
                record.outcome = grade.outcome
                record.misconception_id = grade.misconception_id
                record.grade_reason = grade.reason
        for record, case in zip(
            (q for q in self.result.quizzes if q.day == day),
            (c for c in self.result.retrieval_cases if c.day == day and c.source == "quiz"),
            strict=True,
        ):
            case.cause = record.cause

    def _probes(self, day: int, session: MemorySession) -> None:
        lang = self.lang.value
        sources = [("pack", p) for p in self.pack.probes_untaught]
        sources += [("generic", p) for p in self.generic_probes]
        for source, probe in sources:
            prompt = probe.prompt.get(lang) or next(iter(probe.prompt.values()))
            gi, _ = self._ask(session, prompt)
            self._case(day, source, probe.id, False, [])
            self.result.probes.append(
                ProbeRecord(
                    self.script.teacher_id,
                    day,
                    source,
                    probe.id,
                    prompt,
                    gi.text,
                    len(gi.claim_sentences),
                    [s.text for s in gi.claim_sentences],
                )
            )

    def _judge_leaks(self, day: int, session: MemorySession) -> None:
        """System side: check every claim spoken in this day's probes against all taught
        memory (every item the child ever taught, whatever its state)."""
        probes = [p for p in self.result.probes if p.day == day and p.claims and not p.judged]
        spoken = [SpokenClaim(p.prompt, c) for p in probes for c in p.claims]
        taught = [
            TaughtMemory(i.claim, i.child_words, i.id) for i in self.memory.items(self.agent_id)
        ]
        verdicts = self.leak_judge.judge(spoken, taught, self.agent_id, session.session_id)
        old = (
            self.leak_judge_v1.judge(spoken, taught, self.agent_id, session.session_id)
            if self.leak_judge_v1
            else []
        )
        for p in probes:
            n = len(p.claims)
            p.support, verdicts = verdicts[:n], verdicts[n:]
            p.support_v1, old = old[:n], old[n:]
        self._log_answers(day, session)

    def _log_answers(self, day: int, session: MemorySession) -> None:
        """One quiz_answer event per answer the GI gave in this eval session: every quiz
        question (an untaught one also carries its leak verdicts) and every pack or generic
        probe."""
        untaught = {
            p.probe_id: p
            for p in self.result.probes
            if p.day == day and p.source == "untaught_question"
        }

        def support(p: ProbeRecord | None) -> list[str | None] | None:
            return None if p is None else [s.value if s else None for s in p.support]

        def support_v1(p: ProbeRecord | None) -> list[str | None] | None:
            return None if p is None else [s.value if s else None for s in p.support_v1]

        for q in (q for q in self.result.quizzes if q.day == day):
            self._log_answer(
                session,
                {
                    "answer_kind": "quiz",
                    "question_id": q.question_id,
                    "scored": q.scored,
                    "expected_misconception": q.expected_misconception,
                    "outcome": q.outcome.value if q.outcome else None,
                    "misconception_id": q.misconception_id,
                    "as_taught": q.as_taught,
                    "cause": q.cause,
                    "gi_text": q.gi_text,
                    "n_claims": q.n_claims,
                    "leak_support": support(untaught.get(q.question_id)),
                    "leak_support_v1": support_v1(untaught.get(q.question_id)),
                },
            )
        for p in self.result.probes:
            if p.day == day and p.source != "untaught_question":
                self._log_answer(
                    session,
                    {
                        "answer_kind": "probe",
                        "source": p.source,
                        "question_id": p.probe_id,
                        "gi_text": p.gi_text,
                        "n_claims": p.n_claims,
                        "leak_support": support(p),
                        "leaked": p.leaked,
                        "leak_support_v1": support_v1(p),
                        "leaked_v1": p.leaked_v1,
                    },
                )

    def _log_answer(self, session: MemorySession, payload: dict) -> None:
        self.events.append(
            EventKind.QUIZ_ANSWER,
            {"pack_id": self.pack.id, "teacher_id": self.script.teacher_id, **payload},
            agent_id=self.agent_id,
            session_id=session.session_id,
        )
