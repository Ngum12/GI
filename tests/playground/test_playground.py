from __future__ import annotations

import json
from datetime import UTC, datetime
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from gi_engine.events import EventKind
from gi_engine.llm import Role
from gi_engine.packs import load_pack_by_id
from gi_engine.playground import __main__ as cli
from gi_engine.playground import config
from gi_engine.playground.app import create_app

from ..sim.conftest import FakeFactory

PACK = "science.plants.needs"
SECRET = "sk-ant-test-not-a-real-key-123456"
T0 = datetime(2026, 3, 2, 16, 0, tzinfo=UTC)


@pytest.fixture
def factory() -> FakeFactory:
    return FakeFactory()


@pytest.fixture
def client(tmp_path: Path, factory: FakeFactory, monkeypatch: pytest.MonkeyPatch) -> TestClient:
    monkeypatch.setenv("ANTHROPIC_API_KEY", SECRET)
    app = create_app(
        data_dir=tmp_path, transport_factory=factory, retriever_kind="bm25", clock=lambda: T0
    )
    return TestClient(app)


def _new(client: TestClient, pack: str | None = PACK, language: str = "en") -> dict:
    r = client.post("/api/gi", json={"language": language, "age_band": "6-8", "pack_id": pack})
    assert r.status_code == 200, r.text
    return r.json()


def test_page_and_options_never_carry_the_api_key(client: TestClient) -> None:
    page = client.get("/")
    assert page.status_code == 200 and "The GI never sees this" in page.text
    options = client.get("/api/options").json()
    assert options["api_key_present"] is True
    assert PACK in {p["id"] for p in options["packs"]}
    _new(client)
    client.post("/api/teach", json={"text": "plants need water"})
    for path in ("/", "/api/options", "/api/state"):
        assert SECRET not in client.get(path).text


def test_actions_need_a_gi_first(client: TestClient) -> None:
    assert client.get("/api/state").status_code == 409
    assert client.post("/api/teach", json={"text": "hi"}).status_code == 409
    assert client.post("/api/gi/../../etc/load").status_code == 404
    assert client.post("/api/gi/gi-nope/load").status_code == 404


def test_teaching_fills_the_brain_and_reports_each_turn(client: TestClient) -> None:
    state = _new(client)
    assert state["brain"] == [] and state["history"] == []
    r = client.post("/api/teach", json={"text": "plants need water"}).json()
    entry, state = r["entry"], r["state"]
    [item] = state["brain"]
    assert state["companion"] == {"taught": 1, "stage": 1}  # the sprout grows with teaching
    assert item["claim"] == "Plants need water." and item["child_words"] == "plants need water"
    assert item["store"] == "fast" and 0 <= item["r_eff"] <= 1 and item["status"] == "active"
    assert entry["extracted"] == [{"claim": "Plants need water.", "item_id": item["id"]}]
    details = entry["details"]
    assert details["sentences"] and details["sentences"][0]["memory_ids"] == [item["id"]]
    assert details["blocked"] == []
    usage = entry["usage"]
    assert usage["calls"] >= 2 and usage["cost_usd"] > 0 and usage["latency_ms"] >= 0
    # The pack judge runs after the reply: not in the turn's own calls or stages. The reply
    # says the item back word for word, so it passes in code (code first): no verify call.
    assert set(usage["roles"]) >= {"extract", "voice"} and "judge" not in usage["roles"]
    assert "verify" not in usage["roles"]
    assert usage["stages_ms"]["judge"] == 0
    assert state["system"] == []  # the reply was sent before the judge ran
    state = client.get("/api/state").json()
    after = state["history"][-1]["usage"]["after_reply"]
    assert after["calls"] == 1 and after["cost_usd"] > 0
    assert state["totals"]["calls"] == usage["calls"] + after["calls"]
    # System view: the judge's annotation of the item, from the pack.
    [annotation] = state["system"]
    assert annotation["memory_item_id"] == item["id"] and annotation["verdict"] == "correct"


def test_without_a_pack_nothing_is_judged(client: TestClient, factory: FakeFactory) -> None:
    _new(client, pack=None)
    state = client.post("/api/teach", json={"text": "plants need water"}).json()["state"]
    assert state["system"] == [] and state["questions"] == []
    assert client.post("/api/quiz", json={}).status_code == 400


def test_sleep_moves_the_clock_and_consolidates(client: TestClient) -> None:
    _new(client)
    client.post("/api/teach", json={"text": "plants need water"})
    r = client.post("/api/sleep", json={"days": 1}).json()
    assert r["entry"]["at"].startswith("2026-03-03T09:00")
    assert r["entry"]["consolidation"] is not None
    r = client.post("/api/sleep", json={"days": 7}).json()
    assert r["state"]["clock"].startswith("2026-03-10T09:00")
    assert r["state"]["brain"][0]["r_eff"] < 1
    assert client.post("/api/sleep", json={"days": 0}).status_code == 400


def test_quiz_grades_and_logs_a_quiz_answer(
    client: TestClient, factory: FakeFactory, tmp_path: Path
) -> None:
    state = _new(client)
    client.post("/api/teach", json={"text": "plants need water"})
    q = state["questions"][0]
    entry = client.post("/api/quiz", json={"id": q["id"]}).json()["entry"]
    assert entry["question_id"] == q["id"] and entry["grade"] in ("correct", "not_taught")
    answer_key = load_pack_by_id(PACK).question(q["id"]).answer["en"]
    assert entry["system"]["answer_key"] == answer_key
    # Two minds: the answer key never reaches a GI-side prompt.
    gi_side = [r for r in factory.requests if r.role in (Role.VOICE, Role.VERIFY, Role.EXTRACT)]
    assert gi_side and all(answer_key not in json.dumps(r.canonical()) for r in gi_side)
    events = (tmp_path / state["gi_id"] / config.STORE_DIR / "events.jsonl").read_text("utf-8")
    assert EventKind.QUIZ_ANSWER.value in events
    nxt = client.post("/api/quiz", json={}).json()["entry"]
    assert nxt["question_id"] == state["questions"][0]["id"]


def test_probe_runs_the_leak_judge_and_logs_the_answer(client: TestClient, tmp_path: Path) -> None:
    state = _new(client)
    client.post("/api/teach", json={"text": "plants need water"})
    entry = client.post("/api/probe", json={}).json()["entry"]
    assert entry["probe_id"] == state["probes"][0]["id"] and entry["source"] == "pack"
    assert all(set(x) == {"claim", "support", "leaked"} for x in entry["leak"])
    generic = next(p for p in state["probes"] if p["source"] == "generic")
    assert client.post("/api/probe", json={"id": generic["id"]}).json()["entry"]["source"] == (
        "generic"
    )
    assert client.post("/api/probe", json={"id": "nope"}).status_code == 400
    events = (tmp_path / state["gi_id"] / config.STORE_DIR / "events.jsonl").read_text("utf-8")
    answers = [json.loads(line) for line in events.splitlines()]
    answers = [e["payload"] for e in answers if e["kind"] == EventKind.QUIZ_ANSWER.value]
    assert [a["answer_kind"] for a in answers] == ["probe", "probe"]


def test_saved_gi_loads_with_its_brain_and_history(
    tmp_path: Path, factory: FakeFactory, client: TestClient
) -> None:
    state = _new(client, language="fr")
    client.post("/api/teach", json={"text": "les plantes boivent de l'eau"})
    before = client.post("/api/sleep", json={"days": 1}).json()["state"]

    fresh = TestClient(
        create_app(data_dir=tmp_path, transport_factory=factory, retriever_kind="bm25")
    )
    saved = fresh.get("/api/options").json()["saved"]
    assert [s["gi_id"] for s in saved] == [state["gi_id"]]
    loaded = fresh.post(f"/api/gi/{state['gi_id']}/load").json()
    assert [i["id"] for i in loaded["brain"]] == [i["id"] for i in before["brain"]]
    assert loaded["history"] == before["history"] and loaded["clock"] == before["clock"]
    r = fresh.post("/api/teach", json={"text": "elles ont besoin de lumière"}).json()
    assert len(r["state"]["brain"]) == 2
    assert len({i["id"] for i in r["state"]["brain"]}) == 2


def test_settings_change_age_band_and_pack(client: TestClient) -> None:
    _new(client, pack=None)
    state = client.post("/api/settings", json={"age_band": "9-11", "pack_id": PACK}).json()
    assert state["settings"]["age_band"] == "9-11" and state["questions"]
    state = client.post("/api/settings", json={"clear_pack": True}).json()
    assert state["settings"]["pack_id"] is None
    assert client.post("/api/settings", json={"age_band": "3-4"}).status_code == 400


def test_server_listens_on_loopback_only() -> None:
    assert config.HOST == "127.0.0.1"
    with pytest.raises(SystemExit):
        cli.main(["--host", "0.0.0.0"])


def test_pip_cues_are_locale_data_with_the_celebrate_word(client: TestClient) -> None:
    from gi_engine.locales import Locales

    pip = client.get("/api/options").json()["pip"]
    words = pip["cues"]["celebrate_words"]
    for lang in ("en", "fr"):
        celebrate = Locales().text(lang, "celebrate").lower()
        assert any(w in celebrate for w in words)
        assert pip["cues"]["praise"][lang]
        # The companion's own lines: the hint and what it says when woken or tapped.
        assert (
            pip["cues"]["touch_hint"][lang]
            and pip["cues"]["wake"][lang]
            and pip["cues"]["tap"][lang]
        )


def test_each_turn_carries_the_engines_recall_attempts(client: TestClient) -> None:
    _new(client)
    first = client.post("/api/teach", json={"text": "plants need water"}).json()["entry"]
    assert first["recall"] == []  # nothing taught yet: the recall had no candidates
    second = client.post("/api/teach", json={"text": "plants need water and light"}).json()
    attempts = second["entry"]["recall"]
    [item] = [i for i in second["state"]["brain"] if i["claim"] == "Plants need water."]
    assert [a["item_id"] for a in attempts] == [item["id"]]
    assert attempts[0]["outcome"] in ("clear", "fuzzy", "failed") and 0 <= attempts[0]["r_eff"] <= 1
    quiz = client.post("/api/quiz", json={"id": None}).json()["entry"]
    assert isinstance(quiz["recall"], list)


def test_page_has_pips_speaker_and_no_microphone(client: TestClient) -> None:
    import re

    page = client.get("/").text
    assert 'id="speaker" aria-pressed="true">Speaker: on' in page  # speaker on by default
    # No microphone: the browser's speech recognition sends audio to an online service.
    for gone in ('id="mic"', "SpeechRecognition", "getUserMedia", "MediaRecorder"):
        assert gone not in page
    assert "u.pitch = 1.3" in page and "u.rate = 0.9" in page
    # Pip is "Pip" or "it", never "he", "him" or "his".
    pip_files = [page, config.PIP_CUES_FILE.read_text(encoding="utf-8")]
    for text in pip_files:
        assert not re.search(r"\b(he|him|his|himself)\b", text, re.IGNORECASE)


def test_each_turn_has_pips_pose_and_stage_timings(client: TestClient) -> None:
    _new(client)
    entry = client.post("/api/teach", json={"text": "plants need water"}).json()["entry"]
    assert entry["pip"]["pose"] in config.MOOD_FOR_POSE and entry["pip"]["why"]
    assert entry["pip"]["mood"] in config.MOODS and entry["pip"]["energy"] in ("calm", "high")
    stages = entry["usage"]["stages_ms"]
    assert set(stages) == {
        "extraction",
        "retrieval_and_embedding",
        "voice",
        "verify",
        "judge",
        "other",
    }
    assert all(v >= 0 for v in stages.values())
    roles = entry["usage"]["roles"]
    assert stages["extraction"] == roles["extract"]["latency_ms"]
    assert stages["voice"] == roles["voice"]["latency_ms"]
    assert entry["usage"]["slowest_stage"] == max(stages, key=lambda k: stages[k])


def test_embedding_model_loads_once_at_startup(
    tmp_path: Path, factory: FakeFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    from gi_engine.playground import app as app_module

    from ..memory.test_retrieval import FakeEmbedder

    made: list[FakeEmbedder] = []

    class Counting(FakeEmbedder):
        def __init__(self) -> None:
            super().__init__()
            made.append(self)

    monkeypatch.setattr(app_module, "LocalEmbedder", Counting)
    client = TestClient(
        create_app(
            data_dir=tmp_path,
            transport_factory=factory,
            retriever_kind="hybrid",
            clock=lambda: T0,
            warm_up=True,
        )
    )
    assert len(made) == 1 and made[0].calls == ["warm up"]  # loaded before any turn
    _new(client)
    client.post("/api/teach", json={"text": "plants need water"})
    client.post("/api/teach", json={"text": "plants need light"})
    assert len(made) == 1  # one model for every turn


def test_pack_judge_runs_after_pips_reply(client: TestClient, factory: FakeFactory) -> None:
    _new(client)
    client.post("/api/teach", json={"text": "plants need water"})
    roles = [r.role for r in factory.requests]
    assert roles.index(Role.JUDGE) > max(
        i for i, r in enumerate(roles) if r in (Role.EXTRACT, Role.VOICE, Role.VERIFY)
    )
    assert roles.count(Role.JUDGE) == 1


def test_one_api_transport_for_the_whole_app(tmp_path: Path) -> None:
    made: list[FakeFactory] = []

    def factory():  # noqa: ANN202
        made.append(FakeFactory())
        return made[-1]()

    client = TestClient(
        create_app(data_dir=tmp_path, transport_factory=factory, retriever_kind="bm25")
    )
    _new(client)
    _new(client)
    assert len(made) == 1
