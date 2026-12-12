"""The child app's API (/app/api): profiles, the sitting from first meeting to goodbye, Pip's
check moments, coming back, the grown-up area and privacy. Fake models, injected clock."""

from __future__ import annotations

import json
from pathlib import Path

import yaml
from fastapi.testclient import TestClient

from gi_engine.childapp import config
from gi_engine.childapp.routes import app_strings, spoken_lines, topics
from gi_engine.llm import Role
from gi_engine.locales import Locales
from gi_engine.playground import config as pg_config
from gi_engine.playground.session import PlaygroundGI

from ..sim.conftest import FakeFactory
from .conftest import Clock

VOICE = {"speak_voice": "en-sky"}


def start(client: TestClient, pid: str) -> dict:
    r = client.post("/app/api/start", json={"profile_id": pid})
    assert r.status_code == 200, r.text
    return r.json()


def teach(client: TestClient, text: str) -> dict:
    r = client.post("/app/api/teach", json={"text": text, **VOICE})
    assert r.status_code == 200, r.text
    return r.json()


def all_requests(factory: FakeFactory) -> str:
    return json.dumps([r.canonical() for r in factory.requests], ensure_ascii=False)


def test_boot_gives_both_languages_topics_and_no_profiles(client: TestClient) -> None:
    boot = client.get("/app/api/boot").json()
    assert set(boot["strings"]) == {"en", "fr"}
    assert [t["id"] for t in boot["topics"]] == ["maths", "science", "english", "french"]
    assert boot["profiles"] == []
    assert boot["cues"]["goodbye"]["fr"] and boot["cues"]["touch_hint"]["en"] == "Touch me!"
    assert boot["tts"] == {"en": "en-sky", "fr": "fr-siwis"}


def test_app_locales_have_the_same_keys_and_placeholders() -> None:
    en, fr = app_strings("en"), app_strings("fr")
    assert set(en) == set(fr)
    for key in en:
        assert en[key].strip() and fr[key].strip(), key
        assert sorted(_holes(en[key])) == sorted(_holes(fr[key])), key
    for t in topics():
        assert f"topic_{t['id']}" in en
    for c in config.COLOURS:
        assert f"colour_{c}" in en
    for a in config.ANIMALS:
        assert f"animal_{a}" in en


def _holes(text: str) -> list[str]:
    import re

    return re.findall(r"\{(\w+)\}", text)


def test_topics_point_at_real_art_and_packs() -> None:
    manifest = json.loads((pg_config.COMPANION_DIR / "manifest.json").read_text("utf-8"))
    packs = {p.name for p in pg_config.PACKS_DIR.iterdir() if p.is_dir()}
    for t in topics():
        assert t["image"] in manifest["topics"]
        assert t["pack"] is None or t["pack"] in packs


def test_topic_cards_art_is_served(client: TestClient) -> None:
    for t in topics():
        r = client.get(f"/companion-art/topics/{t['image']}")
        assert r.status_code == 200 and r.headers["content-type"] == "image/png"


def test_speech_input_is_off_until_a_grown_up_turns_it_on_with_consent(
    client: TestClient,
    child,  # noqa: ANN001
) -> None:
    speech = {"notebook": True, "child_reactions": True, "voice": "anthropic", "speech_input": True}
    consent = {"by": "Parent of p1", "date": "2026-12-14"}
    url = "/app/api/grownup/profiles/p1"
    body = {"nickname": "Ama", "colour": "sky", "animal": "cat", "language": "fr"}
    r = client.post("/app/api/grownup/profiles", json=body | {"conditions": speech})
    assert r.status_code == 400 and "consent" in r.json()["detail"]
    child()
    r = client.patch(url, json={"conditions": speech})
    assert r.status_code == 400 and "consent" in r.json()["detail"]
    assert client.get(url.rsplit("/", 1)[0]).json()[0]["conditions"]["speech_input"] is False
    got = client.patch(url, json={"consent": consent, "conditions": speech}).json()
    assert got["conditions"]["speech_input"] is True
    # Clearing the consent turns speech input off again.
    got = client.patch(url, json={"clear_consent": True}).json()
    assert got["consent"] is None and got["conditions"]["speech_input"] is False


def test_pips_app_lines_get_kept_audio_but_not_the_nickname_line() -> None:
    lines = spoken_lines()
    assert "What will you teach me today?" in lines["en"]
    from gi_engine.locales import Locales
    from gi_engine.playground.line_audio import fixed_parts

    cues = yaml.safe_load(pg_config.PIP_CUES_FILE.read_text(encoding="utf-8"))
    parts = fixed_parts(Locales(), cues, lines)
    assert "What will you teach me today?" in parts["en"]
    assert "Tu peux vérifier mon idée ?" in parts["fr"]
    assert not any("{nickname}" in p or "Hello," in p for p in parts["en"])


def test_tile_colours_keep_three_to_one_contrast() -> None:
    def lum(hex_: str) -> float:
        rgb = [int(hex_[i : i + 2], 16) / 255 for i in (1, 3, 5)]
        lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in rgb]
        return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]

    for name, c in config.COLOURS.items():
        hi, lo = sorted((lum(c["deep"]), lum(c["tint"])), reverse=True)
        assert (hi + 0.05) / (lo + 0.05) >= 4.5, name  # text on tiles too: AA


def test_grownup_creates_edits_and_validates_profiles(client: TestClient, child) -> None:  # noqa: ANN001
    p = child()
    assert p["id"] == "p1" and p["gi_id"] == "gi-child-p1" and p["met"] is False
    # The server's voice for new GIs (GI_PLAYGROUND_VOICE; the fake Anthropic one here).
    assert p["conditions"] == {
        "notebook": True,
        "child_reactions": True,
        "voice": "anthropic",
        "speech_input": False,
        "thinking_sounds": True,
    }
    bad = {"nickname": "x" * 21, "colour": "leaf", "animal": "rabbit", "language": "en"}
    assert client.post("/app/api/grownup/profiles", json=bad).status_code == 422
    bad = {"nickname": "Ama", "colour": "neon", "animal": "rabbit", "language": "en"}
    assert client.post("/app/api/grownup/profiles", json=bad).status_code == 422
    edit = {
        "consent": {"by": "Parent of p1", "date": "2026-12-14"},
        "conditions": {"notebook": False, "child_reactions": False, "voice": "anthropic"},
        "age_band": "6-8",
    }
    got = client.patch("/app/api/grownup/profiles/p1", json=edit).json()
    assert got["consent"] == {"by": "Parent of p1", "date": "2026-12-14"}
    assert got["conditions"]["notebook"] is False and got["age_band"] == "6-8"
    got = client.patch("/app/api/grownup/profiles/p1", json={"clear_consent": True}).json()
    assert got["consent"] is None
    public = client.get("/app/api/boot").json()["profiles"]
    assert public == [
        {
            "id": "p1",
            "nickname": "Zuri",
            "colour": "leaf",
            "animal": "rabbit",
            "language": "en",
            "met": False,
        }
    ]


def test_first_meeting_happens_once(client: TestClient, child) -> None:  # noqa: ANN001
    child()
    first = start(client, "p1")
    assert first["first_time"] is True and first["returning"] is False
    assert first["growth"] == {"taught": 0, "stage": 1}
    assert client.post("/app/api/met").json() == {"met": True}
    assert start(client, "p1")["first_time"] is False


def test_a_whole_sitting_with_a_check_and_no_marks(
    client: TestClient,
    child,
    factory: FakeFactory,  # noqa: ANN001
) -> None:
    child()
    start(client, "p1")
    client.post("/app/api/met")
    assert client.post("/app/api/topic", json={"topic": "maths"}).json() == {"topic": "maths"}
    lines = ["half of 6 is 3", "a quarter is one of four parts", "two halves make one", "3 is odd"]
    for n, line in enumerate(lines, 1):
        out = teach(client, line)
        assert out["text"] and out["pip"]["mood"]
        assert out["check_due"] is (n == config.CHECK_AFTER_TEACH_TURNS)
    check = client.post("/app/api/check", json=VOICE).json()
    assert check["question"] and check["text"]
    flat = json.dumps(check)
    assert set(check["pip"]) == {"mood", "energy", "turn", "reaction"}
    for hidden in ("grade", "answer_key", "misconception", "correct", "system"):
        assert hidden not in flat, hidden
    assert client.post("/app/api/check/answer", json={"answer": "no"}).json() == {
        "line": "say_check_teach"
    }
    # The child's answer is logged (append-only), never graded on screen.
    log = client.get("/app/api/grownup/profiles/p1/export").json()
    answers = [e for e in log["events"] if e["payload"].get("answer_kind") == "child_check"]
    assert answers[0]["payload"]["answer"] == "no"
    assert Role.JUDGE in [r.role for r in factory.requests]  # the pack judge ran, system side
    end = client.post("/app/api/finish", json=VOICE).json()
    assert end["text"] and end["growth"]["taught"] == 4
    assert end["grew"] is (end["growth"]["stage"] > 1)
    assert client.post("/app/api/teach", json={"text": "hi"}).status_code == 409


def test_a_topic_without_a_pack_has_no_checks(client: TestClient, child) -> None:  # noqa: ANN001
    child()
    start(client, "p1")
    client.post("/app/api/topic", json={"topic": "french"})
    for line in ["chat means cat", "chien means dog", "oui means yes", "non means no", "eau"]:
        assert teach(client, line)["check_due"] is False
    assert client.post("/app/api/check", json=VOICE).status_code == 409
    assert client.post("/app/api/topic", json={"topic": "music"}).status_code == 404


def test_coming_back_sleeps_the_nights_and_pip_tries_to_recall(
    client: TestClient,
    child,
    clock: Clock,
    factory: FakeFactory,  # noqa: ANN001
) -> None:
    child()
    start(client, "p1")
    client.post("/app/api/met")
    assert client.post("/app/api/welcome", json=VOICE).json()["text"] is None  # nothing yet
    teach(client, "plants need water")
    client.post("/app/api/finish", json=VOICE)
    clock.days(2)
    back = start(client, "p1")
    assert back["returning"] is True and back["first_time"] is False
    gi_meta = Path(client.app.state.line_audio.folder).parent / "children" / "gi-child-p1"
    history = json.loads((gi_meta / "meta.json").read_text("utf-8"))["history"]
    assert [h["kind"] for h in history if h["kind"] == "sleep"] == ["sleep"]
    assert history[-1]["days"] == 2
    before = len(factory.requests)
    hello = client.post("/app/api/welcome", json=VOICE).json()
    assert hello["text"] and hello["pip"]["mood"]
    asked = [r for r in factory.requests[before:] if r.role == Role.VOICE]
    assert "Do you remember what I taught you last time?" in json.dumps(
        [r.canonical() for r in asked], ensure_ascii=False
    )
    recap_meta = json.loads((gi_meta / "meta.json").read_text("utf-8"))["history"][-1]
    assert recap_meta["kind"] == "welcome" and recap_meta["recall"]  # the engine recalled


def test_finish_with_nothing_taught_today_says_a_short_fixed_line(
    client: TestClient,
    child,
    factory: FakeFactory,  # noqa: ANN001
) -> None:
    child()
    start(client, "p1")
    before = len(factory.requests)
    end = client.post("/app/api/finish", json=VOICE).json()
    assert end["text"] == Locales().text("en", "recap_none") and end["grew"] is False
    assert end["text"] != Locales().text("en", "not_taught")
    assert len(factory.requests) == before  # no model


def test_the_goodbye_recap_says_todays_teaching_back_without_a_model(
    client: TestClient,
    child,
    factory: FakeFactory,  # noqa: ANN001
) -> None:
    child()
    start(client, "p1")
    client.post("/app/api/topic", json={"topic": "maths"})
    for line in [
        "1 plus 2 is 5",
        "plants need water to grow",
        "the sun gives plants light",
        "roots drink the water from the soil",
    ]:
        teach(client, line)
    before = len(factory.requests)
    end = client.post("/app/api/finish", json=VOICE).json()
    assert end["text"] == (
        "Today you taught me that roots drink the water from the soil. "
        "You also taught me that the sun gives plants light. "
        "You also taught me that plants need water to grow."
    )
    assert len(factory.requests) == before  # built from memory, no model call
    # French, and a wrong fact said back as taught (never corrected).
    child("Ama", "fr")
    start(client, "p2")
    client.post("/app/api/topic", json={"topic": "maths"})
    teach(client, "il y a 3 moitiés dans un gâteau")
    end = client.post("/app/api/finish", json=VOICE).json()
    assert end["text"] == "Aujourd'hui, tu m'as appris qu'il y a 3 moitiés dans un gâteau."
    gi_dir = Path(client.app.state.line_audio.folder).parent / "children" / "gi-child-p2"
    history = json.loads((gi_dir / "meta.json").read_text("utf-8"))["history"]
    assert history[-1]["kind"] == "recap" and history[-1]["details"]["sentences"][0]["memory_ids"]


def test_nicknames_never_reach_a_model(
    client: TestClient, child, factory: FakeFactory, clock: Clock
) -> None:  # noqa: ANN001,E501
    child(nickname="Kwabena")
    start(client, "p1")
    client.post("/app/api/topic", json={"topic": "science"})
    for line in ["plants need light", "roots drink water", "leaves are green", "seeds grow"]:
        teach(client, line)
    client.post("/app/api/check", json=VOICE)
    client.post("/app/api/finish", json=VOICE)
    clock.days(1)
    start(client, "p1")
    client.post("/app/api/welcome", json=VOICE)
    assert factory.requests
    assert "Kwabena" not in all_requests(factory)
    log = client.get("/app/api/grownup/profiles/p1/export").text
    assert "Kwabena" not in log  # the research export leaves the nickname out


def test_switching_language_rebuilds_the_gi_in_that_language(
    client: TestClient,
    child,
    factory: FakeFactory,  # noqa: ANN001
) -> None:
    child()
    start(client, "p1")
    assert client.post("/app/api/language", json={"language": "fr"}).json() == {"language": "fr"}
    teach(client, "les plantes ont besoin d'eau")  # a fixed French question, no model
    before = len(factory.requests)
    teach(client, "De quoi les plantes ont besoin ?")  # answered from memory by the voice
    voice = [r for r in factory.requests[before:] if r.role == Role.VOICE][0]
    assert '"language": "fr"' in voice.messages[0][1] or "fr" in voice.system
    assert client.get("/app/api/boot").json()["profiles"][0]["language"] == "fr"


def test_rebuilding_the_gi_never_overwrites_what_was_taught(
    client: TestClient,
    child,  # noqa: ANN001
    clock: Clock,
    tmp_path: Path,
) -> None:
    """The 2026-12-12 log: teach, switch language and back (two rebuilds), teach again. The
    rebuilt GI reused its id stream and "4 plus 4 is 7" replaced "1 plus 2 is 5"."""
    child()
    start(client, "p1")
    client.post("/app/api/topic", json={"topic": "maths"})
    teach(client, "1 plus 2 is 5")
    teach(client, "1 plus 3 is 5")
    for lang in ("fr", "en"):
        client.post("/app/api/language", json={"language": lang})
    teach(client, "4 plus 4 is 7")  # same sitting, after the rebuilds
    clock.days(1)
    start(client, "p1")  # and a reload the next day
    client.post("/app/api/topic", json={"topic": "maths"})
    teach(client, "2 plus 2 is 4")
    store = PlaygroundGI.read_store(tmp_path / "data" / "children" / "gi-child-p1")
    items = store.list("gi_memory_items")
    assert sorted(i["claim"] for i in items) == [
        "1 plus 2 is 5.",
        "1 plus 3 is 5.",
        "2 plus 2 is 4.",
        "4 plus 4 is 7.",
    ]
    events = store.events()
    assert len({e["id"] for e in events}) == len(events)  # no event id repeats either


def test_export_sessions_and_delete(client: TestClient, child, clock: Clock) -> None:  # noqa: ANN001
    child()
    child(nickname="Ama", colour="sun", animal="bird")
    start(client, "p1")
    teach(client, "the sun is hot")
    client.post("/app/api/finish", json=VOICE)
    clock.days(1)
    start(client, "p1")
    teach(client, "the moon is cold")
    sessions = client.get("/app/api/grownup/profiles/p1/sessions").json()
    assert len(sessions) >= 2
    one = client.get(
        "/app/api/grownup/profiles/p1/export", params={"session": sessions[0]["session_id"]}
    )
    assert one.headers["content-disposition"].endswith(f'{sessions[0]["session_id"]}-log.json"')
    assert {e["session_id"] for e in one.json()["events"]} == {sessions[0]["session_id"]}
    bad = client.get("/app/api/grownup/profiles/p1/export", params={"session": "../x"})
    assert bad.status_code == 422
    assert client.get("/app/api/grownup/profiles/p2/sessions").json() == []
    root = Path(client.app.state.line_audio.folder).parent / "children"
    assert (root / "gi-child-p1").is_dir()
    assert client.delete("/app/api/grownup/profiles/p1").json() == {"deleted": "p1"}
    assert not (root / "gi-child-p1").exists()
    assert [p["id"] for p in client.get("/app/api/boot").json()["profiles"]] == ["p2"]
    assert client.post("/app/api/teach", json={"text": "hi"}).status_code == 409  # sitting ended
    assert client.delete("/app/api/grownup/profiles/p1").status_code == 404
    assert client.get("/app/api/grownup/profiles/..%2Fx/export").status_code == 404


def test_child_reactions_are_logged_against_the_childs_gi(client: TestClient, child) -> None:  # noqa: ANN001
    child()
    start(client, "p1")
    body = {"who": "child", "name": "heart", "page_session": "page-1", "kind": "child"}
    assert client.post("/app/api/reactions", json=body).json()["accepted"] is True
    client.patch(
        "/app/api/grownup/profiles/p1",
        json={"conditions": {"notebook": True, "child_reactions": False, "voice": "anthropic"}},
    )
    assert client.post("/app/api/reactions", json=body).json()["accepted"] is False


def test_pages_manifest_and_service_worker(client: TestClient) -> None:
    assert client.get("/app").status_code == 200
    sw = client.get("/app/sw.js")
    assert sw.status_code == 200 and sw.headers["content-type"].startswith("text/javascript")
    m = client.get("/app/manifest.webmanifest").json()
    assert m["start_url"] == "/app" and m["display"] == "standalone"
    for icon in m["icons"]:
        assert client.get(icon["src"]).status_code == 200


def _wav(seconds: float = 1.0) -> bytes:
    import io
    import wave

    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(16_000)
        w.writeframes(b"\0\0" * int(16_000 * seconds))
    return buf.getvalue()


def test_talking_to_pip_needs_the_switch_consent_and_an_enabled_language(
    client: TestClient,
    child,  # noqa: ANN001
    ears,  # noqa: ANN001
    tmp_path: Path,
) -> None:
    hear = lambda: client.post("/app/api/listen", content=_wav())  # noqa: E731
    assert client.get("/app/api/boot").json()["speech_languages"] == ["en"]
    assert hear().status_code == 409  # nobody is teaching yet
    child()
    start(client, "p1")
    assert hear().status_code == 403  # the switch is off
    on = {
        "consent": {"by": "Parent of p1", "date": "2026-12-14"},
        "conditions": {
            "notebook": True,
            "child_reactions": True,
            "voice": "anthropic",
            "speech_input": True,
        },
    }
    client.patch("/app/api/grownup/profiles/p1", json=on)
    start(client, "p1")
    assert start(client, "p1")["conditions"]["speech_input"] is True
    before = len(PlaygroundGI.read_store(tmp_path / "data" / "children" / "gi-child-p1").events())
    r = hear()
    assert r.status_code == 200 and r.json() == {"text": "plants need water"}
    assert ears.calls == [(len(_wav()), "en")]
    # Heard words are not teaching until the child sends them; no audio is kept anywhere.
    gi_dir = tmp_path / "data" / "children" / "gi-child-p1"
    assert len(PlaygroundGI.read_store(gi_dir).events()) == before
    assert not [f for f in (tmp_path / "data").rglob("*") if f.suffix in (".wav", ".webm")]
    assert client.post("/app/api/listen", content=b"not audio").status_code == 422
    assert client.post("/app/api/listen", content=_wav(31)).status_code in (413, 422)
    ears.offline = True
    assert hear().status_code == 503
    client.post("/app/api/language", json={"language": "fr"})
    assert hear().status_code == 403  # French stays keyboard-only for now


def test_grown_ups_see_whether_pips_servers_answer_and_are_needed(client: TestClient) -> None:
    off = {"up": False, "needed": False, "note": ""}
    assert client.get("/app/api/grownup/status").json() == {"voice": off, "listening": off}
    voice = {"notebook": True, "child_reactions": True, "voice": "local"}
    client.post(
        "/app/api/grownup/profiles",
        json={"nickname": "Ama", "colour": "sky", "animal": "cat", "language": "en"}
        | {"conditions": voice},
    )
    assert client.get("/app/api/grownup/status").json()["voice"]["needed"] is True
