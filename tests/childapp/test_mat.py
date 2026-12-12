"""The teaching mat: its toolboxes are data, its rules hold (Node), and what the child shows is
kept with the teaching (the snapshot) and drawn on the notebook's pages."""

from __future__ import annotations

import base64
import json
import re
import shutil
import struct
import subprocess
import zlib
from pathlib import Path
from typing import Any

import pytest
import yaml

from gi_engine.childapp import config
from gi_engine.childapp import notebook as nb
from gi_engine.childapp.routes import snapshot_png, toolboxes, topics

ROOT = Path(__file__).resolve().parents[2]
STATIC = ROOT / "gi_engine" / "playground" / "static" / "app"
NODE = shutil.which("node")


def _png(w: int = 2, h: int = 2) -> bytes:
    def chunk(kind: bytes, data: bytes) -> bytes:
        body = kind + data
        return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body))

    rows = b"".join(b"\x00" + b"\xf3\xe7\xd3" * w for _ in range(h))
    ihdr = struct.pack(">IIBBBBB", w, h, 8, 2, 0, 0, 0)
    return (
        config.PNG_MAGIC
        + chunk(b"IHDR", ihdr)
        + chunk(b"IDAT", zlib.compress(rows))
        + chunk(b"IEND", b"")
    )


def _data_url(raw: bytes) -> str:
    return config.MAT_SNAPSHOT_PREFIX + base64.b64encode(raw).decode()


# ---- the rules (mat_model.js, in Node) -----------------------------------------------------
@pytest.mark.skipif(NODE is None, reason="needs Node")
def test_the_mat_rules_hold_and_no_number_appears_that_the_child_did_not_make() -> None:
    run = subprocess.run(
        [NODE, str(ROOT / "tests" / "childapp" / "e2e" / "mat_model.test.mjs")],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=120,
    )
    report = json.loads(run.stdout.strip().splitlines()[-1])
    assert report["failures"] == [], report["failures"]
    assert run.returncode == 0 and report["passed"] >= 14


# ---- the toolboxes are data ----------------------------------------------------------------
def test_every_topic_has_a_toolbox_and_every_tool_has_its_words_and_pictures() -> None:
    boxes = toolboxes()
    sheet = (STATIC / "icons" / "icons.svg").read_text("utf-8")
    icons = set(re.findall(r'<symbol id="([^"]+)"', sheet))
    strings = {
        lang: yaml.safe_load((config.LOCALES_DIR / f"app_{lang}.yaml").read_text("utf-8"))
        for lang in ("en", "fr")
    }
    for t in topics():
        assert t["mat"] in boxes, t
    for box in boxes.values():
        assert box["tools"]
        for obj in box.get("counters", []):
            assert obj in icons
            for lang in strings:
                assert f"obj_{obj}_one" in strings[lang] and f"obj_{obj}_other" in strings[lang]
        for pic in box.get("sort", []) + box.get("tag_pictures", []) + box.get("match", []):
            assert pic in icons, pic
            for lang in strings:
                assert f"pic_{pic}" in strings[lang], (lang, pic)


def test_no_number_is_written_into_the_mats_words() -> None:
    """The mat's fixed words carry no numbers: every number in a sentence is a placeholder the
    child's building, tapping or typing fills."""
    for lang in ("en", "fr"):
        s = yaml.safe_load((config.LOCALES_DIR / f"app_{lang}.yaml").read_text("utf-8"))
        for k, v in s.items():
            if str(k).startswith(("mat_", "obj_", "pic_", "tool_", "place_", "hoop_")):
                assert not re.search(r"\d", str(v)), (lang, k, v)


def test_boot_carries_the_toolboxes(client) -> None:  # noqa: ANN001
    boot = client.get("/app/api/boot").json()
    assert set(boot["mats"]) == {"maths", "science", "language"}
    assert {t["id"]: t["mat"] for t in boot["topics"]}["maths"] == "maths"
    for name in ("mat.js", "mat_model.js"):
        assert client.get(f"/app/static/{name}").status_code == 200
        assert f"/app/static/{name}" in client.get("/app/sw.js").text


# ---- the snapshot --------------------------------------------------------------------------
def test_only_a_small_png_is_kept() -> None:
    assert snapshot_png(_data_url(_png())) == _png()
    for bad in (
        "data:image/svg+xml;base64,PHN2Zy8+",
        config.MAT_SNAPSHOT_PREFIX + base64.b64encode(b"<script>").decode(),
        config.MAT_SNAPSHOT_PREFIX + "not base64!",
    ):
        with pytest.raises(ValueError):
            snapshot_png(bad)


def _start(client, child) -> None:  # noqa: ANN001
    child()
    assert client.post("/app/api/start", json={"profile_id": "p1"}).status_code == 200
    client.post("/app/api/topic", json={"topic": "maths"})


def test_showing_pip_keeps_the_snapshot_with_the_teaching(client, child, tmp_path) -> None:  # noqa: ANN001
    _start(client, child)
    text = "2 beans and 3 beans together, I counted 5"
    body = {"text": text, "mat": {"snapshot": _data_url(_png())}}
    r = client.post("/app/api/teach", json=body)
    assert r.status_code == 200, r.text
    page = client.get("/app/api/notebook").json()["notebook"]
    (e,) = page["entries"]
    assert e["words"] == text and e["topic"] == "maths" and e["day"] == "2026-12-14"
    assert e["snapshot"].startswith("/app/api/mat/")
    img = client.get(e["snapshot"])
    assert img.status_code == 200 and img.content == _png()
    assert img.headers["content-type"] == "image/png"
    # The engine got the child's words only: the picture is the app's, never in a prompt or
    # Pip's memory.
    gi = tmp_path / "data" / "children" / "gi-child-p1"
    logs = "".join(p.read_text("utf-8") for p in gi.rglob("*.json*"))
    assert base64.b64encode(_png()).decode() not in logs


def test_a_bad_snapshot_is_refused_and_nothing_is_taught(client, child) -> None:  # noqa: ANN001
    _start(client, child)
    body = {"text": "2 beans", "mat": {"snapshot": "data:image/svg+xml;base64,PHN2Zy8+"}}
    assert client.post("/app/api/teach", json=body).status_code == 422
    assert client.get("/app/api/notebook").json()["notebook"]["entries"] == []


def test_snapshot_names_are_checked(client, child) -> None:  # noqa: ANN001
    _start(client, child)
    for name in ("..%2Fmeta.json", "1.svg", "abc.png", "1234567.png", "9.png"):
        assert client.get(f"/app/api/mat/{name}").status_code == 404


def test_teaching_without_the_mat_still_has_its_topic(client, child) -> None:  # noqa: ANN001
    _start(client, child)
    assert client.post("/app/api/teach", json={"text": "half of 6 is 3"}).status_code == 200
    (e,) = client.get("/app/api/notebook").json()["notebook"]["entries"]
    assert e["topic"] == "maths" and e["snapshot"] is None and e["drawing"]["shape"] == "half"


# ---- the notebook's pages ------------------------------------------------------------------
def _item(i: str, words: str, **kw: Any) -> dict[str, Any]:
    return {
        "id": i,
        "claim": words,
        "child_words": words,
        "r_eff": 0.95,
        "status": "active",
        "superseded_by": None,
        "conflicts_with": None,
        "links": [],
        "created_at": "2026-12-13T10:00:00+00:00",
    } | kw


def test_a_fragment_that_only_says_how_goes_under_its_idea() -> None:
    brain = [
        _item("a", "2 and 4 make 6"),
        _item("b", "by adding them", links=[{"target_id": "a", "kind": "because"}]),
        _item("c", "plants need water"),
        _item("d", "because they drink it", links=[]),  # not linked: its own card
    ]
    page = nb.page(brain, "en", nb.NotebookWords.load())
    assert [e["words"] for e in page["entries"]] == [
        "2 and 4 make 6",
        "plants need water",
        "because they drink it",
    ]
    assert page["entries"][0]["how"] == ["by adding them"]


def test_pages_know_their_day_and_topic() -> None:
    later = "2026-12-14T09:00:00+00:00"
    brain = [_item("a", "2 and 4 make 6"), _item("b", "plants need water", created_at=later)]
    origins = {"a": {"topic": "maths", "snapshot": "/app/api/mat/3.png"}}
    page = nb.page(brain, "en", nb.NotebookWords.load(), None, origins)
    a, b = page["entries"]
    assert (a["day"], a["topic"], a["snapshot"]) == ("2026-12-13", "maths", "/app/api/mat/3.png")
    assert (b["day"], b["topic"], b["snapshot"]) == ("2026-12-14", None, None)
