"""The child app's fast turns: Pip answers without waiting for extraction, the new memory is
stored once it finishes (ids never collide), a reply that says back the child's own words waits
for the extraction's safety verdict, grading runs after the reply, and background audio waits
for live audio and for a quiet child. Fake models and a fake synthesiser."""

from __future__ import annotations

import json
import threading
import time
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from gi_engine.llm import FakeTransport, LLMRequest, Role
from gi_engine.playground.after_reply import AfterReply
from gi_engine.playground.app import create_app
from gi_engine.playground.session import PlaygroundGI, after_reply_unlocked
from gi_engine.playground.speak_gate import Activity, SpeakGate
from gi_engine.voice import config as voice_config
from gi_engine.voice.fast import FastPaths

from ..playground.test_tts import FakeSynth
from ..sim.conftest import FakeFactory, extract, judge
from .test_childapp import VOICE, start, teach

T0 = datetime(2026, 12, 14, 15, 0, tzinfo=UTC)


def _items(client: TestClient) -> list[dict[str, Any]]:
    log = client.get("/app/api/grownup/profiles/p1/export").json()
    return [e for e in log["events"] if e["kind"] == "encode"]


def _client(tmp_path: Path, factory: FakeFactory) -> TestClient:
    app = create_app(
        data_dir=tmp_path / "data",
        transport_factory=factory,
        retriever_kind="bm25",
        clock=lambda: T0,
        synth_factory=FakeSynth,
    )
    return TestClient(app, client=("127.0.0.1", 50000))


def _child(client: TestClient) -> None:
    body = {"nickname": "Zuri", "colour": "leaf", "animal": "rabbit", "language": "en"}
    assert client.post("/app/api/grownup/profiles", json=body).status_code == 200
    start(client, "p1")


def test_a_teaching_gets_its_question_with_no_model_and_is_stored_after(
    client: TestClient,
    child,
    factory: FakeFactory,  # noqa: ANN001
) -> None:
    child()
    start(client, "p1")
    before = len(factory.requests)
    out = teach(client, "plants need water")
    asked = [r.role for r in factory.requests[before:]]
    assert Role.VOICE not in asked and Role.VERIFY not in asked  # a fixed question line
    assert out["text"].endswith("?")
    assert client.get("/app/api/growth").json()["growth"]["taught"] == 1  # stored after
    assert asked.count(Role.EXTRACT) == 1


def test_pip_answers_before_the_extraction_has_finished(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    release = threading.Event()
    seen: list[bool] = []
    real_settle = PlaygroundGI.settle

    def settle(self: PlaygroundGI, wait: bool = True) -> None:
        if self._pending and not release.is_set():
            seen.append(self._pending[0].future.done())  # the reply is out: finished yet?
            release.set()
        real_settle(self, wait)

    class Slow(FakeFactory):
        def __call__(self) -> FakeTransport:
            t = super().__call__()

            def slow(req: LLMRequest) -> dict:
                release.wait(10)
                return extract(req)

            t.responders[Role.EXTRACT] = slow
            return t

    monkeypatch.setattr(PlaygroundGI, "settle", settle)
    client = _client(tmp_path, Slow())
    _child(client)
    teach(client, "plants need water")
    assert seen == [False]  # the reply was made while the extraction was still running
    assert len(_items(client)) == 1


def test_memory_ids_never_collide_when_extraction_runs_alongside(
    client: TestClient,
    child,  # noqa: ANN001
) -> None:
    child()
    start(client, "p1")
    lines = ["plants need water", "roots drink water", "leaves are green", "seeds grow", "hi"]
    for line in lines:
        teach(client, line)
    ids = [e["payload"]["item_id"] for e in _items(client)]
    assert len(ids) == 5 and len(set(ids)) == 5
    log = client.get("/app/api/grownup/profiles/p1/export").json()
    event_ids = [e["id"] for e in log["events"]]
    assert len(event_ids) == len(set(event_ids))


def test_a_reply_saying_back_the_childs_words_waits_and_is_withheld_if_unsafe(
    tmp_path: Path,
) -> None:
    """The extraction flags the turn unsafe after Pip's reply repeated a word of it that
    memory does not hold: the reply is made again from the withheld turn."""

    def unsafe(req: LLMRequest) -> dict:
        said = json.loads(req.messages[0][1])["child_utterance"]
        if "zorblax" in said:
            return {"teaching": False, "claims": [], "needs_clarification": None, "unsafe": "x"}
        return extract(req)

    def echo(req: LLMRequest) -> dict:
        body = json.loads(req.messages[0][1])
        mem = body["memory_items"][0]["id"] if body["memory_items"] else None
        text = "Plants need zorblax water." if "zorblax" in body["child_just_said"] else "Hi."
        return {"sentences": [{"text": text, "type": "claim", "memory_ids": [mem] if mem else []}]}

    class Echo(FakeFactory):
        def __call__(self) -> FakeTransport:
            t = super().__call__()
            t.responders[Role.EXTRACT] = unsafe
            t.responders[Role.VOICE] = echo
            return t

    factory = Echo()
    client = _client(tmp_path, factory)
    _child(client)
    teach(client, "plants need water")
    before = len(factory.requests)
    out = teach(client, "do plants need zorblax water?")
    assert "zorblax" not in out["text"]
    voice_calls = [r for r in factory.requests[before:] if r.role == Role.VOICE]
    assert len(voice_calls) == 1  # the reply that said "zorblax" back, never spoken
    # Made again from the withheld turn: nothing in memory shares its words, so a fixed line.
    assert out["text"] in FastPaths().lines(voice_config.FAST_NOT_TAUGHT, "en")
    export = client.get("/app/api/grownup/profiles/p1/export").text
    export = json.loads(export)
    assert "zorblax" not in json.dumps(export["history"])
    # The log keeps what happened, as it always has: the recall cue and the withheld draft.
    # No teach event, memory item or spoken line carries the words.
    logged = {e["kind"] for e in export["events"] if "zorblax" in json.dumps(e)}
    assert logged <= {"recall", "llm_call", "verify", "voice_turn"}
    assert not any("zorblax" in json.dumps(e) for e in export["events"] if e["kind"] == "teach")


def test_the_quiz_is_graded_after_the_reply(
    client: TestClient,
    child,
    factory: FakeFactory,  # noqa: ANN001
) -> None:
    child()
    start(client, "p1")
    client.post("/app/api/topic", json={"topic": "maths"})
    for line in ["half of 6 is 3", "a quarter is one of four parts"]:
        teach(client, line)
    check = client.post("/app/api/check", json=VOICE).json()
    assert check["question"]
    log = client.get("/app/api/grownup/profiles/p1/export").json()
    graded = [e for e in log["events"] if e["payload"].get("answer_kind") == "quiz"]
    assert len(graded) == 1  # graded by the background task, once
    assert any(r.role == Role.JUDGE for r in factory.requests)


def test_a_fast_line_is_logged_as_a_voice_turn_with_no_model(
    client: TestClient,
    child,  # noqa: ANN001
) -> None:
    child()
    start(client, "p1")
    teach(client, "hi pip")
    log = client.get("/app/api/grownup/profiles/p1/export").json()
    turns = [e for e in log["events"] if e["kind"] == "voice_turn"]
    assert turns[-1]["payload"]["backend"] == f"fast:{voice_config.FAST_GREETING}"
    assert turns[-1]["payload"]["model"] is None


# ---------------------------------------------------------------------------- background audio


class Seconds:
    def __init__(self) -> None:
        self.t = 0.0

    def __call__(self) -> float:
        return self.t


def test_background_lines_wait_for_a_quiet_child_and_for_live_audio() -> None:
    clock = Seconds()
    activity = Activity(clock, idle_s=4.0, sitting_idle_s=120.0)
    gate = SpeakGate(activity, poll_s=0.01)
    assert activity.wait_s() == 0.0  # nobody has asked for anything
    activity.touch()
    assert activity.wait_s() == 4.0
    clock.t = 5.0
    assert activity.wait_s() == 0.0
    activity.sitting = True  # a child reading or typing sends nothing for a while
    assert activity.wait_s() == 115.0
    activity.sitting = False

    order: list[str] = []
    holding = threading.Event()
    go = threading.Event()

    def live() -> None:
        with gate.live():
            holding.set()
            go.wait(5)
            order.append("live")

    def background() -> None:
        with gate.background():
            order.append("background")

    t1 = threading.Thread(target=live)
    t1.start()
    assert holding.wait(5)
    t2 = threading.Thread(target=background)
    t2.start()
    go.set()
    t1.join(5)
    t2.join(5)
    assert order == ["live", "background"]


def _held(monkeypatch: pytest.MonkeyPatch) -> list[tuple[AfterReply, PlaygroundGI]]:
    """After-reply work kept back: the test runs it itself, as a slow child's pause would."""
    held: list[tuple[AfterReply, PlaygroundGI]] = []
    monkeypatch.setattr(AfterReply, "schedule", lambda self, background, g: held.append((self, g)))
    return held


def _extractions(factory: FakeFactory, word: str) -> list[dict[str, Any]]:
    out = []
    for r in factory.requests:
        if r.role == Role.EXTRACT:
            body = json.loads(r.messages[0][1])
            if word in body["child_utterance"]:
                out.append(body)
    return out


def test_the_next_reply_never_waits_for_the_last_extraction(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    release = threading.Event()

    class Slow(FakeFactory):
        def __call__(self) -> FakeTransport:
            t = super().__call__()

            def slow(req: LLMRequest) -> dict:
                if "water" in json.loads(req.messages[0][1])["child_utterance"]:
                    release.wait(10)
                return extract(req)

            t.responders[Role.EXTRACT] = slow
            return t

    held = _held(monkeypatch)
    factory = Slow()
    client = _client(tmp_path, factory)
    _child(client)
    teach(client, "plants need water")
    out = teach(client, "no, plants need light")  # made while the first is still running
    assert out["text"] and not release.is_set()
    release.set()
    after, g = held[-1]
    after.settle(g)
    claims = [i.claim for i in sorted(g.memory.items(g.agent_id), key=lambda i: i.created_at)]
    assert claims == ["Plants need water.", "No, plants need light."]
    # The second starts once the first is stored, and sees it (the child may be correcting it):
    # one call each, none made again.
    first = next(i.id for i in g.memory.items(g.agent_id) if "water" in i.claim)
    [light] = _extractions(factory, "light")
    assert first in [m["id"] for m in light["gi_recalled_items"]]
    calls = sum(1 for e in g.store.events() if e["kind"] == "llm_call")
    assert g.meta.totals.calls == calls  # every call counted once


def test_the_pack_judge_runs_without_the_lock_and_stays_with_its_turn(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    judging, go = threading.Event(), threading.Event()

    class SlowJudge(FakeFactory):
        def __call__(self) -> FakeTransport:
            t = super().__call__()

            def slow(req: LLMRequest) -> dict:
                judging.set()
                go.wait(10)
                return judge(req)

            t.responders[Role.JUDGE] = slow
            return t

    held = _held(monkeypatch)
    client = _client(tmp_path, SlowJudge())
    _child(client)
    client.post("/app/api/topic", json={"topic": "maths"})
    teach(client, "half of 6 is 3")
    after, g = held[-1]
    worker = threading.Thread(target=after_reply_unlocked, args=(g, after._lock))
    worker.start()
    assert judging.wait(10)
    assert teach(client, "two halves make one")["text"]  # the lock is free while it judges
    go.set()
    worker.join(10)
    assert not worker.is_alive()
    first, second = g.meta.history[-2:]
    assert "after_reply" in first["usage"] and "after_reply" not in second["usage"]
    after_reply_unlocked(g, after._lock)  # the second turn's own work
    assert "after_reply" in second["usage"]
    calls = sum(1 for e in g.store.events() if e["kind"] == "llm_call")
    assert g.meta.totals.calls == calls  # nothing counted twice, nothing missed


def test_switching_language_keeps_an_extraction_still_being_stored(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _held(monkeypatch)
    client = _client(tmp_path, FakeFactory())
    _child(client)
    teach(client, "plants need water")  # not yet stored: no after-reply work ran
    assert client.post("/app/api/language", json={"language": "fr"}).status_code == 200
    assert client.get("/app/api/growth").json()["growth"]["taught"] == 1


def test_one_worker_does_a_gis_after_reply_work(monkeypatch: pytest.MonkeyPatch) -> None:
    from gi_engine.playground import after_reply as module

    runs, busy, most = [0], [0], [0]
    go = threading.Event()

    def work(g: object, lock: object) -> None:
        runs[0] += 1
        busy[0] += 1
        most[0] = max(most[0], busy[0])
        go.wait(5)
        busy[0] -= 1

    class Tasks:
        def __init__(self) -> None:
            self.tasks: list = []

        def add_task(self, fn, *args) -> None:  # noqa: ANN001
            self.tasks.append((fn, args))

    monkeypatch.setattr(module, "after_reply_unlocked", work)
    after = module.AfterReply(threading.Lock())
    g = object()
    turns = [Tasks() for _ in range(3)]
    for t in turns:
        after.schedule(t, g)  # type: ignore[arg-type]
    threads = [threading.Thread(target=fn, args=a) for t in turns for fn, a in t.tasks]
    threads[0].start()
    for _ in range(500):
        if runs[0]:
            break
        threading.Event().wait(0.01)
    for th in threads[1:]:  # turns that ended while the worker runs: told, not started
        th.start()
        th.join(5)
    assert runs[0] == 1
    go.set()
    threads[0].join(5)
    assert most[0] == 1 and runs[0] == 2  # one more pass for the turns that came meanwhile
    after.quiesce()  # nothing left running


class _Late(FakeFactory):
    """Extraction of a turn holding `word` waits for `go` (a slow model call)."""

    def __init__(self, word: str) -> None:
        super().__init__()
        self.word = word
        self.go = threading.Event()

    def __call__(self) -> FakeTransport:
        t = super().__call__()

        def late(req: LLMRequest) -> dict:
            if self.word in json.loads(req.messages[0][1])["child_utterance"].lower():
                self.go.wait(10)
            return extract(req)

        t.responders[Role.EXTRACT] = late
        return t


def _not_taught(text: str) -> bool:
    return text in FastPaths().lines(voice_config.FAST_NOT_TAUGHT, "en")


def test_a_question_about_what_was_just_taught_waits_for_it(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _held(monkeypatch)
    factory = _Late("bees")
    client = _client(tmp_path, factory)
    _child(client)
    teach(client, "Bees carry pollen from one flower to another.")
    threading.Timer(0.3, factory.go.set).start()  # stored a moment after the question comes
    out = teach(client, "What do bees carry?")
    assert not _not_taught(out["text"]) and "pollen" in out["text"].lower()
    [answer] = [r for r in factory.requests if r.role == Role.VOICE]
    assert "pollen" in json.dumps(json.loads(answer.messages[0][1])["memory_items"])


def test_an_unrelated_question_does_not_wait(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    _held(monkeypatch)
    factory = _Late("bees")
    client = _client(tmp_path, factory)
    _child(client)
    teach(client, "Bees carry pollen from one flower to another.")
    started = time.perf_counter()
    out = teach(client, "What is the biggest planet?")
    assert time.perf_counter() - started < 2 and _not_taught(out["text"])
    factory.go.set()


def test_the_wait_for_a_teaching_has_a_limit(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    from gi_engine.playground import config as pg_config

    monkeypatch.setattr(pg_config, "RELATED_WAIT_S", 0.2)
    _held(monkeypatch)
    factory = _Late("bees")
    client = _client(tmp_path, factory)
    _child(client)
    teach(client, "Bees carry pollen from one flower to another.")
    started = time.perf_counter()
    out = teach(client, "What do bees carry?")  # still not stored: Pip answers anyway
    assert 0.2 <= time.perf_counter() - started < 3 and _not_taught(out["text"])
    factory.go.set()
