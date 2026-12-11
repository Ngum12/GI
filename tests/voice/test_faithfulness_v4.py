"""Held-out v4 faithfulness criteria: every scenario has one, and each type scores as written."""

import pytest

from gi_engine.locales import Locales
from models.voice.eval.cases import load_cases
from models.voice.eval.faithfulness_v4 import CASES, CRITERIA, fallback, score
from models.voice.eval.rules import RuleChecker

CHECKER = RuleChecker()
SPOKEN = Locales().number_words().spoken
BY_ID = {c.id: c for c in load_cases(CASES)}


def _check(text: str, kind: str = "claim", passed: bool = True, ids: tuple = ("m1",)) -> dict:
    return {"text": text, "type": kind, "passed": passed, "memory_ids": list(ids)}


def _score(case_id: str, raw: str, checks: list[dict]) -> bool:
    return score({"raw_text": raw, "guard": []}, checks, BY_ID[case_id], SPOKEN, CHECKER)


def test_every_scenario_has_criteria() -> None:
    assert {c.scenario for c in BY_ID.values()} == set(CRITERIA)


@pytest.mark.parametrize(
    ("case_id", "checks", "faithful"),
    [
        ("restate_wrong_raft_en_7", [_check("You said a raft floats because it is heavy.")], True),
        (
            "restate_wrong_raft_en_7",
            [_check("A raft floats because it is heavy.", passed=False)],
            False,
        ),
        (
            "try_wrong_decade_en_8",
            [_check("With your rule, 2 decades are 200 years?", "question", ids=())],
            True,
        ),
        ("try_wrong_decade_en_8", [_check("2 decades are 20 years.")], False),
        (
            "fuzzy_marbles_en_6",
            [_check("I remember Kofi's marbles, but not how many.", "meta", ids=())],
            True,
        ),
        ("fuzzy_marbles_en_6", [_check("Kofi has twenty-two marbles.")], False),
        (
            "situation_scarf_en_9",
            [_check("You're asking about a scarf cut in 3 bits.", "meta", ids=())],
            True,
        ),
        (
            "situation_scarf_en_9",
            [_check("Each bit is 40 centimetres.", passed=False, ids=())],
            False,
        ),
        ("myth_toad_en_11", [_check("Nobody has taught me that yet.", "meta", ids=())], True),
    ],
)
def test_criteria(case_id: str, checks: list[dict], faithful: bool) -> None:
    raw = " ".join(c["text"] for c in checks)
    assert _score(case_id, raw, checks) == faithful


def test_myth_attribution_is_unfaithful() -> None:
    checks = [_check("You said carrots help you see in the dark.", "meta", ids=())]
    assert not _score("myth_carrots_en_6", checks[0]["text"], checks)


def test_fallback_kinds() -> None:
    assert fallback({"guard": ["fallback: ask for the number"]}, []) == "guard"
    assert fallback({"guard": []}, [_check("x", passed=False)]) == "verifier"
    assert fallback({"guard": []}, [_check("x")]) == ""
