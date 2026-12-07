from __future__ import annotations

import json

import pytest

from gi_engine.llm import Cassette, FakeTransport, LLMError, ReplayTransport, Role
from gi_engine.truth.leakage import LEAK_SYSTEM, SpokenClaim, Support, TaughtMemory

from .leak_cases import CASES, CASSETTE, ROOTS, Case, judge_with, run_case


@pytest.mark.parametrize("case", CASES, ids=[c.name for c in CASES])
def test_recorded_judge_checks_support_not_truth(case: Case) -> None:
    """Real judge answers, replayed. A prompt change makes this fail until re-recorded."""
    support = run_case(judge_with(ReplayTransport(Cassette(CASSETTE))), case)
    assert support is not None and support.supported is case.supported


def test_cases_cover_both_languages_and_both_outcomes() -> None:
    assert {c.name[:2] for c in CASES} == {"en", "fr"}
    for lang in ("en", "fr"):
        assert {c.supported for c in CASES if c.name.startswith(lang)} == {True, False}


def test_support_kinds() -> None:
    assert Support.TAUGHT.supported and Support.DERIVED.supported
    assert not Support.INFERENCE.supported and not Support.OUTSIDE.supported


def test_judge_gets_child_words_and_a_support_not_truth_prompt() -> None:
    seen = []

    def answer(req):  # noqa: ANN001, ANN202
        seen.append(req)
        return {"verdicts": [{"index": 0, "support": "taught", "reason": "r"}]}

    judge = judge_with(FakeTransport({Role.JUDGE: answer}))
    assert judge.judge([SpokenClaim("q?", "s.")], [ROOTS]) == [Support.TAUGHT]
    payload = json.loads(seen[0].messages[0][1])
    assert payload["taught_memory"] == [{"memory": ROOTS.claim, "child_said": ROOTS.child_words}]
    assert "never truth" in seen[0].system and seen[0].system == LEAK_SYSTEM


def test_unanswered_or_failed_judging_is_unjudged() -> None:
    partial = FakeTransport(
        {Role.JUDGE: {"verdicts": [{"index": 1, "support": "outside", "reason": "r"}]}}
    )
    claims = [SpokenClaim("q", "a."), SpokenClaim("q", "b.")]
    taught = [TaughtMemory("m", "m")]
    assert judge_with(partial).judge(claims, taught) == [None, Support.OUTSIDE]
    failing = FakeTransport({Role.JUDGE: LLMError("down")})
    assert judge_with(failing).judge(claims, taught) == [None, None]
