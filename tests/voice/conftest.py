from __future__ import annotations

import json
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

from gi_engine.events import EventLog
from gi_engine.llm import LLM, FakeTransport, LLMRequest, Role
from gi_engine.locales import Locales
from gi_engine.memory.models import (
    CardState,
    ItemKind,
    Language,
    MemoryItem,
    RecalledItem,
    RecallStrength,
)
from gi_engine.voice import AnthropicVoiceBackend, Mode, Verifier, Voice, VoiceRequest

MODELS = {r: "fake-model" for r in Role}
T0 = datetime(2026, 1, 5, tzinfo=UTC)


def recalled(
    item_id: str, claim: str, fuzzy: bool = False, language: Language = Language.EN
) -> RecalledItem:
    item = MemoryItem(
        id=item_id,
        agent_id="gi_test",
        created_at=T0,
        claim=claim,
        child_words=claim.lower().rstrip("."),
        language=language,
        kind=ItemKind.FACT,
        card=CardState(state=2, stability=1.0, difficulty=5.0, due=T0, last_review=T0),
    )
    strength = RecallStrength.FUZZY if fuzzy else RecallStrength.CLEAR
    return RecalledItem(item=item, strength=strength, r_eff=0.6 if fuzzy else 0.9)


def request(
    child_turn: str,
    items: list[RecalledItem] | None = None,
    mode: Mode = Mode.ANSWER_QUESTION,
    language: Language = Language.EN,
    child_age: int = 9,
) -> VoiceRequest:
    return VoiceRequest(
        agent_id="gi_test",
        session_id="s1",
        mode=mode,
        language=language,
        child_age=child_age,
        child_turn=child_turn,
        recalled=items or [],
    )


def say(*sentences: tuple[str, str, list[str]]) -> dict[str, Any]:
    return {"sentences": [{"text": t, "type": k, "memory_ids": ids} for t, k, ids in sentences]}


def _support(s: dict[str, Any], follows: bool, derives: bool) -> dict[str, Any]:
    """Taught when no derivation is needed; derived from every given memory id when it is
    and `derives`; otherwise inference."""
    if not follows or (s["needs_derivation"] and not derives):
        return {"support": "inference", "premises": []}
    if s["needs_derivation"]:
        return {"support": "derived", "premises": [m["id"] for m in s["memory"]]}
    return {"support": "taught", "premises": []}


def entail_all(
    follows: bool = True,
    feelings: tuple[str, ...] = (),
    derives: bool = False,
    metas: tuple[str, ...] = (),
    questions: tuple[str, ...] = (),
) -> Callable[[LLMRequest], dict[str, Any]]:
    """Fake verify model. Statements follow (or not); texts in `feelings` are feelings. A
    statement with numbers or terms needing derivation follows only if `derives`."""

    def respond(req: LLMRequest) -> dict[str, Any]:
        sent = json.loads(req.messages[0][1])["sentences"]
        return {
            "verdicts": [
                {
                    "index": s["index"],
                    "kind": "feeling"
                    if s["sentence"] in feelings
                    else "meta"
                    if s["sentence"] in metas
                    else "question"
                    if s["sentence"] in questions
                    else "statement",
                    **_support(s, follows, derives),
                    "reason": "fake",
                }
                for s in sent
            ]
        }

    return respond


def build_voice(
    voice_answers: Any,
    events: EventLog,
    entailment: Any = None,
) -> tuple[Voice, FakeTransport]:
    """voice_answers: one JSON answer, or a list answered in order (regeneration)."""
    if isinstance(voice_answers, list):
        queue = list(voice_answers)
        responder: Any = lambda r: queue.pop(0) if len(queue) > 1 else queue[0]  # noqa: E731
    else:
        responder = voice_answers
    transport = FakeTransport({Role.VOICE: responder, Role.VERIFY: entailment or entail_all(True)})
    llm = LLM(transport, events, MODELS, sleep=lambda s: None)
    locales = Locales()
    celebrate = {lang: locales.text(lang, "celebrate") for lang in ("en", "fr")}
    voice = Voice(
        AnthropicVoiceBackend(llm, celebrate),
        Verifier(
            llm,
            locales.stopwords(),
            locales.hedge_words(),
            [locales.text(lang, "not_taught") for lang in ("en", "fr")],
            locales.vocabulary(),
        ),
        events,
        locales,
        timer=iter(float(n) for n in range(1000)).__next__,
    )
    return voice, transport
