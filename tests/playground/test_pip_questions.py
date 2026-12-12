"""Pip's question after a teaching, through the playground with our voice faked the way v1.3
behaved (the example session of 2026-12-12): shown "earlier:" lines, it asks about the first
of them; shown none, about what the child just said. Each question is about the newest thing
taught, none repeats in a session, and the types take turns."""

from __future__ import annotations

import re
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from gi_engine.llm import FakeTransport, LLMRequest, Role
from gi_engine.locales import Locales
from gi_engine.playground import config
from gi_engine.playground.app import create_app
from gi_engine.voice import config as voice_config

from ..sim import conftest as fakes

T0 = datetime(2026, 12, 12, 2, 34, tzinfo=UTC)
LINES = Locales().root / voice_config.QUESTION_LINES_FILE
A = "Plants need water to grow."
B = "The sun gives plants light so they can make their food."
C = "Roots drink the water from the soil."
NOT_TAUGHT_DRAFT = "Hmm, I don't know anything about that yet. Would you teach it to me?"


def _field(prompt: str, name: str) -> list[str]:
    return re.findall(rf"^{name}: (.*)$", prompt, flags=re.M)


class LikeV13:
    """Our voice model, faked from what v1.3 said in the example session."""

    def __init__(self) -> None:
        self.prompts: list[str] = []
        self.dont_know = False  # answers a question with "I don't know" (the recap bug)

    def __call__(self, request: LLMRequest) -> str:
        prompt = request.messages[0][1]
        self.prompts.append(prompt)
        move = _field(prompt, "move")[0]
        about = (_field(prompt, "earlier") or _field(prompt, "child"))[0].rstrip(".")
        if move == "ask_why":
            return f"Why {about[:1].lower()}{about[1:]}?"
        if move == "recall_point" and not self.dont_know:
            memory = re.findall(r"^- \[clear\] (.*)$", prompt, flags=re.M)
            return f"You said {memory[0][:1].lower()}{memory[0][1:]}"
        return NOT_TAUGHT_DRAFT

    def transport(self) -> FakeTransport:
        return FakeTransport({Role.VOICE: self})


def extract(request: LLMRequest) -> dict:
    """The fake extraction, except that a question teaches nothing."""
    if "?" in fakes._payload(request)["child_utterance"]:
        return {"teaching": False, "claims": [], "needs_clarification": None, "unsafe": None}
    return fakes.extract(request)


class Factory(fakes.FakeFactory):
    def __call__(self) -> FakeTransport:
        t = super().__call__()
        t.responders[Role.EXTRACT] = extract
        return t


@pytest.fixture
def model() -> LikeV13:
    return LikeV13()


@pytest.fixture
def client(tmp_path: Path, model: LikeV13, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.delenv(config.VOICE_ENV, raising=False)  # our model
    app = create_app(
        data_dir=tmp_path,
        transport_factory=Factory(),
        retriever_kind="bm25",
        clock=lambda: T0,
        voice_transport_factory=model.transport,
        voice_up=lambda: True,
    )
    c = TestClient(app)
    r = c.post("/api/gi", json={"language": "en", "age_band": "9-11", "pack_id": None})
    assert r.status_code == 200, r.text
    return c


def _say(client: TestClient, text: str) -> dict:
    r = client.post("/api/teach", json={"text": text})
    assert r.status_code == 200, r.text
    return r.json()["entry"]


def _question(entry: dict) -> str:
    [q] = [s["text"] for s in entry["details"]["sentences"] if s["text"].endswith("?")]
    return q


def _lines(kind: str) -> list[str]:
    import yaml

    return yaml.safe_load(LINES.read_text(encoding="utf-8"))[kind]["en"]


def test_three_teachings_get_three_questions_about_the_newest_thing(
    client: TestClient, model: LikeV13
) -> None:
    questions = [_question(_say(client, fact)) for fact in (A, B, C)]
    # Before the fix: "Why do plants need water?" three times, about the first thing taught.
    assert len(set(questions)) == 3
    assert questions[0] == "Why plants need water to grow?"  # why: our model, about A
    assert questions[1] == _lines("how")[0]  # how: the locale line, no model call
    assert questions[2] == _lines("what_else")[0]  # what else: the locale line
    # Our model was asked once (the why turn), and its prompt does not show the child's
    # earlier messages: shown them, v1.3 asked about the first thing taught.
    assert [_field(p, "move")[0] for p in model.prompts] == ["ask_why"]
    assert not any(_field(p, "earlier") for p in model.prompts)


def test_a_why_question_later_in_the_session_is_about_the_newest_thing(
    client: TestClient, model: LikeV13
) -> None:
    facts = [A, B, C, "Leaves are green.", "Seeds grow into new plants."]
    questions = [_question(_say(client, f)) for f in facts]
    assert questions[3] == _lines("example")[0]
    assert questions[4] == "Why seeds grow into new plants?"  # why again: the newest, not A
    assert len(set(questions)) == len(questions)


def test_a_why_question_already_asked_gives_way_to_a_why_line(client: TestClient) -> None:
    questions = [_question(_say(client, f)) for f in (A, B, C, "Leaves are green.", A)]
    # The fifth turn is a why turn; our model asks about A again, as on the first turn.
    assert questions[0] == "Why plants need water to grow?"
    assert questions[4] == _lines("why")[0]


def test_no_question_is_asked_twice_in_a_session(client: TestClient, model: LikeV13) -> None:
    facts = [
        A,
        B,
        C,
        "Leaves are green.",
        "Seeds grow into new plants.",
        "Bees carry pollen between flowers.",
        "Cactus plants store water in their stems.",
        "Trees lose their leaves in autumn.",
        "Moss likes shady corners.",
        "Tomatoes start as small yellow flowers.",
        "Sunflowers turn to face the morning.",
        "Worms make the earth soft.",
        "Rain fills the pond near our school.",
    ]
    questions = []
    for f in facts:
        entry = _say(client, f)
        questions += [s["text"] for s in entry["details"]["sentences"] if s["text"].endswith("?")]
        assert entry["gi"] != Locales().text("en", "not_taught")
    assert len(set(questions)) == len(questions)
    assert len(questions) == len(facts)  # one question after every teaching


def test_a_new_session_may_ask_again(client: TestClient) -> None:
    first = _question(_say(client, A))
    assert client.post("/api/sleep", json={"days": 1}).status_code == 200
    assert _question(_say(client, A)) == first


def test_dont_know_with_the_answer_in_memory_is_a_failed_draft(
    client: TestClient, model: LikeV13
) -> None:
    _say(client, A)
    model.dont_know = True
    entry = _say(client, "What do plants need to grow?")
    # Regenerated once, then the top recalled item said back, verified, with its memory id.
    assert entry["gi"] == "You said plants need water to grow."
    [sentence] = entry["details"]["sentences"]
    assert sentence["type"] == "claim" and sentence["memory_ids"]
    assert entry["details"]["attempts"] == 2 and entry["details"]["fallback_used"] is False


def test_dont_know_stays_when_memory_has_nothing_on_it(client: TestClient, model: LikeV13) -> None:
    _say(client, A)
    model.dont_know = True
    entry = _say(client, "What do cats eat?")
    assert entry["gi"] == NOT_TAUGHT_DRAFT


def test_answers_in_a_row_say_back_in_a_new_frame_each_time(client: TestClient) -> None:
    for fact in (A, B, C):
        _say(client, fact)
    answers = [
        _say(client, q)["gi"]
        for q in (
            "What do plants need to grow?",
            "Why do plants need the sun?",
            "What do roots do?",
            "What do plants need?",
        )
    ]
    # The fake says the first recalled item back; the frames take turns around it.
    frames = ("You said ", "You taught me that ", "I remember, you said ", "Ooh, I know this one: ")
    assert [a.startswith(f) for a, f in zip(answers, frames, strict=True)] == [True] * 4
