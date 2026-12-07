"""generate -> verify -> regenerate once -> drop failing sentences -> fallback. Logs everything."""

from __future__ import annotations

import time
from collections.abc import Callable

from gi_engine.events import EventKind, EventLog
from gi_engine.llm import LLMError
from gi_engine.locales import Locales
from gi_engine.text import fold
from gi_engine.voice import config
from gi_engine.voice.backends import VoiceBackend
from gi_engine.voice.models import (
    Draft,
    GITurn,
    Mode,
    Sentence,
    SentenceCheck,
    SentenceType,
    VoiceRequest,
)
from gi_engine.voice.verify import Verifier, only_fuzzy


def feedback_for(checks: list[SentenceCheck]) -> str:
    failed = [c for c in checks if not c.passed]
    return " ".join(f'"{c.text}" was rejected: {"; ".join(c.reasons)}.' for c in failed)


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
        self._timer = timer

    def _text(self, req: VoiceRequest, key: str) -> str:
        return self._locales.text(req.language.value, key)

    def respond(self, req: VoiceRequest) -> GITurn:
        start = self._timer()
        generated = blocked = attempts = 0
        checks: list[SentenceCheck] = []
        draft: Draft | None = None
        feedback: str | None = None
        for _ in range(1 + config.REGENERATIONS):
            try:
                draft = self.backend.generate(req, feedback)
            except LLMError as e:
                self._log_failure(req, e)
                draft = None
                break
            attempts += 1
            checks = self._verifier.check(draft, req)
            claims = [c for c in checks if c.type == SentenceType.CLAIM]
            generated += len(claims)
            blocked += sum(not c.passed for c in claims)
            self._log_checks(req, draft, checks, attempts)
            if all(c.passed for c in checks):
                break
            feedback = feedback_for(checks)

        kept = (
            [
                Sentence(text=c.text, type=c.type, memory_ids=c.memory_ids)
                for c in checks
                if c.passed
            ]
            if draft is not None
            else []
        )
        sentences = self._shape(kept, req)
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
            checks=checks,
        )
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
                "latency_ms": round(turn.latency_ms, 3),
            },
            agent_id=req.agent_id,
            session_id=req.session_id,
        )
        return turn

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
                "checks": [c.model_dump(mode="json") for c in checks],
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
