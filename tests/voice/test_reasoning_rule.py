from __future__ import annotations

import json

import pytest

from gi_engine.llm import Cassette, FakeTransport, ReplayTransport, Role
from gi_engine.reasoning import REASONING_RULE, Support, apply_premises, premises_ok
from gi_engine.truth.leakage import LEAK_SYSTEM
from gi_engine.voice.verify import ENTAILMENT, ENTAILMENT_SYSTEM

from .reasoning_cases import CASES, CASSETTE, LIGHT, MAT, Case, run_case, verifier_with


@pytest.mark.parametrize("case", CASES, ids=[c.name for c in CASES])
def test_recorded_verifier_applies_the_reasoning_rule(case: Case) -> None:
    """Real verify answers, replayed. A prompt change makes this fail until re-recorded."""
    check = run_case(verifier_with(ReplayTransport(Cassette(CASSETTE))), case)
    assert check.passed is case.passes, check.reasons


def test_one_rule_in_verifier_and_leak_judge() -> None:
    assert REASONING_RULE in ENTAILMENT_SYSTEM and REASONING_RULE in LEAK_SYSTEM


def test_premises_rule() -> None:
    assert premises_ok(Support.DERIVED, ["a", "b"], ["a", "b", "c"])
    assert not premises_ok(Support.DERIVED, [], ["a"])
    assert not premises_ok(Support.DERIVED, ["a", "z"], ["a"])
    assert premises_ok(Support.TAUGHT, [], ["a"])
    assert apply_premises(Support.DERIVED, ["z"], ["a"]) == Support.INFERENCE
    assert apply_premises(Support.OUTSIDE, [], []) == Support.OUTSIDE


def _verify(support: str, premises: list[str]) -> FakeTransport:
    def answer(req):  # noqa: ANN001, ANN202
        payload = json.loads(req.messages[0][1])
        assert payload["sentences"][0]["memory"] == [
            {"id": "mem_light", "memory": LIGHT.item.claim},
            {"id": "mem_mat", "memory": MAT.item.claim},
        ]
        verdict = {"index": 0, "kind": "statement", "support": support, "premises": premises}
        return {"verdicts": [{**verdict, "reason": "r"}]}

    return FakeTransport({Role.VERIFY: answer})


@pytest.mark.parametrize(
    ("support", "premises", "passes"),
    [
        ("taught", [], True),
        ("derived", ["mem_light", "mem_mat"], True),
        ("derived", [], False),  # a derived step must name its premises
        ("derived", ["mem_light", "mem_roots"], False),  # premise not cited this turn
        ("inference", ["mem_light"], False),
        ("outside", [], False),
    ],
)
def test_verifier_checks_derived_premises_against_cited_ids(
    support: str, premises: list[str], passes: bool
) -> None:
    case = CASES[1]  # mat and light, both cited
    check = run_case(verifier_with(_verify(support, premises)), case)
    assert check.passed is passes
    if not passes:
        assert check.failures == [ENTAILMENT]
