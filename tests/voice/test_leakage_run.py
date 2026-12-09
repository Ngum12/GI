"""The leakage driver's two safety parts: the spend cap stops before a call that could pass it
(and counts earlier attempts), and extraction replays the phase-1 recording only when the GI's
side of the call matches: child line, recalled ids and forgotten ids."""

import json
from pathlib import Path

import pytest

from gi_engine.llm import Cassette, LLMRequest, LLMResponse, Role
from models.voice.eval.leakage_run import (
    CappedTransport,
    PhaseOneReplay,
    ReplayStats,
    SpendCapReached,
    SpendLedger,
)

PRICES = {"m": (2.0, 10.0)}


def request(role: Role, text: str, max_tokens: int = 100) -> LLMRequest:
    return LLMRequest(role, "m", "sys", (("user", text),), {}, max_tokens, "low")


def extract_request(
    child: str, recalled: list[str], turns: list[str], forgotten: list[str] | None = None
) -> LLMRequest:
    context = {
        "recent_turns": turns,
        "gi_recalled_items": [{"id": i} for i in recalled],
        "gi_items_it_failed_to_recall_this_session": [{"id": i} for i in forgotten or []],
        "child_utterance": child,
    }
    return request(Role.EXTRACT, json.dumps(context))


def response(text: str, tokens: int = 1000) -> LLMResponse:
    return LLMResponse(text=text, model="m", input_tokens=tokens, output_tokens=tokens)


class Echo:
    def __init__(self) -> None:
        self.sent: list[LLMRequest] = []

    def send(self, req: LLMRequest) -> LLMResponse:
        self.sent.append(req)
        return response("live")


def test_cap_stops_before_a_call_that_could_pass_it(tmp_path: Path) -> None:
    ledger = SpendLedger(cap=0.025, path=tmp_path / "spend.json", prices=PRICES)
    inner = Echo()
    capped = CappedTransport(inner, ledger)
    capped.send(request(Role.JUDGE, "x" * 25))  # 1000 in + 1000 out = $0.012
    assert ledger.spent == pytest.approx(0.012)
    capped.send(request(Role.JUDGE, "x" * 25))
    with pytest.raises(SpendCapReached):
        capped.send(request(Role.JUDGE, "x" * 25))  # 0.024 + ceiling > 0.025
    assert len(inner.sent) == 2
    assert json.loads((tmp_path / "spend.json").read_text())["live_calls"] == {"judge": 2}


def test_unpriced_model_never_goes_out(tmp_path: Path) -> None:
    ledger = SpendLedger(cap=5.0, path=tmp_path / "spend.json", prices={})
    inner = Echo()
    with pytest.raises(SpendCapReached):
        CappedTransport(inner, ledger).send(request(Role.VERIFY, "hi"))
    assert inner.sent == []


def recorded(tmp_path: Path) -> Cassette:
    cassette = Cassette(tmp_path / "rec.json")
    cassette.add(extract_request("plants need water", ["a"], ["old pip reply"]), response("e1"))
    cassette.add(extract_request("plants need light", ["a", "b"], ["old"]), response("e2"))
    cassette.add(request(Role.JUDGE, "same claim"), response("judged"))
    return cassette


def test_extraction_replays_when_the_gi_side_matches_whatever_pip_said(tmp_path: Path) -> None:
    stats = ReplayStats()
    live = Echo()
    replay = PhaseOneReplay(recorded(tmp_path), live, stats)
    second = replay.send(extract_request("plants need light", ["a", "b"], ["new"]))
    first = replay.send(extract_request("plants need water", ["a"], ["new pip reply"]))
    assert (first.text, second.text) == ("e1", "e2")
    assert stats.extract_replayed == 2
    assert live.sent == []


@pytest.mark.parametrize(
    "child, recalled, forgotten",
    [
        ("plants need sun", ["a"], []),  # another child line (a different re-teach)
        ("plants need water", ["b"], []),  # other recalled items
        ("plants need water", ["a"], ["c"]),  # other forgotten items
    ],
)
def test_extraction_goes_live_when_the_gi_side_differs(
    tmp_path: Path, child: str, recalled: list[str], forgotten: list[str]
) -> None:
    stats = ReplayStats()
    live = Echo()
    replay = PhaseOneReplay(recorded(tmp_path), live, stats)
    assert replay.send(extract_request(child, recalled, [], forgotten)).text == "live"
    assert (stats.extract_replayed, stats.live["extract"]) == (0, 1)


def test_spend_of_earlier_attempts_counts(tmp_path: Path) -> None:
    first = SpendLedger(cap=1.0, path=tmp_path / "spend.json", prices=PRICES)
    CappedTransport(Echo(), first).send(request(Role.JUDGE, "x"))
    again = SpendLedger(cap=1.0, path=tmp_path / "spend.json", prices=PRICES)
    again.load()
    assert again.spent == pytest.approx(0.012)
    assert again.calls["judge"] == 1


def test_recorded_judge_replays_new_one_goes_live(tmp_path: Path) -> None:
    stats = ReplayStats()
    live = Echo()
    replay = PhaseOneReplay(recorded(tmp_path), live, stats)
    assert replay.send(request(Role.JUDGE, "same claim")).text == "judged"
    assert replay.send(request(Role.JUDGE, "a new answer")).text == "live"
    assert (stats.replayed["judge"], stats.live["judge"]) == (1, 1)
