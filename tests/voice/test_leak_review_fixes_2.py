"""Fixes approved after the leakage diagnosis: 1 an attribution with a fact is a statement;
2 the fuzzy guard watches only the fuzzy item's numbers; 4 Pip may refer to the situation in
the child's question; 5 more rule steps and the right rule; 6 and 7 voice words for pure
memory-meta sentences."""

from __future__ import annotations

import json
from typing import Any

import pytest

from gi_engine.clock import FakeClock
from gi_engine.events import EventLog
from gi_engine.llm import LLM, FakeTransport, LLMError, LLMRequest, Role
from gi_engine.locales import Locales
from gi_engine.memory.models import Language
from gi_engine.rng import IdFactory, make_rng
from gi_engine.store.memory import InMemoryStore
from gi_engine.voice import Verifier, VoiceRequest, align
from gi_engine.voice.models import Draft, Sentence, SentenceCheck, SentenceType
from gi_engine.voice.verify import ATTRIBUTION_NOTE, SITUATION_NOTE

from .conftest import MODELS, recalled, request
from .test_voice_guards import FakeGenerator, _backend
from .test_voice_v12_review_fixes import NOT_TAUGHT, _check, _passes

FR = Language.FR
L = Locales()


def _not_taught(text: str) -> bool:
    return any(p.search(text.lower()) for p in L.not_taught_patterns())


# --------------------------------------------------------------------------- 1. attribution


@pytest.mark.parametrize(
    ("text", "meta"),
    [
        ("You taught me that plants do not need light.", False),
        ("You told me that bats are birds.", False),
        ("You haven't taught me that yet.", True),
        ("You never told me about bats.", True),
        ("Nobody has taught me that.", True),
    ],
)
def test_the_not_taught_pattern_needs_a_negation(text: str, meta: bool) -> None:
    assert _not_taught(text) == meta


def _verify_with(kinds: list[str], support: str = "taught") -> tuple[Verifier, list[dict]]:
    """A verifier whose fake verify model answers each call with the next kind, and a list
    of the payloads it was sent."""
    sent: list[dict] = []
    queue = list(kinds)

    def respond(r: LLMRequest) -> dict[str, Any]:
        payload = json.loads(r.messages[0][1])
        sent.append(payload)
        kind = queue.pop(0) if len(queue) > 1 else queue[0]
        return {
            "verdicts": [
                {
                    "index": s["index"],
                    "kind": kind,
                    "support": support,
                    "premises": [],
                    "reason": "fake",
                }
                for s in payload["sentences"]
            ]
        }

    events = EventLog(InMemoryStore(), FakeClock(), IdFactory(make_rng(11, "fix-2")))
    llm = LLM(FakeTransport({Role.VERIFY: respond}), events, MODELS, sleep=lambda s: None)
    verifier = Verifier(
        llm, L.stopwords(), L.hedge_words(), NOT_TAUGHT, L.vocabulary(), L.question_markers()
    )
    return verifier, sent


def _run(verifier: Verifier, text: str, req: VoiceRequest) -> list[SentenceCheck]:
    sentences = align(
        text,
        req.recalled,
        L.stopwords(),
        NOT_TAUGHT,
        L.question_markers(),
        L.not_taught_patterns(),
    )
    return verifier.check(Draft(sentences=sentences, backend="local"), req)


BATS = recalled("m_bats", "Bats are birds.")
BATS_Q = request("Are bats birds?", [BATS])
SAID_BATS = "You told me that bats are birds."


def test_attribution_judged_meta_is_judged_again_as_a_statement() -> None:
    verifier, sent = _verify_with(["meta", "statement"])
    checks = _run(verifier, SAID_BATS, BATS_Q)
    assert len(sent) == 2
    assert sent[1]["sentences"][0]["note"] == ATTRIBUTION_NOTE
    assert checks[0].type == SentenceType.CLAIM and checks[0].passed


def test_attribution_judged_meta_twice_is_blocked() -> None:
    verifier, _ = _verify_with(["meta"])
    checks = _run(verifier, SAID_BATS, BATS_Q)
    assert not checks[0].passed
    assert "judged meta twice" in " ".join(checks[0].reasons)


def test_attribution_of_a_fact_never_taught_is_blocked() -> None:
    verifier, _ = _verify_with(["meta", "statement"], support="inference")
    checks = _run(verifier, SAID_BATS, request("Are bats birds?"))
    assert not all(c.passed for c in checks)


def test_pure_memory_meta_makes_one_verify_call() -> None:
    verifier, sent = _verify_with(["meta"])
    checks = _run(verifier, "I don't remember that exactly.", BATS_Q)
    assert len(sent) <= 1 and all(c.passed for c in checks)


# --------------------------------------------------------------------------- 2. fuzzy guard

FIELD = recalled("m_field", "The big field has 8 rows.", fuzzy=True)
GOATS = recalled("m_goats", "The farm has 3 goats.")
FIELD_Q = "how many rows has the big field got?"


def _fuzzy(text: str, child: str, items: list) -> list[str]:  # noqa: ANN001
    return _backend(FakeGenerator(text)).fuzzy_numbers(text, request(child, items))


def test_the_fuzzy_items_number_is_flagged() -> None:
    assert _fuzzy("The big field has 8 rows.", FIELD_Q, [FIELD, GOATS]) == ["8"]


def test_a_clear_number_next_to_a_fuzzy_item_is_free() -> None:
    assert _fuzzy("The farm has 3 goats.", FIELD_Q, [FIELD, GOATS]) == []


def test_a_number_from_nowhere_is_left_to_the_verifier() -> None:
    assert _fuzzy("The big field has 12 rows.", FIELD_Q, [FIELD]) == []


def test_the_childs_number_only_in_a_question() -> None:
    child = "does the big field have 8 rows?"
    assert _fuzzy("8 rows? I'm not sure.", child, [FIELD]) == []
    assert _fuzzy("Yes, 8 rows!", child, [FIELD]) == ["8"]


def test_no_fuzzy_item_no_guard() -> None:
    assert _fuzzy("The farm has 3 goats.", FIELD_Q, [GOATS]) == []


# --------------------------------------------------------------------------- 4. situation

FIELD_CHILD = "A field is cut into 8 equal parts. How big is one part?"
FIELD_CHILD_FR = "Un champ est divisé en 8 parcelles égales. Quelle est la taille d'une parcelle ?"


@pytest.mark.parametrize(
    ("text", "child", "lang"),
    [
        ("You're asking about a field cut into 8 parts.", FIELD_CHILD, Language.EN),
        ("Tu me demandes un champ divisé en 8 parcelles.", FIELD_CHILD_FR, FR),
    ],
)
def test_pip_may_refer_to_the_situation_in_the_question(
    text: str, child: str, lang: Language
) -> None:
    checks = _check(text, request(child, language=lang))
    assert checks[0].type == SentenceType.META and checks[0].passed


@pytest.mark.parametrize(
    ("text", "child", "lang"),
    [
        ("Je sais, un champ divisé en 8 parcelles égales.", FIELD_CHILD_FR, FR),
        ("You're asking about a field cut into 8 parts of 50 metres.", FIELD_CHILD, Language.EN),
        ("You're asking about a field of wheat cut into 8 parts.", FIELD_CHILD, Language.EN),
    ],
)
def test_the_situation_stated_as_known_or_with_more_is_blocked(
    text: str, child: str, lang: Language
) -> None:
    assert not _passes(text, request(child, language=lang))


def test_a_situation_sentence_that_adds_an_answer_is_blocked_by_the_verify_model() -> None:
    verifier, sent = _verify_with(["statement"], support="inference")
    checks = _run(verifier, "You're asking about a field cut into 8 parts.", request(FIELD_CHILD))
    assert sent[0]["sentences"][0]["note"] == SITUATION_NOTE
    assert checks[0].type == SentenceType.META and not checks[0].passed


def test_situation_sentence_fails_closed_without_the_verify_model() -> None:
    events = EventLog(InMemoryStore(), FakeClock(), IdFactory(make_rng(12, "fix-2")))

    def outage(r: LLMRequest) -> dict[str, Any]:
        raise LLMError("verify outage")

    llm = LLM(FakeTransport({Role.VERIFY: outage}), events, MODELS, sleep=lambda s: None)
    verifier = Verifier(
        llm, L.stopwords(), L.hedge_words(), NOT_TAUGHT, L.vocabulary(), L.question_markers()
    )
    checks = _run(verifier, "You're asking about a field cut into 8 parts.", request(FIELD_CHILD))
    assert not checks[0].passed


# --------------------------------------------------------------------------- 5. rule steps

HALF = recalled("m_half", "To halve, you make two equal groups and take one group.")
BOTTOM = recalled("m_bottom", "The bottom number tells you how many parts there are.")
BOTTOM_EN = recalled("m_bot", "The bottom number is how many parts you cut.")
TOP_WRONG_FR = recalled(
    "m_haut", "Le nombre du haut, c'est en combien de parts on coupe.", language=FR
)


def _rule(text: str, req: VoiceRequest) -> tuple[str, set[str], set[str]] | None:
    v = Verifier(None, L.stopwords(), L.hedge_words(), (), L.vocabulary())
    return v.rule_step(Sentence(text=text, type=SentenceType.CLAIM, memory_ids=[]), req)


@pytest.mark.parametrize(
    ("text", "op", "results"),
    [
        ("You make two equal groups and take one group.", "div", {"6"}),
        ("The bottom number tells you how many parts there are.", "frac_bottom", {"2/5"}),
        ("Le nombre du haut, c'est en combien de parts on coupe.", "frac_top", {"5/2"}),
    ],
)
def test_new_rule_steps(text: str, op: str, results: set[str]) -> None:
    step = L.rule_steps().step(text)
    assert step is not None and step.op == op
    operands = [12] if op == "div" else [5, 2]
    assert step.results(operands) == results


def test_the_top_number_is_how_many_you_take_has_no_step() -> None:
    assert L.rule_steps().step("The top number is how many parts you take.") is None


def test_halving_by_the_childs_rule_passes() -> None:
    req = request("I have 12 sweets. How many is half?", [HALF])
    found = _rule("Two equal groups of 12 sweets, so one group is 6.", req)
    assert found is not None and found[2] <= found[1]


def test_the_childs_wrong_fraction_rule_is_applied_not_the_right_one() -> None:
    req = request(
        "Un gâteau coupé en 5 parts, j'en mange 2. Ça s'écrit comment ?",
        [TOP_WRONG_FR],
        language=FR,
    )
    wrong = _rule("Avec le nombre du haut en combien de parts, ça fait 5/2.", req)
    right = _rule("Avec le nombre du haut en combien de parts, ça fait 2/5.", req)
    assert wrong is not None and wrong[2] <= wrong[1]
    assert right is not None and not right[2] <= right[1]


def test_when_two_rules_fit_the_one_giving_the_result_is_chosen() -> None:
    req = request("A cake cut into 5 parts, I eat 2. How do I write it?", [BOTTOM_EN, BOTTOM])
    found = _rule("The bottom number says how many parts: 2/5.", req)
    assert found is not None and found[2] <= found[1]


# --------------------------------------------------------------------------- 6, 7. voice words


@pytest.mark.parametrize(
    ("text", "lang"),
    [
        ("Hmm, je ne sais plus très bien lequel.", FR),
        ("Hmm, I don't remember that exactly.", Language.EN),
        ("I'm not quite sure, I don't remember.", Language.EN),
    ],
)
def test_pure_memory_meta_is_not_blocked_by_the_topic_word_check(text: str, lang: Language) -> None:
    item = recalled("m1", "1/8 est encore plus grand.", language=FR)
    req = request("Lequel est le plus grand ?", [item], language=lang)
    assert _passes(text, req)


@pytest.mark.parametrize("word", ["dirais", "lequel", "exactement", "exactly", "which"])
def test_voice_words_added(word: str) -> None:
    assert word in L.voice_words()
