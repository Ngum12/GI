"""Pip, the companion: the art manifest and its checks, the growth stages, the speech-mouth map,
the routes that serve it, and the old character work being gone."""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from gi_engine.playground import companion, config
from gi_engine.playground.app import create_app

from ..sim.conftest import FakeFactory

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
STATIC = Path(config.__file__).parent / config.STATIC_DIR_NAME
STAGE = {
    "size": [545, 1450],
    "panel": [100, 872, 342, 258],
    "rim_y": 745,
    "plant_pivot": [272, 775],
}
MANIFEST = {
    "note": "Panel = the glass screen.",
    "sprout": {f"stage_{n}.png": STAGE for n in range(1, 7)},
    "cloud": {"cloud.png": {"size": [1152, 864], "panel": [400, 364, 352, 210]}},
}


def _art(root: Path, manifest: dict) -> Path:
    for kind, images in manifest.items():
        if not isinstance(images, dict):
            continue
        (root / kind).mkdir(parents=True, exist_ok=True)
        for name in images:
            (root / kind / name).write_bytes(PNG)
    (root / "reference").mkdir(exist_ok=True)
    (root / "reference" / "sheet.png").write_bytes(PNG)
    (root / "manifest.json").write_text(json.dumps(manifest))
    return root


@pytest.fixture
def art(tmp_path: Path) -> Path:
    return _art(tmp_path / "art", MANIFEST)


@pytest.fixture
def client(tmp_path: Path, art: Path) -> TestClient:
    app = create_app(
        data_dir=tmp_path / "data",
        art_dir=art,
        transport_factory=FakeFactory(),
        retriever_kind="bm25",
    )
    return TestClient(app)


# ---- manifest ---------------------------------------------------------------------------------
def test_the_shipped_manifest_is_valid_and_complete() -> None:
    m = companion.load()
    assert set(companion.stage_names()) <= set(m.sprout)
    for name in companion.stage_names():
        spec = m.sprout[name]
        x, y, w, h = spec.panel
        assert spec.rim_y < y  # the screen is on the pot, below the rim
        assert x + w <= spec.size[0] and y + h <= spec.size[1]
    assert m.cloud


def _broken(change) -> dict:  # noqa: ANN001
    m = copy.deepcopy(MANIFEST)
    change(m)
    return m


@pytest.mark.parametrize(
    ("change", "says"),
    [
        (
            lambda m: m["sprout"]["stage_3.png"].update(panel=[400, 872, 342, 258]),
            "outside the image",
        ),
        (lambda m: m["sprout"]["stage_2.png"].update(rim_y=1450), "rim_y"),
        (lambda m: m["sprout"]["stage_2.png"].pop("plant_pivot"), "needs rim_y and plant_pivot"),
        (lambda m: m["sprout"]["stage_4.png"].update(plant_pivot=[272, 700]), "above the pot rim"),
        (lambda m: m["sprout"].pop("stage_6.png"), "stage_6.png is missing"),
        (lambda m: m["sprout"]["stage_1.png"].update(panel=[0, 0, 0, 10]), "empty"),
        (lambda m: m["sprout"]["stage_1.png"].update(colour="red"), "colour"),
        (lambda m: m["cloud"].clear(), "cloud has no image"),
        (lambda m: m.update(extra=1), "unknown manifest key"),
        (lambda m: m["cloud"].update({"../x.png": m["cloud"]["cloud.png"]}), "bad image name"),
    ],
)
def test_a_broken_manifest_is_refused(tmp_path: Path, change, says: str) -> None:  # noqa: ANN001
    root = _art(tmp_path / "art", _broken(change))
    with pytest.raises(ValueError, match=re.escape(says)):
        companion.load(root)


def test_every_named_image_must_exist(art: Path) -> None:
    (art / "sprout" / "stage_5.png").unlink()
    with pytest.raises(ValueError, match="stage_5.png is in the manifest but not on disk"):
        companion.load(art)


def test_the_manifest_must_be_json(art: Path) -> None:
    (art / "manifest.json").write_text("{nope")
    with pytest.raises(ValueError, match="not JSON"):
        companion.load(art)


# ---- growth -----------------------------------------------------------------------------------
@pytest.mark.parametrize(
    ("taught", "stage"),
    [
        (0, 1),
        (1, 1),
        (2, 2),
        (3, 2),
        (4, 3),
        (6, 3),
        (7, 4),
        (10, 4),
        (11, 5),
        (15, 5),
        (16, 6),
        (99, 6),
    ],
)
def test_stage_thresholds(taught: int, stage: int) -> None:
    assert companion.stage_for(taught) == stage


def test_superseded_items_do_not_grow_the_sprout() -> None:
    brain = (
        [{"status": "active"}] * 2 + [{"status": "conflicting"}] + [{"status": "superseded"}] * 5
    )
    assert companion.growth(brain) == {"taught": 3, "stage": 2}


# ---- lip sync ---------------------------------------------------------------------------------
def test_every_speech_mouth_maps_to_one_of_the_six_screen_mouths() -> None:
    js = (STATIC / "companion" / "speech.js").read_text(encoding="utf-8")
    listed = re.search(r"export const SPEECH_MOUTHS = \[([^\]]*)\]", js)
    assert listed
    speech_mouths = re.findall(r'"([A-Z]+|rest)"', listed.group(1))
    assert len(speech_mouths) == 14
    assert set(config.MOUTH_FOR_VISEME) == set(speech_mouths)
    assert set(config.MOUTH_FOR_VISEME.values()) == set(config.FACE_MOUTHS)
    assert len(config.FACE_MOUTHS) == 6
    m = config.MOUTH_FOR_VISEME
    assert (m["rest"], m["MBP"], m["A"], m["O"], m["UW"], m["E"], m["I"]) == (
        "closed",
        "pressed",
        "open",
        "round",
        "round",
        "smile",
        "smile",
    )


# ---- routes -----------------------------------------------------------------------------------
def test_the_page_gets_the_manifest_and_settings(client: TestClient) -> None:
    body = client.get("/api/companion").json()
    assert body["kinds"] == ["sprout", "cloud"] and body["default"] == "sprout"
    assert body["stage_min_items"] == [0, 2, 4, 7, 11, 16]
    assert body["mouth_for_viseme"]["MBP"] == "pressed"
    assert body["art"]["sprout"]["stage_1.png"]["panel"] == [100, 872, 342, 258]
    assert body["art"]["sprout"]["stage_1.png"]["rim_y"] == 745
    assert "note" not in body["art"]


def test_a_broken_manifest_is_reported(client: TestClient, art: Path) -> None:
    (art / "manifest.json").write_text(
        json.dumps(_broken(lambda m: m["sprout"].pop("stage_1.png")))
    )
    assert client.get("/api/companion").status_code == 422


def test_only_manifest_images_are_served(client: TestClient) -> None:
    r = client.get("/companion-art/sprout/stage_1.png")
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"
    assert client.get("/companion-art/cloud/cloud.png").status_code == 200
    for bad in (
        "/companion-art/reference/sheet.png",  # for looking only
        "/companion-art/sprout/stage_9.png",
        "/companion-art/sprout/manifest.json",
        "/companion-art/sprout/..%2Fmanifest.json",
        "/companion-art/cloud/stage_1.png",
    ):
        assert client.get(bad).status_code == 404, bad


def test_pages_load_the_companion_as_modules(client: TestClient) -> None:
    lab = client.get("/companion")
    assert lab.status_code == 200
    assert '<script type="module" src="/static/companion/companion-page.js">' in lab.text
    page = client.get("/").text
    assert '<script type="module" src="/static/companion/playground.js">' in page
    assert 'id="pipBody"' in page
    js = client.get("/static/companion/companion.js")
    assert js.status_code == 200 and js.headers["content-type"].startswith("text/javascript")


def test_the_old_character_work_is_gone(client: TestClient) -> None:
    for path in (
        "/rig",
        "/pip-lab",
        "/api/rig",
        "/api/pip-kit",
        "/api/characters",
        "/api/character/learner-boy",
        "/pip/listening.png",
        "/static/pip-engine/pip.js",
        "/static/vendor/pixi-8.23.0.min.mjs",
    ):
        assert client.get(path).status_code == 404, path
    for gone in ("pip-engine", "vendor", "pip", "rig.html", "pip-lab.html", "human-rig.html"):
        assert not (STATIC / gone).exists(), gone
    for gone in ("kits", "packs", "pip-rig.json"):
        assert not (config.PROJECT_ROOT / "design" / "characters" / gone).exists(), gone


def test_companion_files_call_pip_it() -> None:
    files = [
        STATIC / "companion.html",
        STATIC / "index.html",
        *sorted((STATIC / "companion").glob("*.js")),
    ]
    for f in files:
        text = f.read_text(encoding="utf-8")
        assert not re.search(r"\b(he|him|his|himself)\b", text, re.IGNORECASE), f.name
