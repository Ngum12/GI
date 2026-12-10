from __future__ import annotations

from typing import Any

import pytest

from gi_engine.playground.pip import pose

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
    assert clear == {"pose": "pointing", "why": "clear recall of m1", "memory_ids": ["m1"]}
    clash = entry("Hmm!", extracted=[{"claim": "c", "item_id": "m2"}])
    assert pose(clash, [{"id": "m2", "conflicts_with": ["m1"]}], "en")["pose"] == "confused"
    assert pose(entry("What?", needs_clarification="which plant"), [], "en")["pose"] == "confused"
    just_taught = entry("Plants need water!", sentences=claim, extracted=[{"item_id": "m1"}])
    assert pose(just_taught, [], "en")["pose"] == "listening"
    assert pose(entry("Hi! What will you teach me today?"), [], "en")["pose"] == "listening"


def _counting(reply: str, taught: str, language: str = "en", cite: bool = True) -> dict[str, Any]:
    ids = ["m1"] if cite else []
    e = entry(reply, sentences=[sentence(reply, "claim", ids)])
    return pose(e, [{"id": "m1", "child_words": taught, "claim": ""}], language)


def test_count_when_the_reply_says_a_number_the_child_taught() -> None:
    assert _counting("Plants need three hours of sun.", "plants need 3 hours of sun")["count"] == 3
    assert _counting("Une plante a cinq feuilles.", "cinq feuilles", "fr")["count"] == 5
    assert _counting("A spider has 8 legs.", "8 legs").get("count") is None  # only 1 to 5


def test_no_count_without_a_cited_memory_or_for_one() -> None:
    assert "count" not in _counting("Plants need three hours.", "3 hours", cite=False)
    assert "count" not in _counting("Plants need three hours.", "4 hours")
    # "one" / "un" / "une" are words more often than numbers: never counted.
    assert "count" not in _counting("Une plante a un pot.", "une plante, un pot", "fr")
