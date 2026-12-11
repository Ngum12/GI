from __future__ import annotations

from typing import Any

import pytest

from gi_engine.playground import config
from gi_engine.playground.pip import mood_for, pose

NOT_TAUGHT_REPLIES = [
    ("en", "Hmm, I don't remember anything about plants yet. Could you teach me what plants need?"),
    ("en", "Nobody taught me that yet! Can you teach me?"),
    ("fr", "Je n'ai pas encore appris ça. Tu peux me l'apprendre ?"),
]


def sentence(text: str, kind: str, ids: list[str] | None = None) -> dict[str, Any]:
    return {"text": text, "type": kind, "memory_ids": ids or []}


def entry(
    gi: str,
    *,
    mode: str = "react",
    sentences: list[dict[str, Any]] | None = None,
    recall: list[dict[str, Any]] | None = None,
    fallback: bool = False,
    **extra: Any,
) -> dict[str, Any]:
    details = {"mode": mode, "fallback_used": fallback, "sentences": sentences or []}
    return {"kind": "teach", "gi": gi, "details": details, "recall": recall or [], **extra}


def attempt(item_id: str, outcome: str, r_eff: float) -> dict[str, Any]:
    return {"item_id": item_id, "outcome": outcome, "r_eff": r_eff}


@pytest.mark.parametrize(("language", "reply"), NOT_TAUGHT_REPLIES)
def test_not_taught_answer_is_confused_from_the_engines_result(language: str, reply: str) -> None:
    """The voice answered a question with nothing recalled and no claim citing memory."""
    head, _, tail = reply.partition(". ")
    e = entry(
        reply,
        mode="answer_question",
        sentences=[sentence(head, "meta"), sentence(tail, "question")],
    )
    got = pose(e, [], language)
    assert got["pose"] == "confused"
    assert "answered a question with no memory" in got["why"]


@pytest.mark.parametrize(("language", "reply"), NOT_TAUGHT_REPLIES)
def test_not_taught_words_are_confused_even_outside_a_question(language: str, reply: str) -> None:
    got = pose(entry(reply, sentences=[sentence(reply, "meta")]), [], language)
    assert got["pose"] == "confused" and got["why"].startswith("not taught: reply says")


def test_the_recorded_not_taught_turn_is_confused() -> None:
    """The turn from the screen recording (it showed listening)."""
    e = entry(
        "Hmm, I don't remember anything about plants yet. Could you teach me what plants need?",
        mode="answer_question",
        sentences=[
            sentence("Hmm, I don't remember anything about plants yet.", "meta"),
            sentence("Could you teach me what plants need?", "question"),
        ],
        extracted=[],
    )
    assert pose(e, [], "en")["pose"] == "confused"


def test_fallback_and_not_taught_grade_are_confused() -> None:
    assert pose(entry("x", fallback=True), [], "en")["pose"] == "confused"
    quiz = entry("Plants eat soil.", sentences=[sentence("Plants eat soil.", "claim", ["m1"])])
    quiz.update(kind="quiz", grade="not_taught")
    assert pose(quiz, [], "en")["pose"] == "confused"


def test_other_poses() -> None:
    claim = [sentence("Plants need water.", "claim", ["m1"])]
    assert pose(entry("Keyoŋe! I get it."), [], "en")["pose"] == "celebrating"
    assert pose(entry("Thank you for teaching me!"), [], "en")["pose"] == "celebrating"
    fuzzy = pose(
        entry("I think so.", sentences=claim, recall=[attempt("m1", "fuzzy", 0.5)]), [], "en"
    )
    assert fuzzy["pose"] == "forgetting"
    forgot = entry("Hmm?", mode="answer_question", recall=[attempt("m1", "failed", 0.2)])
    assert pose(forgot, [], "en")["pose"] == "forgetting"
    clear = pose(
        entry("Plants need water!", sentences=claim, recall=[attempt("m1", "clear", 0.9)]), [], "en"
    )
    assert clear == {
        "pose": "pointing",
        "why": "clear recall of m1",
        "memory_ids": ["m1"],
        "mood": "happy",
        "energy": "calm",
    }
    clash = entry("Hmm!", extracted=[{"claim": "c", "item_id": "m2"}])
    assert pose(clash, [{"id": "m2", "conflicts_with": ["m1"]}], "en")["pose"] == "confused"
    assert pose(entry("What?", needs_clarification="which plant"), [], "en")["pose"] == "confused"
    just_taught = entry("Plants need water!", sentences=claim, extracted=[{"item_id": "m1"}])
    assert pose(just_taught, [], "en")["pose"] == "listening"
    assert pose(entry("Hi! What will you teach me today?"), [], "en")["pose"] == "listening"


@pytest.mark.parametrize(
    ("name", "why", "greeting", "mood", "energy"),
    [
        ("listening", "no recall cue in the reply", False, "listening", "calm"),
        ("listening", "no recall cue in the reply", True, "happy", "high"),  # a greeting
        ("listening", "reply repeats what was just taught", False, "happy", "calm"),
        ("thinking", "the reply is being generated", False, "thinking", "calm"),
        ("pointing", "clear recall of m1", False, "happy", "calm"),
        ("celebrating", 'reply says "keyoŋe"', False, "celebrating", "high"),
        ("forgetting", "forgot m1 (R_eff 0.10)", False, "forgetting", "calm"),
        ("confused", "clash: m2 conflicts with m1", False, "confused", "high"),  # a mistake
        ("confused", "not taught: graded not_taught", False, "confused", "calm"),
    ],
)
def test_moods_follow_the_acting_rules(
    name: str, why: str, greeting: bool, mood: str, energy: str
) -> None:
    assert mood_for(name, why, greeting) == (mood, energy)


def test_every_pose_has_a_mood_and_no_mood_is_angry() -> None:
    assert set(config.MOOD_FOR_POSE.values()) <= set(config.MOODS)
    assert not {"angry", "mad", "cross"} & set(config.MOODS)


@pytest.mark.parametrize(
    ("language", "child", "greets_pip"),
    [
        ("en", "Hello Pip!", True),
        ("en", "hi, plants need water", True),
        ("en", "history is fun", False),  # starts with the letters "hi" but is no greeting
        ("fr", "Bonjour ! Les plantes boivent.", True),
        ("fr", "les plantes", False),
    ],
)
def test_a_greeting_from_the_child_makes_pip_happy(
    language: str, child: str, greets_pip: bool
) -> None:
    turn = pose(entry("Hello!", child=child), [], language)
    assert (turn["mood"], turn["energy"]) == (
        ("happy", "high") if greets_pip else ("listening", "calm")
    )
