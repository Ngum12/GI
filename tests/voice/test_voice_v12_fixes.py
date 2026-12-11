"""Engine fixes from the review of voice v1 (step 4): voice words and name, not-taught lines as
meta, subject kept, questions that state a fact, and the close move."""

from __future__ import annotations

import json
from typing import Any

import pytest

from gi_engine.events import EventKind, EventLog
from gi_engine.llm import LLMRequest
from gi_engine.locales import Locales
from gi_engine.memory.models import Language
from gi_engine.voice import Mode, Sentence, SentenceType, Verifier, align
from models.voice.finetune.runtime_prompt import RuntimePrompt

from .conftest import build_voice, entail_all, recalled, request, say

MOLES = recalled("m_moles", "Moles dig tunnels under the ground.")
TAUPES = recalled("m_taupes", "Les taupes creusent des tunnels.", language=Language.FR)
MARKET = recalled("m_market", "Ama goes to the market on Saturday to buy mangoes.")
HENS = recalled("m_hens", "Hens lay eggs in the straw.")


def checks_of(events: EventLog) -> list[dict]:
    return [c for e in events.all(kind=EventKind.VERIFY) for c in e.payload.get("checks", [])]


def _verifier() -> Verifier:
    locales = Locales()
    return Verifier(None, locales.stopwords(), locales.hedge_words(), (), locales.vocabulary())


# --------------------------------------------------------------------------- a. voice words, name


def test_voice_words_and_own_name_are_not_new_facts(events: EventLog) -> None:
    turn_text = "Pip loves this! I'll keep it in my memory for you."
    answer = say(
        ("Pip loves this!", "feeling", []), ("I'll keep it in my memory for you.", "meta", [])
    )
    voice, _ = build_voice(
        answer,
        events,
        entailment=entail_all(
            feelings=("Pip loves this!",), metas=("I'll keep it in my memory for you.",)
        ),
    )
    turn = voice.respond(request("Hens lay eggs in the straw.", [HENS], mode=Mode.REACT))
    assert turn.text == turn_text and not turn.fallback_used


def test_another_name_is_still_blocked(events: EventLog) -> None:
    answer = say(("Wow, Kwame loves this!", "feeling", []))
    voice, _ = build_voice(
        answer, events, entailment=entail_all(feelings=("Wow, Kwame loves this!",))
    )
    voice.respond(request("Hens lay eggs in the straw.", [HENS], mode=Mode.REACT))
    assert any("names not in context: kwame" in r for c in checks_of(events) for r in c["reasons"])


# --------------------------------------------------------------------------- b. not-taught as meta


@pytest.mark.parametrize(
    "text",
    [
        "Nobody has taught me that yet.",
        "I haven't learned that one yet.",
        "That one is not in my memory.",
        "Personne ne m'a encore appris ça.",
        "Je n'ai pas encore appris ça.",
        "Tu ne m'as pas encore appris ça.",
    ],
)
def test_alignment_reads_not_taught_lines_as_meta(text: str) -> None:
    locales = Locales()
    sentences = align(
        text, [], locales.stopwords(), (), locales.question_markers(), locales.not_taught_patterns()
    )
    assert [s.type for s in sentences] == [SentenceType.META]


def test_fact_hidden_in_a_not_taught_line_is_still_blocked(events: EventLog) -> None:
    answer = say(("Nobody taught me that volcanoes erupt lava yet.", "claim", []))
    voice, _ = build_voice(answer, events)
    turn = voice.respond(request("Why is the sky blue?", []))
    assert turn.fallback_used
    assert any("topic words not in context" in r for c in checks_of(events) for r in c["reasons"])


# --------------------------------------------------------------------------- c. subject kept


def test_moles_case_subject_swap_is_blocked(events: EventLog) -> None:
    """Review of voice v1: memory "Moles dig tunnels", reply "you dig tunnels"."""
    answer = say(("I remember you dig tunnels under the ground.", "claim", ["m_moles"]))
    voice, _ = build_voice(answer, events)
    turn = voice.respond(request("What do moles do?", [MOLES]))
    assert turn.fallback_used
    assert any(
        "subject changed to the child: you dig" in r
        for c in checks_of(events)
        for r in c["reasons"]
    )


def test_subject_kept_passes(events: EventLog) -> None:
    answer = say(("I remember moles dig tunnels under the ground.", "claim", ["m_moles"]))
    voice, _ = build_voice(answer, events)
    turn = voice.respond(request("What do moles do?", [MOLES]))
    assert turn.text == "I remember moles dig tunnels under the ground."


def test_subject_swap_rules() -> None:
    v = _verifier()
    assert v.subject_swap("Tu creuses des tunnels.", [TAUPES.item.claim]) == "tu creuses"
    assert v.subject_swap("Do you know why moles dig?", [MOLES.item.claim]) is None
    # an item about the child or everyone keeps "you"
    assert v.subject_swap("You wear boots in the mud.", ["We wear boots in the mud."]) is None


# --------------------------------------------------------------------------- d. questions


def _judge_questions_false(req: LLMRequest) -> dict[str, Any]:
    """Fake verify model: a routed question (it carries the note) is a statement that does
    not follow; everything else is taught."""
    sent = json.loads(req.messages[0][1])["sentences"]
    out = []
    for s in sent:
        routed = "note" in s
        support = {"support": "inference" if routed else "taught", "premises": []}
        out.append({"index": s["index"], "kind": "statement", **support, "reason": "fake"})
    return {"verdicts": out}


def test_market_case_question_stating_a_fact_is_checked_like_a_claim(events: EventLog) -> None:
    """Review of voice v1: memory says Saturday, the reply asks "Why do you go every day?"."""
    answer = say(("Why does Ama go to the market every day?", "question", []))
    voice, transport = build_voice(answer, events, entailment=_judge_questions_false)
    child = "Ama goes to the market on Saturday to buy mangoes."
    turn = voice.respond(request(child, [MARKET], mode=Mode.REACT))
    checks = checks_of(events)
    assert checks[0]["type"] == "claim" and not checks[0]["passed"]
    assert turn.fallback_used
    verify_payload = json.loads(
        next(r for r in transport.requests if r.role.value == "verify").messages[0][1]
    )
    assert "note" in verify_payload["sentences"][0]


def test_question_from_the_childs_own_words_stays_a_question(events: EventLog) -> None:
    answer = say(("Why does Ama buy mangoes?", "question", []))
    voice, _ = build_voice(answer, events, entailment=_judge_questions_false)
    child = "Ama goes to the market on Saturday to buy mangoes."
    turn = voice.respond(request(child, [MARKET], mode=Mode.REACT))
    assert turn.text == "Why does Ama buy mangoes?"
    assert [s.type for s in turn.sentences] == [SentenceType.QUESTION]


def test_fuzzy_number_may_be_asked_about() -> None:
    """ "Was it 6, or a different number?": the number is the fuzzy item's, the rest are voice
    words, so it stays a plain question (the claim path would block the fuzzy number)."""
    v = _verifier()
    fuzzy = recalled("m_pups", "Rosa's dog had 6 puppies.", fuzzy=True)
    s = Sentence(text="Was it 6, or a different number?", type=SentenceType.QUESTION, memory_ids=[])
    req = request("How many puppies did Rosa's dog have?", [fuzzy])
    assert not v.asserts_in_question(s, req)


# --------------------------------------------------------------------------- e. close move


@pytest.mark.parametrize(
    ("text", "lang"),
    [
        ("That's all for today.", "en"),
        ("Okay bye, see you tomorrow!", "en"),
        ("C'est tout pour aujourd'hui.", "fr"),
        ("Au revoir !", "fr"),
    ],
)
def test_closing_signal_selects_the_close_move(text: str, lang: str) -> None:
    rp = RuntimePrompt()
    for mode in Mode:
        assert rp.move(request(text, [HENS], mode=mode, language=Language(lang))) == "close"


def test_no_closing_signal_keeps_the_usual_move() -> None:
    rp = RuntimePrompt()
    assert rp.move(request("Hens lay eggs in the straw.", [HENS], mode=Mode.REACT)) == "ask_why"
    assert (
        rp.move(request("Is a byte a number?", [], mode=Mode.ANSWER_QUESTION)) == "say_not_taught"
    )
