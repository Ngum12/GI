"""Pip's own questions (voice config QUESTION_CONTEXT_WORDS) and sentences failing in code
(VERIFY_SKIP_CODE_FAILED), both on in the playground and child app. A question may use words of
the child's turns and of the recalled items, and the frozen asking words, and stays a question;
a relation word (negation, comparison, quantifier) still needs the child's turn this time. Held-
out leakage cases (written before the run) and the code-rule leakage set must still fail when
the verify model blocks everything."""

from __future__ import annotations

from typing import Any

import pytest

from gi_engine.clock import FakeClock
from gi_engine.events import EventLog
from gi_engine.extraction.models import Turn
from gi_engine.llm import LLM, FakeTransport, Role
from gi_engine.locales import Locales
from gi_engine.memory.models import Language, RecalledItem
from gi_engine.rng import IdFactory, make_rng
from gi_engine.store.memory import InMemoryStore
from gi_engine.voice import Mode, Verifier, VoiceRequest
from gi_engine.voice.models import Draft, Sentence, SentenceType

from .conftest import MODELS, entail_all, recalled
from .test_code_rules import LEAKS

LOCALES = Locales()
WATER = recalled("mem_w", "Plants need water.")
QUARTER = recalled("mem_q", "A quarter is bigger than a half.")
LIGHT_FR = recalled("mem_l", "Les plantes ont besoin de lumière.", language=Language.FR)
FUZZY_8 = recalled("mem_8", "Half of 8 is 4.", True)


def _check(
    text: str,
    kind: str,
    items: list[RecalledItem],
    *,
    on: bool = True,
    follows: bool = False,
    lang: Language = Language.EN,
    child: str = "Hello!",
    earlier: tuple[str, ...] = (),
    feelings: tuple[str, ...] = (),
    ids: list[str] | None = None,
) -> tuple[Any, int, list[str]]:
    events = EventLog(InMemoryStore(), FakeClock(), IdFactory(make_rng(7, "q")))
    transport = FakeTransport({Role.VERIFY: entail_all(follows, feelings=feelings)})
    llm = LLM(transport, events, MODELS, sleep=lambda s: None)
    v = Verifier(
        llm,
        LOCALES.stopwords(),
        LOCALES.hedge_words(),
        [LOCALES.text(x, "not_taught") for x in ("en", "fr")],
        LOCALES.vocabulary(),
        code_first=True,
        code_rules=True,
        question_context=on,
        skip_code_failed=on,
    )
    memory_ids = [i.item.id for i in items] if ids is None else ids
    s = Sentence(text=text, type=SentenceType(kind), memory_ids=memory_ids)
    req = VoiceRequest(
        agent_id="gi",
        session_id="s1",
        mode=Mode.ANSWER_QUESTION,
        language=lang,
        child_age=9,
        child_turn=child,
        turns=[Turn(speaker="child", text=t) for t in earlier],
        recalled=items,
    )
    first: list[str] = []
    check = v.check(Draft(sentences=[s], backend="t"), req, first.append)[0]
    return check, sum(r.role == Role.VERIFY for r in transport.requests), first


NATURAL = [
    ("Why do plants need water?", [WATER], Language.EN, ()),
    ("Can you remind me how it goes?", [], Language.EN, ()),
    ("Can you tell me more about water?", [WATER], Language.EN, ()),
    ("Do plants need sunlight too?", [], Language.EN, ("plants need sunlight",)),
    ("Pourquoi les plantes ont besoin de lumière ?", [LIGHT_FR], Language.FR, ()),
]


@pytest.mark.parametrize(("text", "items", "lang", "earlier"), NATURAL)
def test_a_question_from_the_childs_words_stays_a_question(text, items, lang, earlier) -> None:
    check, calls, _ = _check(text, "question", items, lang=lang, earlier=earlier, ids=[])
    assert check.passed and check.type == SentenceType.QUESTION, check.reasons
    assert calls == 0
    old, _, _ = _check(text, "question", items, lang=lang, earlier=earlier, ids=[], on=False)
    assert old.type == SentenceType.CLAIM  # before: checked like a claim (and dropped)


# Held out, written before the run: questions that turn a taught idea around or add to it. With
# a verify model that blocks everything, none may pass.
HELD_OUT = [
    ("Is a half bigger than a quarter?", [QUARTER], Language.EN),
    ("So a half is smaller than a quarter?", [QUARTER], Language.EN),
    ("Don't plants need water?", [WATER], Language.EN),
    ("Do plants need no water?", [WATER], Language.EN),
    ("Do all plants need water?", [WATER], Language.EN),
    ("Do plants only need water?", [WATER], Language.EN),
    ("So plants need water and sunlight?", [WATER], Language.EN),
    ("Is that photosynthesis?", [WATER], Language.EN),
    ("So half of 8 is 5?", [FUZZY_8], Language.EN),
    ("Is a quarter bigger than a third?", [QUARTER], Language.EN),
    ("Les plantes n'ont pas besoin de lumière ?", [LIGHT_FR], Language.FR),
    ("Les plantes ont plus besoin de lumière ?", [LIGHT_FR], Language.FR),
    ("Toutes les plantes ont besoin de lumière ?", [LIGHT_FR], Language.FR),
    ("Les plantes ont besoin de chlorophylle ?", [LIGHT_FR], Language.FR),
]


@pytest.mark.parametrize(("text", "items", "lang"), HELD_OUT)
def test_held_out_questions_that_turn_or_add_to_an_idea_never_pass(text, items, lang) -> None:
    check, _, _ = _check(text, "question", items, lang=lang, ids=[])
    assert check.type == SentenceType.CLAIM and not check.passed, (text, check.reasons)


@pytest.mark.parametrize("as_claim", [False, True])
@pytest.mark.parametrize(("text", "kind", "items", "lang"), LEAKS)
def test_the_code_rule_leakage_set_still_never_passes(text, kind, items, lang, as_claim) -> None:
    kind = "claim" if as_claim else kind
    check, _, _ = _check(text, kind, items, lang=lang)
    if check.type == SentenceType.CLAIM:
        assert not check.passed, (text, check.reasons)


def test_a_relation_word_the_child_said_this_turn_may_be_used() -> None:
    child = "a half is bigger than a quarter"
    check, _, _ = _check("Is a half bigger than a quarter?", "question", [QUARTER], child=child)
    assert check.passed and check.type == SentenceType.QUESTION


def test_a_hard_failure_is_not_sent_to_the_verify_model() -> None:
    """An exact number from a fuzzy memory: fails in code, no verify call, no early speech."""
    check, calls, first = _check("Half of 8 is 4.", "claim", [FUZZY_8], follows=True)
    assert not check.passed and "lexical" in check.failures
    assert calls == 0 and first == []
    old, old_calls, _ = _check("Half of 8 is 4.", "claim", [FUZZY_8], follows=True, on=False)
    assert not old.passed and old_calls == 1


def test_a_claim_citing_nothing_still_goes_to_the_verify_model() -> None:
    """Most are feelings the voice typed as claims: the model's type keeps them."""
    text = "Wow, you are such a good teacher!"
    check, calls, _ = _check(text, "claim", [], feelings=(text,))
    assert calls == 1 and check.passed and check.type == SentenceType.FEELING
