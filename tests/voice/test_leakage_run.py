"""The leakage driver's two safety parts: the spend cap stops before a call that could pass it,
and extraction replays the phase-1 recording in order, only for the same child line."""

import json
from pathlib import Path

import pytest

from gi_engine.llm import Cassette, LLMRequest, LLMResponse, Role
from models.voice.eval.leakage_run import (
    CappedTransport,
    ExtractionMismatch,
    PhaseOneReplay,
    ReplayStats,
    SpendCapReached,
    SpendLedger,
)

PRICES = {"m": (2.0, 10.0)}


def request(role: Role, text: str, max_tokens: int = 100) -> LLMRequest:
    return LLMRequest(role, "m", "sys", (("user", text),), {}, max_tokens, "low")


def extract_request(child: str, recalled: list[str], turns: list[str]) -> LLMRequest:
    context = {
        "recent_turns": turns,
        "gi_recalled_items": [{"id": i} for i in recalled],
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


def test_extraction_replays_in_order_whatever_pip_said(tmp_path: Path) -> None:
    stats = ReplayStats()
    live = Echo()
    replay = PhaseOneReplay(recorded(tmp_path), live, stats)
    first = replay.send(extract_request("plants need water", ["a"], ["new pip reply"]))
    second = replay.send(extract_request("plants need light", ["b"], ["new"]))
    assert (first.text, second.text) == ("e1", "e2")
    assert (stats.extract_replayed, stats.extract_same_recall) == (2, 1)
    assert live.sent == []


def test_extraction_stops_on_another_child_line(tmp_path: Path) -> None:
    replay = PhaseOneReplay(recorded(tmp_path), Echo(), ReplayStats())
    with pytest.raises(ExtractionMismatch):
        replay.send(extract_request("plants need light", ["a"], []))


def test_recorded_judge_replays_new_one_goes_live(tmp_path: Path) -> None:
    stats = ReplayStats()
    live = Echo()
    replay = PhaseOneReplay(recorded(tmp_path), live, stats)
    assert replay.send(request(Role.JUDGE, "same claim")).text == "judged"
    assert replay.send(request(Role.JUDGE, "a new answer")).text == "live"
    assert (stats.replayed["judge"], stats.live["judge"]) == (1, 1)
