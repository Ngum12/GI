"""generate -> verify -> regenerate once -> drop failing sentences -> fallback. Logs everything.

Fast paths (fast.py) come first: a fixed line, no model. on_passed / on_rejected (set by the
child app) hear about each sentence as the verifier passes it or a draft is turned down, so
early speech makes audio only of passed sentences and drops a rejected draft's at once."""

from __future__ import annotations

import re
import time
from collections.abc import Callable

from gi_engine.events import EventKind, EventLog
from gi_engine.llm import LLMError
from gi_engine.locales import Locales
from gi_engine.text import fold
from gi_engine.voice import config
from gi_engine.voice.backends import VoiceBackend
from gi_engine.voice.fast import FastPaths
from gi_engine.voice.models import (
    Draft,
    GITurn,
    Mode,
    Sentence,
    SentenceCheck,
    SentenceType,
    VoiceRequest,
)
from gi_engine.voice.questions import TurnRules
from gi_engine.voice.verify import Settled, Verifier, failure_counts, only_fuzzy

RULE_REPAIRS = "rule_repairs"  # voice-turn log: sentences whose number the rule repaired


def feedback_for(checks: list[SentenceCheck]) -> str:
    failed = [c for c in checks if not c.passed]
    return " ".join(f'"{c.text}" was rejected: {"; ".join(c.reasons)}.' for c in failed)


def _boundary(phrase: str) -> str:
    return rf"(?<![a-z0-9]){re.escape(fold(phrase))}(?![a-z0-9])"


def depends_on_previous(text: str, openers: tuple[str, ...], back_refs: tuple[str, ...]) -> bool:
    folded = fold(text).strip()
    if any(re.match(_boundary(o), folded) for o in openers):
        return True
    return any(re.search(_boundary(b), folded) for b in back_refs)


def keep_coherent(
    checks: list[SentenceCheck], openers: tuple[str, ...], back_refs: tuple[str, ...]
) -> tuple[list[SentenceCheck], list[str]]:
    """Passed sentences, minus those that lean on a sentence just before them that was dropped
    (by verification or by this rule, so the drop carries down a chain)."""
    kept, orphans = [], []
    previous_kept = True
    for i, c in enumerate(checks):
        keep = c.passed
        if keep and i > 0 and not previous_kept and depends_on_previous(c.text, openers, back_refs):
            keep = False
            orphans.append(c.text)
        if keep:
            kept.append(c)
        previous_kept = keep
    return kept, orphans


class Voice:
    def __init__(
        self,
        backend: VoiceBackend,
        verifier: Verifier,
        events: EventLog,
        locales: Locales | None = None,
        timer: Callable[[], float] = time.perf_counter,
    ) -> None:
        self.backend = backend
        self._verifier = verifier
        self._events = events
        self._locales = locales or Locales()
        self._rules = TurnRules(self._locales)
        self._fast = FastPaths(self._locales)
        self._timer = timer
        self.on_passed: Callable[[str], None] | None = None
        self.on_rejected: Callable[[list[str]], None] | None = None
        # Told, after a turn, the sentences it said that code settled with no verify-model
        # call (the child app's shadow check runs on them after the reply).
        self.on_settled: Callable[[VoiceRequest, list[Settled]], None] | None = None

    def _text(self, req: VoiceRequest, key: str) -> str:
        return self._locales.text(req.language.value, key)

    def respond(self, req: VoiceRequest) -> GITurn:
        start = self._timer()
        fast = self._fast.reply(req)
        if fast is not None:
            return self._fast_turn(req, *fast, start)
        generated = blocked = attempts = 0
        checks: list[SentenceCheck] = []
        draft: Draft | None = None
        feedback: str | None = None
        not_taught = False  # the last draft said "not taught" with the answer in memory
        settled: list[Settled] = []  # the last checked draft's sentences settled in code
        for _ in range(1 + config.REGENERATIONS):
            try:
                draft = self.backend.generate(req, feedback)
            except LLMError as e:
                self._log_failure(req, e)
                draft = None
                break
            if draft.engine_question:  # no model call: the question comes from the locale lines
                checks = []
                break
            draft = self._rules.vary(draft, req)
            attempts += 1
            settled = []
            checks = self._verifier.check(draft, req, self.on_passed, settled)
            claims = [c for c in checks if c.type == SentenceType.CLAIM]
            generated += len(claims)
            blocked += sum(not c.passed for c in claims)
            not_taught = self._rules.apply(checks, req)
            self._log_checks(req, draft, checks, attempts)
            if all(c.passed for c in checks):
                if checks and self.on_passed is not None:
                    self.on_passed(checks[0].text)
                break
            if self.on_rejected is not None:
                self.on_rejected([c.text for c in checks])
            feedback = feedback_for(checks)

        passed, orphans = (
            keep_coherent(checks, *self._locales.dependency_markers(req.language.value))
            if draft is not None
            else ([], [])
        )
        kept = [Sentence(text=c.text, type=c.type, memory_ids=c.memory_ids) for c in passed]
        if not kept and not_taught and self._rules.answer_item(req) is not None:
            kept = self._recall_line(req, attempts)
        sentences = self._rules.finish(self._shape(kept, req), req) if draft else []
        fallback = not sentences
        if fallback:
            sentences = [
                Sentence(
                    text=self._text(req, config.NOT_TAUGHT_KEY),
                    type=SentenceType.META,
                    memory_ids=[],
                )
            ]
        turn = GITurn(
            sentences=sentences,
            text=" ".join(s.text for s in sentences),
            mode=req.mode,
            language=req.language,
            backend=self.backend.name,
            fallback_used=fallback,
            attempts=attempts,
            claims_generated=generated,
            claims_blocked=blocked,
            latency_ms=(self._timer() - start) * 1000.0,
            dropped_dependent=orphans,
            checks=checks,
            recall_frame=self._rules.framed_turn(sentences, req.language.value)
            if req.turn_rules
            else None,
        )
        said = set() if fallback else {s.text for s in sentences}
        settled = [c for c in settled if c.sentence.text in said]
        if settled and self.on_settled is not None:
            self.on_settled(req, settled)
        self._events.append(
            EventKind.VOICE_TURN,
            {
                "mode": req.mode.value,
                "language": req.language.value,
                "backend": turn.backend,
                "model": draft.model if draft else None,
                "recalled": [{"id": r.item.id, "strength": r.strength.value} for r in req.recalled],
                "sentences": [s.model_dump(mode="json") for s in sentences],
                "fallback_used": fallback,
                "attempts": attempts,
                "claims_generated": generated,
                "claims_blocked": blocked,
                "dropped_dependent": orphans,
                RULE_REPAIRS: [
                    {"from": c.repaired_from, "to": c.text} for c in passed if c.repaired_from
                ],
                "latency_ms": round(turn.latency_ms, 3),
            },
            agent_id=req.agent_id,
            session_id=req.session_id,
        )
        return turn

    def _fast_turn(self, req: VoiceRequest, kind: str, sentence: Sentence, start: float) -> GITurn:
        """A fixed line (fast.py): no model, no verify call; logged like any turn."""
        backend = f"{config.FAST_BACKEND_PREFIX}{kind}"
        turn = GITurn(
            sentences=[sentence],
            text=sentence.text,
            mode=req.mode,
            language=req.language,
            backend=backend,
            fallback_used=False,
            attempts=0,
            claims_generated=0,
            claims_blocked=0,
            latency_ms=(self._timer() - start) * 1000.0,
        )
        self._events.append(
            EventKind.VOICE_TURN,
            {
                "mode": req.mode.value,
                "language": req.language.value,
                "backend": backend,
                "model": None,
                "recalled": [{"id": r.item.id, "strength": r.strength.value} for r in req.recalled],
                "sentences": [sentence.model_dump(mode="json")],
                "fallback_used": False,
                "attempts": 0,
                "claims_generated": 0,
                "claims_blocked": 0,
                "dropped_dependent": [],
                RULE_REPAIRS: [],
                "latency_ms": round(turn.latency_ms, 3),
            },
            agent_id=req.agent_id,
            session_id=req.session_id,
        )
        return turn

    def _recall_line(self, req: VoiceRequest, attempts: int) -> list[Sentence]:
        """The top recalled item said back ("You said ..."), when memory has the answer but no
        draft gave it; checked by the verifier like any claim."""
        line = self._rules.recall_line(req)
        draft = Draft(sentences=[line], backend=config.RECALL_LINE_BACKEND)
        checks = self._verifier.check(draft, req)
        self._log_checks(req, draft, checks, attempts + 1)
        return [line] if checks and all(c.passed for c in checks) else []

    # ------------------------------------------------------------------ shaping

    def _shape(self, sentences: list[Sentence], req: VoiceRequest) -> list[Sentence]:
        """Hedge FUZZY-only claims, open celebrations with the locale word, enforce limits."""
        hedges = self._locales.hedges(req.language.value)
        prefix = self._text(req, config.FUZZY_PREFIX_KEY)
        shaped = []
        for s in sentences:
            hedged = any(fold(h) in fold(s.text) for h in hedges)
            if s.type == SentenceType.CLAIM and only_fuzzy(s, req.recalled) and not hedged:
                s = s.model_copy(update={"text": f"{prefix} {_lower_first(s.text)}"})
            shaped.append(s)

        if req.mode == Mode.CELEBRATE:
            word = self._text(req, config.CELEBRATE_KEY)
            if not shaped or fold(word) not in fold(shaped[0].text):
                shaped.insert(0, Sentence(text=word, type=SentenceType.FEELING, memory_ids=[]))

        limited, questions = [], 0
        for s in shaped:
            if s.type == SentenceType.QUESTION:
                if questions >= config.MAX_QUESTIONS_PER_TURN:
                    continue
                questions += 1
            limited.append(s)
        return limited[: config.sentence_limit(req.child_age)]

    # ------------------------------------------------------------------ logging

    def _log_checks(
        self, req: VoiceRequest, draft: Draft, checks: list[SentenceCheck], attempt: int
    ) -> None:
        self._events.append(
            EventKind.VERIFY,
            {
                "attempt": attempt,
                "backend": draft.backend,
                "raw_text": draft.raw_text,
                "guard": draft.guard,
                "checks": [c.model_dump(mode="json") for c in checks],
                # Claim sentences failing each step. verify_unavailable (the verify model could
                # not answer) is an outage and is reported apart from entailment failures.
                "failure_counts": failure_counts(checks),
            },
            agent_id=req.agent_id,
            session_id=req.session_id,
        )

    def _log_failure(self, req: VoiceRequest, error: Exception) -> None:
        self._events.append(
            EventKind.VERIFY,
            {
                "attempt": None,
                "backend": self.backend.name,
                "error": f"{type(error).__name__}: {error}",
            },
            agent_id=req.agent_id,
            session_id=req.session_id,
        )


def _lower_first(text: str) -> str:
    return text[:1].lower() + text[1:] if text[:2] != "I " else text
