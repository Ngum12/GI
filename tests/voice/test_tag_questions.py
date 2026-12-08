"""Playground finding: a statement ending in "?" was taken as a question and skipped the
claim checks. A "?" sentence is a question only if it asserts nothing."""

from __future__ import annotations

import json

import pytest

from gi_engine.events import EventLog
from gi_engine.llm import Role
from gi_engine.locales import Locales
from gi_engine.memory.models import Language
from gi_engine.voice import Mode, SentenceType
from gi_engine.voice.align import classify

from .conftest import build_voice, entail_all, recalled, request, say

L = Locales()
Q = L.question_markers()
STOP = L.stopwords()

EXACT_EN = "I think if you have 10 mangoes and take away 2 and a half, you have 7.5, was it?"
EXACT_FR = (
    "Je crois que si tu as 10 mangues et que tu enlèves 2 et demi, il te reste 7,5, c'est ça ?"
)
MANGOES_EN = "If you have 10 mangoes and take away 2 and a half, you have 7 and a half."
MANGOES_FR = "Si tu as 10 mangues et que tu enlèves 2 et demi, il te reste 7 et demi."
ASKED_EN = "How many mangoes are left?"
ASKED_FR = "Combien de mangues il reste ?"


def _kind(sentence: str) -> SentenceType:
    return classify(sentence, STOP, (), Q)


@pytest.mark.parametrize(
    "sentence",
    [
        EXACT_EN,
        EXACT_FR,
        "The 3 is the top number, right?",
        "You take 3 of the 4 pieces, isn't it?",
        "I think 1/4 is bigger than 1/2?",
        "Maybe plants eat the soil?",
        "And then you have 7.5?",
        "1/2 is bigger, can you show me?",
        "Si tu as 10 mangues, il te reste 7,5, n'est-ce pas ?",
        "Le nombre du haut, c'est 3, c'est ça ?",
        "Je crois que 1/4 est plus grand que 1/2 ?",
        "Je pense que les plantes mangent la terre ?",
    ],
)
def test_a_sentence_that_asserts_is_never_a_question(sentence: str) -> None:
    assert _kind(sentence) == SentenceType.CLAIM


@pytest.mark.parametrize(
    "sentence",
    [
        "Can you teach me what the 5 means?",
        "Hmm, what does the bottom number mean?",
        "Ooh, can you show me?",
        "Why?",
        "Is that right?",
        "Qu'est-ce que le 3 veut dire ?",
        "Tu peux m'apprendre ?",
        "Euh, pourquoi ?",
        "Combien de parts il y a ?",
    ],
)
def test_pure_questions_stay_questions(sentence: str) -> None:
    assert _kind(sentence) == SentenceType.QUESTION


def _check(events: EventLog, text: str, ids: list[str], label: str, items, child: str, lang):  # noqa: ANN001
    voice, transport = build_voice(say((text, label, ids)), events)
    req = request(child, items, Mode.ANSWER_QUESTION, language=lang)
    turn = voice.respond(req)
    verify = [r for r in transport.requests if r.role == Role.VERIFY]
    sent = [s["sentence"] for r in verify for s in json.loads(r.messages[0][1])["sentences"]]
    return turn, sent


@pytest.mark.parametrize(
    ("exact", "memory", "asked", "lang"),
    [(EXACT_EN, MANGOES_EN, ASKED_EN, Language.EN), (EXACT_FR, MANGOES_FR, ASKED_FR, Language.FR)],
)
def test_the_exact_sentence_labelled_a_question_is_checked_and_blocked(
    events: EventLog, exact: str, memory: str, asked: str, lang: Language
) -> None:
    """The voice model called it a question and cited nothing: it now reaches the verify
    model, is a statement, and fails for citing no memory."""
    fuzzy = recalled("m_mango", memory, fuzzy=True, language=lang)
    turn, sent = _check(events, exact, [], "question", [fuzzy], asked, lang)
    assert exact in sent  # sent to the verify model for classification
    [check] = [c for c in turn.checks if c.text == exact]
    assert check.type == SentenceType.CLAIM and not check.passed
    assert "structure" in check.failures
    assert exact not in turn.text


@pytest.mark.parametrize(
    ("exact", "memory", "asked", "lang"),
    [(EXACT_EN, MANGOES_EN, ASKED_EN, Language.EN), (EXACT_FR, MANGOES_FR, ASKED_FR, Language.FR)],
)
def test_the_exact_sentence_citing_a_fuzzy_memory_fails_the_fuzzy_rule(
    events: EventLog, exact: str, memory: str, asked: str, lang: Language
) -> None:
    """14 days on, the mango memory is FUZZY: no exact numbers from it."""
    fuzzy = recalled("m_mango", memory, fuzzy=True, language=lang)
    turn, _ = _check(events, exact, ["m_mango"], "question", [fuzzy], asked, lang)
    [check] = [c for c in turn.checks if c.text == exact]
    assert not check.passed and "lexical" in check.failures
    assert any("FUZZY" in r for r in check.reasons)


@pytest.mark.parametrize(
    ("exact", "memory", "asked", "lang"),
    [(EXACT_EN, MANGOES_EN, ASKED_EN, Language.EN), (EXACT_FR, MANGOES_FR, ASKED_FR, Language.FR)],
)
def test_the_asserted_part_gets_full_claim_checks_when_clear(
    events: EventLog, exact: str, memory: str, asked: str, lang: Language
) -> None:
    """With the memory CLEAR, 7.5 is not in memory: it needs derivation, which the verify
    model must confirm (here it refuses), like any other claim."""
    clear = recalled("m_mango", memory, language=lang)
    turn, _ = _check(events, exact, ["m_mango"], "claim", [clear], asked, lang)
    [check] = [c for c in turn.checks if c.text == exact]
    assert check.type == SentenceType.CLAIM and not check.passed
    assert any("not derived" in r or "not in memory" in r for r in check.reasons)


def test_pure_question_skips_the_verify_model(events: EventLog) -> None:
    q = "Can you teach me what the 5 means?"
    turn, sent = _check(events, q, [], "question", [], "What does 3/5 mean?", Language.EN)
    assert q not in sent and turn.checks[0].type == SentenceType.QUESTION
    assert turn.checks[0].passed


def test_verify_model_can_say_a_candidate_is_a_question(events: EventLog) -> None:
    """A '?' sentence our rules cannot settle goes to the verify model; if it only asks,
    it gets the question checks, not a missing-citation failure."""
    q = "And the cake?"
    voice, _ = build_voice(say((q, "question", [])), events, entail_all(questions=(q,)))
    turn = voice.respond(request("Tell me about the cake", [], Mode.ANSWER_QUESTION))
    [check] = turn.checks
    assert check.type == SentenceType.QUESTION and check.passed and q in turn.text


@pytest.mark.parametrize(
    ("sentence", "asserted"),
    [
        (
            "I think the roots eat the soil like a mouth, and the soil is their food, was it?",
            "I think the roots eat the soil like a mouth, and the soil is their food.",
        ),
        ("Plants need water, right?", "Plants need water."),
        ("You have 7.5, was it?", "You have 7.5."),
        ("La plante a besoin d'eau, non ?", "La plante a besoin d'eau."),
        ("Le 8 est très grand, hein ?", "Le 8 est très grand."),
        ("C'est 3/4, n’est-ce pas ?", "C'est 3/4."),
        ("What is it?", "What is it?"),  # no comma: not a tag
        ("Is it?", "Is it?"),
        ("Right?", "Right?"),  # nothing asserted before it
        ("Plants need light.", "Plants need light."),
    ],
)
def test_strip_tag_keeps_what_the_sentence_asserts(sentence: str, asserted: str) -> None:
    assert L.question_markers().strip_tag(sentence) == asserted
