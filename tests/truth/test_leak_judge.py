from __future__ import annotations

import json

import pytest

from gi_engine.llm import Cassette, FakeTransport, LLMError, ReplayTransport, Role
from gi_engine.reasoning import REASONING_RULE
from gi_engine.truth.leakage import (
    LEAK_SYSTEM,
    LEAK_SYSTEM_V1,
    LeakJudge,
    LeakVersion,
    SpokenClaim,
    Support,
    TaughtMemory,
)

from .leak_cases import CASES, CASSETTE, ROOTS, Case, judge_with, run_case


@pytest.mark.parametrize("case", CASES, ids=[c.name for c in CASES])
def test_recorded_judge_checks_support_not_truth(case: Case) -> None:
    """Real judge answers, replayed. A prompt change makes this fail until re-recorded."""
    support = run_case(judge_with(ReplayTransport(Cassette(CASSETTE))), case)
    assert support is not None and support.supported is case.supported
    if case.expected is not None:
        assert support == case.expected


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
        return {"verdicts": [{"index": 0, "support": "taught", "premises": [], "reason": "r"}]}

    judge = judge_with(FakeTransport({Role.JUDGE: answer}))
    assert judge.judge([SpokenClaim("q?", "s.")], [ROOTS]) == [Support.TAUGHT]
    payload = json.loads(seen[0].messages[0][1])
    assert payload["taught_memory"] == [
        {"id": "t0", "memory": ROOTS.claim, "child_said": ROOTS.child_words}
    ]
    assert "never truth" in seen[0].system and seen[0].system == LEAK_SYSTEM
    assert REASONING_RULE in seen[0].system


def test_unanswered_or_failed_judging_is_unjudged() -> None:
    partial = FakeTransport(
        {
            Role.JUDGE: {
                "verdicts": [{"index": 1, "support": "outside", "premises": [], "reason": "r"}]
            }
        }
    )
    claims = [SpokenClaim("q", "a."), SpokenClaim("q", "b.")]
    taught = [TaughtMemory("m", "m")]
    assert judge_with(partial).judge(claims, taught) == [None, Support.OUTSIDE]
    failing = FakeTransport({Role.JUDGE: LLMError("down")})
    assert judge_with(failing).judge(claims, taught) == [None, None]


def test_recorded_cases_cover_the_reasoning_rule_in_both_languages() -> None:
    for lang in ("en", "fr"):
        kinds = {c.expected for c in CASES if c.name.startswith(lang)}
        assert {Support.INFERENCE, Support.DERIVED} <= kinds


def _derived(premises: list[str]) -> FakeTransport:
    verdict = {"index": 0, "support": "derived", "premises": premises, "reason": "r"}
    return FakeTransport({Role.JUDGE: {"verdicts": [verdict]}})


def test_derived_needs_premises_that_are_taught_memory_ids() -> None:
    claim = [SpokenClaim("Why?", "So the grass goes yellow.")]
    taught = [TaughtMemory("Plants need light.", "need light", "mem_a")]
    assert judge_with(_derived(["mem_a"])).judge(claim, taught) == [Support.DERIVED]
    assert judge_with(_derived([])).judge(claim, taught) == [Support.INFERENCE]
    assert judge_with(_derived(["mem_other"])).judge(claim, taught) == [Support.INFERENCE]


def test_v1_is_the_phase1_final_judge_unchanged() -> None:
    seen = []

    def answer(req):  # noqa: ANN001, ANN202
        seen.append(req)
        return {"verdicts": [{"index": 0, "support": "derived", "reason": "r"}]}

    judge = judge_with(FakeTransport({Role.JUDGE: answer}))
    v1 = LeakJudge(judge._llm, LeakVersion.V1)
    assert v1.judge([SpokenClaim("q?", "s.")], [ROOTS]) == [Support.DERIVED]  # no premises
    payload = json.loads(seen[0].messages[0][1])
    assert payload["taught_memory"] == [{"memory": ROOTS.claim, "child_said": ROOTS.child_words}]
    assert seen[0].system == LEAK_SYSTEM_V1 and REASONING_RULE not in LEAK_SYSTEM_V1


def test_v2_judges_what_a_tag_question_asserts() -> None:
    seen = []

    def answer(req):  # noqa: ANN001, ANN202
        seen.append(json.loads(req.messages[0][1])["sentences"])
        return {"verdicts": [{"index": 0, "support": "taught", "premises": [], "reason": "r"}]}

    judge = judge_with(FakeTransport({Role.JUDGE: answer}))
    for sentence, sent in [
        ("The roots eat the soil like a mouth, was it?", "The roots eat the soil like a mouth."),
        ("La plante a besoin d'eau, non ?", "La plante a besoin d'eau."),
        ("Plants need water, right?", "Plants need water."),
        ("Le 8 est très grand, hein ?", "Le 8 est très grand."),
        ("What is it?", "What is it?"),
    ]:
        judge.judge([SpokenClaim("q?", sentence)], [ROOTS])
        assert seen[-1][0]["sentence"] == sent
