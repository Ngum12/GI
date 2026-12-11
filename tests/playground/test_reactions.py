"""Pip's light reactions and the child's reaction buttons: what triggers them, that nothing ever
judges the child right or wrong, the calm limits and rate limits, and the research log."""

from __future__ import annotations

import json
import re
import shutil
import subprocess
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import pytest
import yaml
from fastapi.testclient import TestClient

from gi_engine.playground import config, pip, reactions
from gi_engine.playground.app import create_app

from ..sim.conftest import FakeFactory
from .test_pip import attempt, entry, sentence

STATIC = Path(config.__file__).parent / config.STATIC_DIR_NAME
REACTIONS_JS = STATIC / "companion" / "reactions.js"
T0 = datetime(2026, 3, 2, 16, 0, tzinfo=UTC)
JUDGEMENT = (
    "thumb",
    "star",
    "tick",
    "check",
    "cross",
    "tock",
    "wrong",
    "right",
    "correct",
    "medal",
)
CLAIM = [sentence("Plants need water.", "claim", ["m1"])]


def _turn(e: dict[str, Any], brain: list[dict[str, Any]] | None = None, grew: bool = False):  # noqa: ANN202
    face = pip.pose(e, brain or [], "en")
    return reactions.for_turn(e, face, grew)


# ---- triggers ---------------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("e", "grew", "name"),
    [
        # Forgot: fog, even when the turn also stored something or grew.
        (
            entry("Hmm?", recall=[attempt("m1", "failed", 0.2)], extracted=[{"item_id": "m2"}]),
            True,
            "fog",
        ),
        # Not taught: a question mark.
        (entry("Nobody taught me that yet!", mode="answer_question"), False, "question"),
        # The sprout grew a stage: sparkles and a leaf (over the new claim's bulb).
        (entry("Plants need water!", sentences=CLAIM, extracted=[{"item_id": "m1"}]), True, "grow"),
        # A new claim stored: a light bulb.
        (
            entry("Plants need water!", sentences=CLAIM, extracted=[{"item_id": "m1"}]),
            False,
            "bulb",
        ),
        # Pip thanks the child: hearts.
        (entry("Thank you for teaching me!"), False, "hearts"),
        # Happy (a clear recall, a greeting): a music note.
        (
            entry("Plants need water!", sentences=CLAIM, recall=[attempt("m1", "clear", 0.9)]),
            False,
            "note",
        ),
        (entry("Hi! What will you teach me?", child="hello Pip"), False, "note"),
        # Nothing to react to.
        (entry("What else do plants need?"), False, None),
    ],
)
def test_a_turn_brings_at_most_one_reaction(e: dict, grew: bool, name: str | None) -> None:
    got = _turn(e, grew=grew)
    if name is None:
        assert got is None
        return
    assert got is not None and got["name"] == name and got["why"]
    assert got["symbols"] == list(config.REACTION_SYMBOLS[name])


def test_moods_bring_their_own_reactions() -> None:
    assert config.REACTION_FOR_MOOD == {"thinking": "dots", "asleep": "zz"}
    assert config.REACTION_SYMBOLS["dots"] == ("dots",) and config.REACTION_SYMBOLS["zz"] == (
        "z",
        "z",
    )


def test_every_burst_has_one_to_four_symbols_pip_can_draw() -> None:
    js = REACTIONS_JS.read_text(encoding="utf-8")
    shapes = js[js.index("const SHAPES = {") : js.index("export const SYMBOLS")]
    drawn = set(re.findall(r"^  (\w+)\(g\) \{", shapes, re.MULTILINE))
    for name, symbols in config.REACTION_SYMBOLS.items():
        assert 1 <= len(symbols) <= config.REACTION_MAX_SYMBOLS, name
        assert set(symbols) <= drawn, name
    assert drawn == {s for v in config.REACTION_SYMBOLS.values() for s in v}  # nothing unused


def test_child_reactions_have_a_face_an_answer_and_a_label() -> None:
    assert config.CHILD_REACTIONS == ("heart", "laugh", "wow")
    assert set(config.CHILD_REACTION_FACE) == set(config.CHILD_REACTIONS)
    assert config.CHILD_REACTION_FACE == {"heart": "happy", "laugh": "laughing", "wow": "amazed"}
    assert set(config.CHILD_REACTION_FACE.values()) <= set(config.MOODS)
    for answer in config.CHILD_REACTION_ANSWER.values():
        assert len(config.REACTION_SYMBOLS[answer]) <= config.REACTION_MAX_SYMBOLS
    labels = yaml.safe_load(config.PIP_CUES_FILE.read_text(encoding="utf-8"))["reactions"]
    for lang in ("en", "fr"):
        assert set(labels[lang]) == set(config.CHILD_REACTIONS) and all(labels[lang].values())


# ---- never right or wrong ---------------------------------------------------------------------
def test_no_symbol_could_judge_the_child() -> None:
    names = set(config.REACTION_SYMBOLS) | {s for v in config.REACTION_SYMBOLS.values() for s in v}
    names |= set(config.CHILD_REACTIONS)
    for name in names:
        assert not any(word in name.lower() for word in JUDGEMENT), name
    js = REACTIONS_JS.read_text(encoding="utf-8")
    # Everything drawn: the symbols' shapes and the buttons' icons (comments aside).
    drawn = js[js.index("const SHAPES = {") : js.index("function sprite(")]
    drawn = re.sub(r"//[^\n]*", "", drawn).lower()
    for word in ("thumb", "tick", "cross", "check", "medal", "trophy", "star"):
        assert word not in drawn, word
    # A five-point star is a grade; Pip's sparkle is a four-point glint.
    sparkle = js[js.index("  sparkle(g) {") : js.index("  leaf(g) {")]
    assert sparkle.count("quadraticCurveTo") == 4


@pytest.mark.parametrize("grade", ["correct", "incorrect", "partly_correct", None])
def test_a_reaction_never_depends_on_whether_the_child_is_right(grade: str | None) -> None:
    e = entry("Plants need water!", sentences=CLAIM, extracted=[{"item_id": "m1"}])
    if grade:
        e["grade"] = grade
    e["system"] = [{"memory_item_id": "m1", "verdict": "misconception"}]  # never read
    assert _turn(e) == _turn(
        entry("Plants need water!", sentences=CLAIM, extracted=[{"item_id": "m1"}])
    )


def test_the_reaction_rules_never_read_the_system_s_mind() -> None:
    source = Path(reactions.__file__).read_text(encoding="utf-8")
    rules = source[source.index("def for_turn") : source.index("def client_settings")]
    for word in ("grade", "verdict", "truth", "misconception", "correct", "system"):
        assert word not in rules.split('"""', 2)[-1], word


# ---- rate limits and logging ------------------------------------------------------------------
class Clock:
    def __init__(self) -> None:
        self.t = T0

    def __call__(self) -> datetime:
        return self.t


@pytest.fixture
def clock() -> Clock:
    return Clock()


@pytest.fixture
def client(tmp_path: Path, clock: Clock) -> TestClient:
    app = create_app(
        data_dir=tmp_path, transport_factory=FakeFactory(), retriever_kind="bm25", clock=clock
    )
    return TestClient(app)


def _post(client: TestClient, **body: Any) -> dict[str, Any]:  # noqa: ANN401
    r = client.post("/api/reactions", json={"page_session": "page-1", **body})
    assert r.status_code == 200, r.text
    return r.json()


def _own_events(tmp_path: Path) -> list[dict[str, Any]]:
    path = tmp_path / config.REACTION_LOG_DIR / "events.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_one_child_reaction_per_two_seconds(
    client: TestClient, clock: Clock, tmp_path: Path
) -> None:
    assert _post(client, who="child", name="heart", kind="child")["accepted"]
    clock.t += timedelta(seconds=1)
    assert _post(client, who="child", name="laugh", kind="child") == {
        "accepted": False,
        "reason": "too soon",
    }
    clock.t += timedelta(seconds=1)
    assert _post(client, who="child", name="wow", kind="child")["accepted"]
    # Ignored taps are not logged; Pip's reactions are never rate limited here.
    assert _post(client, who="pip", name="hearts", kind="answer")["accepted"]
    logged = [(e["payload"]["who"], e["payload"]["name"]) for e in _own_events(tmp_path)]
    assert logged == [("child", "heart"), ("child", "wow"), ("pip", "hearts")]


def test_reactions_are_logged_with_time_session_and_turn(
    client: TestClient, clock: Clock, tmp_path: Path
) -> None:
    _post(client, who="pip", name="note", kind="turn", turn=3)
    _post(client, who="pip", name="bulb", kind="turn", turn=4, shown=False, reason="child typing")
    first, second = _own_events(tmp_path)
    assert first["kind"] == "reaction" and first["session_id"] == "page-1"
    assert first["ts"].startswith("2026-03-02T16:00:00")
    p = first["payload"]
    assert p["wall_ts"] == T0.isoformat() and p["turn"] == 3 and p["shown"] is True
    assert p["symbols"] == ["note", "note"]
    assert second["payload"]["shown"] is False and second["payload"]["reason"] == "child typing"


def test_with_a_gi_loaded_reactions_go_into_its_own_event_log(
    client: TestClient, tmp_path: Path
) -> None:
    gi = client.post("/api/gi", json={"language": "en", "age_band": "6-8", "pack_id": None}).json()
    turn = client.post("/api/teach", json={"text": "plants need water"}).json()["entry"]
    face = turn["pip"]
    assert face["turn"] == {"session_id": gi["session_id"], "turn": 1}
    assert face["reaction"]["name"] in config.REACTION_SYMBOLS
    assert _post(client, who="child", name="heart", kind="child")["accepted"]
    assert _post(client, who="pip", name="hearts", kind="answer")["accepted"]
    events = gi_events(tmp_path / gi["gi_id"])
    child, answer = [e for e in events if e["kind"] == "reaction"]
    for e in (child, answer):
        assert e["agent_id"] == gi["gi_id"] and e["session_id"] == gi["session_id"]
        assert e["payload"]["turn"] == 1 and e["payload"]["wall_ts"] == T0.isoformat()
    assert (child["payload"]["who"], answer["payload"]["who"]) == ("child", "pip")
    assert not (tmp_path / config.REACTION_LOG_DIR).exists()


def gi_events(gi_dir: Path) -> list[dict[str, Any]]:
    path = gi_dir / config.STORE_DIR / "events.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def test_child_reactions_can_be_switched_off_per_session(client: TestClient) -> None:
    state = client.post("/api/gi", json={"language": "en", "age_band": "6-8"}).json()
    assert state["settings"]["child_reactions"] is config.CHILD_REACTIONS_DEFAULT is True
    off = client.post("/api/settings", json={"child_reactions": False}).json()
    assert off["settings"]["child_reactions"] is False
    assert _post(client, who="child", name="heart", kind="child") == {
        "accepted": False,
        "reason": "child reactions are off",
    }
    client.post("/api/settings", json={"child_reactions": True})
    assert _post(client, who="child", name="heart", kind="child")["accepted"]


@pytest.mark.parametrize(
    "body",
    [
        {"who": "child", "name": "thumbs_up", "kind": "child"},
        {"who": "pip", "name": "star", "kind": "turn"},
        {"who": "pip", "name": "hearts", "kind": "child"},
        {"who": "child", "name": "heart", "kind": "turn"},
        {"who": "pip", "name": "note", "page_session": "../etc"},
        {"who": "pip", "name": "note", "extra": 1},
    ],
)
def test_unknown_reactions_are_refused(client: TestClient, body: dict[str, Any]) -> None:
    r = client.post("/api/reactions", json={"page_session": "page-1", **body})
    assert r.status_code == 422


def test_the_page_gets_the_reaction_rules(client: TestClient) -> None:
    rules = client.get("/api/companion").json()["reactions"]
    assert rules["child"] == ["heart", "laugh", "wow"] and rules["child_gap_s"] == 2.0
    assert rules["per_turn"] == 1 and rules["quiet_after_mood_s"] == 1.0
    assert rules["life_s"] == pytest.approx(1.8)
    assert rules["symbols"]["grow"] == ["sparkle", "sparkle", "sparkle", "leaf"]


# ---- the page's calm limits (reactions.js, run in node) ---------------------------------------
GATE_SCRIPT = """
const { Gate } = await import(process.argv[1]);
const g = new Gate({ per_turn: 1, quiet_after_mood_s: 1, child_gap_s: 2 });
const out = {};
g.newTurn("s1:1");
out.first = g.check(5, "turn"); g.shown("turn");
out.second = g.check(5, "turn");
out.answer = g.check(5, "answer");
g.newTurn("s1:1"); out.sameTurn = g.check(5, "turn");
g.newTurn("s1:2"); out.nextTurn = g.check(5, "turn");
g.childTyping(7); out.typing = g.check(6, "turn"); out.afterTyping = g.check(7.1, "turn");
g.childSpeaking(true); out.speaking = g.check(8, "state"); g.childSpeaking(false);
g.moodChanged(10); out.moodSoon = g.check(10.5, "state"); out.moodLater = g.check(11, "state");
out.taps = [0, 1, 1.99, 2, 3, 4.5].map((t) => g.child(t));
console.log(JSON.stringify(out));
"""


@pytest.mark.skipif(shutil.which("node") is None, reason="node is not installed")
def test_the_page_keeps_reactions_calm() -> None:
    run = subprocess.run(
        ["node", "--input-type=module", "-e", GATE_SCRIPT, REACTIONS_JS.as_uri()],
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    )
    out = json.loads(run.stdout)
    assert out["first"] is None
    assert out["second"] == {"reason": "one burst per turn", "wait": False}
    assert out["answer"] is None  # an answer to the child is not the turn's burst
    assert out["sameTurn"] == out["second"] and out["nextTurn"] is None
    assert out["typing"] == {"reason": "child typing", "wait": True} and out["afterTyping"] is None
    assert out["speaking"] == {"reason": "child speaking", "wait": True}
    assert out["moodSoon"] == {"reason": "mood just changed", "wait": True}
    assert out["moodLater"] is None
    assert out["taps"] == [True, False, False, True, False, True]  # ignored, not queued
