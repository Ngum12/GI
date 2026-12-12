"""Fast paths (voice/fast.py), code-first verification and the app-name block (voice/verify.py).
Fake models only: the tests count the verify model's calls."""

from __future__ import annotations

import json

from gi_engine.clock import FakeClock
from gi_engine.events import EventLog
from gi_engine.extraction.models import Turn
from gi_engine.llm import LLM, FakeTransport, LLMRequest, Role
from gi_engine.locales import Locales
from gi_engine.memory.models import Language
from gi_engine.rng import IdFactory, make_rng
from gi_engine.store.memory import InMemoryStore
from gi_engine.voice import AnthropicVoiceBackend, Mode, Verifier, Voice, VoiceRequest, config
from gi_engine.voice.fast import FastPaths
from gi_engine.voice.models import Draft, Sentence, SentenceType

from .conftest import MODELS, entail_all, recalled, say

LOCALES = Locales()
WATER = recalled("mem_w", "Plants need water to grow.")


def _req(child: str, mode: Mode = Mode.ANSWER_QUESTION, **kw: object) -> VoiceRequest:
    base: dict[str, object] = {
        "agent_id": "gi",
        "session_id": "s1",
        "mode": mode,
        "language": Language.EN,
        "child_age": 9,
        "child_turn": child,
        "turn_rules": True,
        "fast_paths": True,
    }
    return VoiceRequest(**(base | kw))


def _voice(answer: dict, code_first: bool = True) -> tuple[Voice, FakeTransport]:
    events = EventLog(InMemoryStore(), FakeClock(), IdFactory(make_rng(7, "fast")))
    transport = FakeTransport({Role.VOICE: lambda r: answer, Role.VERIFY: entail_all(True)})
    llm = LLM(transport, events, MODELS, sleep=lambda s: None)
    celebrate = {lang: LOCALES.text(lang, "celebrate") for lang in ("en", "fr")}
    verifier = Verifier(
        llm,
        LOCALES.stopwords(),
        LOCALES.hedge_words(),
        [LOCALES.text(lang, "not_taught") for lang in ("en", "fr")],
        LOCALES.vocabulary(),
        code_first=code_first,
    )
    return Voice(AnthropicVoiceBackend(llm, celebrate), verifier, events, LOCALES), transport


def _calls(t: FakeTransport, role: Role) -> int:
    return sum(r.role == role for r in t.requests)


# ---------------------------------------------------------------------------- fast paths


def test_greetings_and_thanks_get_a_fixed_line_with_no_model() -> None:
    fast = FastPaths(LOCALES)
    hi = fast.reply(_req("Hi Pip!", Mode.REACT))
    assert hi is not None and hi[0] == config.FAST_GREETING
    assert hi[1].text in fast.lines("greeting", "en")
    thanks = fast.reply(_req("Merci beaucoup !", Mode.REACT, language=Language.FR))
    assert thanks is not None and thanks[0] == config.FAST_THANKS
    assert thanks[1].text in fast.lines("thanks", "fr")
    # teaching that starts with a greeting is not a greeting
    assert fast.reply(_req("Hi, plants need water.", Mode.REACT)) is None


def test_a_fast_line_is_never_the_one_said_last() -> None:
    fast = FastPaths(LOCALES)
    first = fast.reply(_req("hello", Mode.REACT))
    assert first is not None
    turns = [Turn(speaker="child", text="hello"), Turn(speaker="gi", text=first[1].text)]
    again = fast.reply(_req("hello", Mode.REACT, turns=turns))
    assert again is not None and again[1].text != first[1].text


def test_questions_with_nothing_or_only_fuzzy_memory_get_fixed_lines() -> None:
    fast = FastPaths(LOCALES)
    none = fast.reply(_req("Why is the sky blue?", recalled=[WATER]))
    assert none is not None and none[0] == config.FAST_NOT_TAUGHT
    fuzzy = recalled("mem_f", "Plants need water to grow.", fuzzy=True)
    hazy = fast.reply(_req("What do plants need?", recalled=[fuzzy]))
    assert hazy is not None and hazy[0] == config.FAST_FUZZY
    assert fast.reply(_req("What do plants need?", recalled=[WATER])) is None  # the model answers


def test_a_teaching_whose_extraction_is_running_gets_the_turns_question() -> None:
    fast = FastPaths(LOCALES)
    got = fast.reply(_req("Roots drink water.", Mode.REACT, teaching_pending=True))
    assert got is not None and got[0] == config.FAST_QUESTION
    assert got[1].type == SentenceType.QUESTION
    assert got[1].text in fast._rules.lines("why", "en")  # the first type in turn
    asked = [got[1].text]
    nxt = fast.reply(_req("Leaves are green.", Mode.REACT, teaching_pending=True, asked=asked))
    assert nxt is not None and nxt[1].text in fast._rules.lines("how", "en")


def test_no_fast_path_when_off_or_when_the_child_is_leaving() -> None:
    fast = FastPaths(LOCALES)
    assert fast.reply(_req("hello", Mode.REACT, fast_paths=False)) is None
    assert fast.reply(_req("I have to go now", Mode.REACT, teaching_pending=True)) is None


def test_a_fast_turn_calls_no_model_and_is_logged() -> None:
    voice, transport = _voice(say(("unused", "claim", [])))
    turn = voice.respond(_req("Thank you!", Mode.REACT))
    assert turn.backend == f"{config.FAST_BACKEND_PREFIX}{config.FAST_THANKS}"
    assert transport.requests == []


def test_every_fast_line_claims_nothing() -> None:
    """No number in any fast line or sound, and every word is common or Pip's own."""
    v = Verifier(None, LOCALES.stopwords(), vocabulary=LOCALES.vocabulary())
    for lang, lines in FastPaths(LOCALES).all_lines().items():
        for line in lines:
            assert not v._num(line), (lang, line)
            assert v.corrects(line) is False, (lang, line)


# ---------------------------------------------------------------------------- code first


def test_a_word_for_word_restatement_passes_with_no_verify_call() -> None:
    voice, transport = _voice(say(("You said plants need water to grow.", "claim", ["mem_w"])))
    turn = voice.respond(_req("What do plants need to grow?", recalled=[WATER], fast_paths=False))
    assert turn.text == "You said plants need water to grow."
    assert _calls(transport, Role.VERIFY) == 0
    assert any(config.CODE_FIRST in r for c in turn.checks for r in c.reasons)


def test_anything_less_certain_goes_to_the_verify_model() -> None:
    cases = [
        ("Plants need lots of water to grow.", [WATER]),  # reworded
        ("Plants need water to grow.", [recalled("mem_w", "Plants need water to grow.", True)]),
        ("Actually, plants need water to grow.", [WATER]),  # a correction phrase
    ]
    for text, items in cases:
        voice, transport = _voice(say((text, "claim", [items[0].item.id])))
        voice.respond(_req("What do plants need to grow?", recalled=items, fast_paths=False))
        assert _calls(transport, Role.VERIFY) == 1, text


def test_code_first_off_sends_every_claim_to_the_verify_model() -> None:
    voice, transport = _voice(say(("Plants need water to grow.", "claim", ["mem_w"])), False)
    voice.respond(_req("What do plants need to grow?", recalled=[WATER], fast_paths=False))
    assert _calls(transport, Role.VERIFY) == 1


def test_only_the_other_sentences_reach_the_verify_model() -> None:
    seen: list[str] = []

    def verify(r: LLMRequest) -> dict:
        sent = json.loads(r.messages[0][1])["sentences"]
        seen.extend(s["sentence"] for s in sent)
        return entail_all(True)(r)

    voice, transport = _voice(
        say(
            ("Plants need water to grow.", "claim", ["mem_w"]),
            ("So they drink a lot.", "claim", ["mem_w"]),
        )
    )
    transport.responders[Role.VERIFY] = verify
    voice.respond(_req("What do plants need to grow?", recalled=[WATER], fast_paths=False))
    assert seen == ["So they drink a lot."]


def test_the_first_sentence_is_announced_before_the_verify_model_is_asked() -> None:
    order: list[str] = []

    def verify(r: LLMRequest) -> dict:
        order.append("verify")
        return entail_all(True)(r)

    voice, transport = _voice(
        say(
            ("Plants need water to grow.", "claim", ["mem_w"]),
            ("So they drink a lot.", "claim", ["mem_w"]),
        )
    )
    transport.responders[Role.VERIFY] = verify
    voice.on_passed = lambda text: order.append(text)
    voice.respond(_req("What do plants need to grow?", recalled=[WATER], fast_paths=False))
    assert order[:2] == ["Plants need water to grow.", "verify"]


def test_a_rejected_draft_is_announced() -> None:
    rejected: list[list[str]] = []
    voice, transport = _voice(say(("Plants need music to grow.", "claim", ["mem_w"])))
    transport.responders[Role.VERIFY] = entail_all(False)
    voice.on_rejected = rejected.append
    voice.respond(_req("What do plants need to grow?", recalled=[WATER], fast_paths=False))
    assert rejected and rejected[0] == ["Plants need music to grow."]


# ---------------------------------------------------------------------------- the app's name


def test_the_app_name_is_blocked_unless_the_child_said_it() -> None:
    v = Verifier(None, LOCALES.stopwords(), vocabulary=LOCALES.vocabulary())
    for text in ("Keyoŋe, I'm Pip!", "I live in Keyonge.", "keyone is fun"):
        draft = Draft(
            sentences=[Sentence(text=text, type=SentenceType.META, memory_ids=[])], backend="t"
        )
        assert not v.check(draft, _req("Hello Pip"))[0].passed, text
    claim = Sentence(
        text="Keyoŋe plants need water to grow.", type=SentenceType.CLAIM, memory_ids=["mem_w"]
    )
    checks = v.check(Draft(sentences=[claim], backend="t"), _req("Hi", recalled=[WATER]))
    assert not checks[0].passed and config.APP_NAME in " ".join(checks[0].reasons)
    hello = Sentence(text="Keyoŋe is fun!", type=SentenceType.FEELING, memory_ids=[])
    assert v._app_named(hello, _req("Hello Pip"))
    assert v._app_named(hello, _req("Do you like Keyoŋe?")) == []  # the child said it
