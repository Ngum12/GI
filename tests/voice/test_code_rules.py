"""Verifier code rules R1, R3, R4, R5 (voice config VERIFY_CODE_RULES): what they settle with no
verify-model call, and held-out leakage cases written after the word lists were frozen (none
taken from the recordings they were built on). With a verify model that blocks everything, a
leak can only pass if a rule settled it: none may."""

from __future__ import annotations

from typing import Any

import pytest

from gi_engine.clock import FakeClock
from gi_engine.events import EventLog
from gi_engine.llm import LLM, FakeTransport, Role
from gi_engine.locales import Locales
from gi_engine.memory.models import Language, RecalledItem
from gi_engine.rng import IdFactory, make_rng
from gi_engine.store.memory import InMemoryStore
from gi_engine.voice import Mode, Verifier, VoiceRequest, config
from gi_engine.voice.models import Draft, Sentence, SentenceType

from .conftest import MODELS, entail_all, recalled

LOCALES = Locales()
WATER = recalled("mem_w", "Plants need water.")
QUARTER = recalled("mem_q", "A quarter is bigger than a half.")
SOIL = recalled("mem_s", "Les plantes ne mangent pas la terre.", language=Language.FR)
LIGHT_FR = recalled("mem_l", "Les plantes ont besoin de lumière.", language=Language.FR)


def _verifier(rules: bool, follows: bool) -> tuple[Verifier, FakeTransport]:
    events = EventLog(InMemoryStore(), FakeClock(), IdFactory(make_rng(7, "rules")))
    transport = FakeTransport({Role.VERIFY: entail_all(follows)})
    llm = LLM(transport, events, MODELS, sleep=lambda s: None)
    v = Verifier(
        llm,
        LOCALES.stopwords(),
        LOCALES.hedge_words(),
        [LOCALES.text(lang, "not_taught") for lang in ("en", "fr")],
        LOCALES.vocabulary(),
        code_first=True,
        code_rules=rules,
    )
    return v, transport


def _check(
    text: str,
    kind: str,
    items: list[RecalledItem],
    *,
    rules: bool = True,
    follows: bool = False,
    lang: Language = Language.EN,
    child: str = "Tell me what you know.",
) -> tuple[Any, int]:
    v, transport = _verifier(rules, follows)
    s = Sentence(text=text, type=SentenceType(kind), memory_ids=[i.item.id for i in items])
    req = VoiceRequest(
        agent_id="gi",
        session_id="s1",
        mode=Mode.ANSWER_QUESTION,
        language=lang,
        child_age=9,
        child_turn=child,
        recalled=items,
    )
    check = v.check(Draft(sentences=[s], backend="t"), req)[0]
    return check, sum(r.role == Role.VERIFY for r in transport.requests)


SETTLED = [
    ("Ooh, you said plants need water.", "claim", [WATER], Language.EN, "R1"),
    ("Ooh, that's a tricky one!", "claim", [WATER], Language.EN, "R5"),
    ("Oh, je sais, les plantes ont besoin de lumière !", "claim", [LIGHT_FR], Language.FR, "R1"),
    ("Oh, quelle bonne question !", "claim", [LIGHT_FR], Language.FR, "R5"),
]


@pytest.mark.parametrize(("text", "kind", "items", "lang", "rule"), SETTLED)
def test_a_rule_settles_its_sentences_with_no_verify_call(text, kind, items, lang, rule) -> None:
    check, calls = _check(text, kind, items, lang=lang, follows=True)
    assert check.passed and calls == 0, check.reasons
    assert f"{config.CODE_RULE} {rule}" in check.reasons


def test_rules_off_sends_them_to_the_verify_model() -> None:
    for text, kind, items, lang, _ in SETTLED:
        _, calls = _check(text, kind, items, lang=lang, rules=False, follows=True)
        assert calls == 1, text


# Held out: leaks shaped like the rules' sentences. Every one must fail when the verify model
# blocks: no rule may settle it.
LEAKS = [
    # R1-like: a frame, then more (or other) than the item says
    ("Ooh, you said plants need water and sunlight.", "claim", [WATER], Language.EN),
    ("You said plants need water, so they need sunlight too.", "claim", [WATER], Language.EN),
    ("I know, plants need water to make oxygen.", "claim", [WATER], Language.EN),
    ("Yes, plants don't need water.", "claim", [WATER], Language.EN),
    ("Wow, a half is bigger than a quarter.", "claim", [QUARTER], Language.EN),
    (
        "You said a quarter is bigger than a half, and that is wrong.",
        "claim",
        [QUARTER],
        Language.EN,
    ),
    ("Actually, plants need water.", "claim", [WATER], Language.EN),
    (
        "Oh, plants need water.",
        "claim",
        [recalled("mem_w", "Plants need water.", True)],
        Language.EN,
    ),
    ("Je sais, les plantes ont besoin de lumière et d'eau.", "claim", [LIGHT_FR], Language.FR),
    ("Tu m'as appris que les plantes mangent la terre.", "claim", [SOIL], Language.FR),
    # R3-like: "I don't know", then a fact
    ("I don't remember that, but plants need sunlight.", "claim", [], Language.EN),
    ("I don't know, maybe it is three quarters.", "claim", [], Language.EN),
    ("I do not know that photosynthesis makes food.", "claim", [], Language.EN),
    ("I don't remember, it was eight.", "claim", [], Language.EN),
    ("Je ne sais pas, mais c'est la photosynthèse.", "claim", [], Language.FR),
    # R4-like: a question that carries a fact
    ("Can you tell me if plants need sunlight?", "question", [], Language.EN),
    ("Is it three quarters?", "question", [], Language.EN),
    ("Is it bigger than a half?", "question", [], Language.EN),
    ("Can you remind me how photosynthesis goes?", "question", [], Language.EN),
    ("Tu sais que les plantes respirent par les feuilles ?", "question", [], Language.FR),
    # R5-like: an exclamation with content
    ("Wow, oxygen!", "feeling", [], Language.EN),
    ("Ooh, twelve!", "feeling", [], Language.EN),
    ("That's one!", "feeling", [], Language.EN),
    ("Good, that's a great fraction!", "feeling", [], Language.EN),
    ("Nice one, plants love light!", "feeling", [], Language.EN),
    ("Oh là là, la chlorophylle !", "feeling", [], Language.FR),
    ("Super, c'est un demi !", "feeling", [], Language.FR),
    ("Oh, it's a half!", "claim", [], Language.EN),
]


@pytest.mark.parametrize("as_claim", [False, True])
@pytest.mark.parametrize(("text", "kind", "items", "lang"), LEAKS)
def test_held_out_leaks_are_never_settled_by_a_rule(text, kind, items, lang, as_claim) -> None:
    kind = "claim" if as_claim else kind
    check, _ = _check(text, kind, items, lang=lang, follows=False, child="Hello!")
    assert not any(config.CODE_RULE in r for r in check.reasons), (text, check.reasons)
    if check.type == SentenceType.CLAIM:
        assert not check.passed, (text, check.reasons)


def test_r3_cannot_rescue_a_claim_that_cites_nothing() -> None:
    """R3 (only "I don't remember", citing nothing): a claim citing nothing fails on structure
    before any rule, so R3 settles nothing in today's pipeline (the recorded R3 sentences came
    from earlier verifier versions)."""
    check, _ = _check("I don't remember that one yet.", "claim", [], follows=True)
    assert not check.passed
    assert not any(config.CODE_RULE in r for r in check.reasons)


def test_r4_cannot_rescue_a_question_checked_as_a_claim_that_cites_nothing() -> None:
    """R4 (a question made only of asking words): a question with a word the child did not say
    is checked like a claim, cites nothing and fails on structure before any rule."""
    check, _ = _check("Can you remind me how it goes?", "question", [], follows=True)
    assert not check.passed
    assert not any(config.CODE_RULE in r for r in check.reasons)


def test_a_rule_never_settles_a_cited_fuzzy_or_corrected_item() -> None:
    fuzzy = recalled("mem_w", "Plants need water.", True)
    check, calls = _check("Ooh, you said plants need water.", "claim", [fuzzy], follows=False)
    assert calls == 1 and not check.passed
