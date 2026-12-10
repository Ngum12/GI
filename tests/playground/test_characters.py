"""Character packs for the body engine: the pack files, the kit routes, the rig file and the
pages that pick a character."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from gi_engine.playground import characters, config
from gi_engine.playground.app import create_app

from ..sim.conftest import FakeFactory

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
STATIC = Path(config.__file__).parent / config.STATIC_DIR_NAME
PACK = {
    "name": "Girl",
    "kit": "learner-girl",
    "settings": {"voice": {"en": "en-aoede"}, "seed": 3, "springs": {"hair": [70, 6]}},
}


@pytest.fixture
def dirs(tmp_path: Path) -> tuple[Path, Path]:
    kits, packs = tmp_path / "kits", tmp_path / "packs"
    for group, name in [("face-front", "head_base.png"), ("mouth-front", "mouth_MBP.png")]:
        (kits / "learner-girl" / group).mkdir(parents=True)
        (kits / "learner-girl" / group / name).write_bytes(PNG)
    (kits / "learner-girl" / "face-front" / "notes.txt").write_text("not a part")
    (kits / "learner-girl" / "other").mkdir()
    (kits / "learner-girl" / "other" / "x.png").write_bytes(PNG)
    (packs / "learner-girl").mkdir(parents=True)
    (packs / "learner-girl" / "character.json").write_text(json.dumps(PACK))
    (packs / "Bad Name").mkdir()
    (packs / "Bad Name" / "character.json").write_text(json.dumps(PACK))
    (packs / "empty").mkdir()
    return kits, packs


@pytest.fixture
def client(tmp_path: Path, dirs: tuple[Path, Path]) -> TestClient:
    kits, packs = dirs
    app = create_app(
        data_dir=tmp_path / "data",
        kit_dir=kits,
        rig_file=tmp_path / "pip-rig.json",
        characters_dir=packs,
        transport_factory=FakeFactory(),
        retriever_kind="bm25",
    )
    return TestClient(app)


def _rig() -> dict:
    return {
        "version": 1,
        "parts": {
            "f_torso": {"pivot": [120, 300], "pos": [0, 0], "rot": 0, "scale": 1},
            "hand_point_palm": {"pivot": [80, 210], "tip": [230, 60], "set_by_hand": True},
        },
    }


def test_the_list_puts_pip_first_and_only_valid_packs(client: TestClient) -> None:
    assert client.get("/api/characters").json() == [
        {"id": "pip", "name": "Pip", "kind": "pip"},
        {"id": "learner-girl", "name": "Girl", "kind": "human"},
    ]


def test_a_pack_lists_its_kit_part_images(client: TestClient) -> None:
    body = client.get("/api/character/learner-girl").json()
    assert body["name"] == "Girl" and body["settings"]["voice"] == {"en": "en-aoede"}
    assert body["settings"]["springs"]["skirt"] == [60.0, 6.0]  # defaults filled in
    assert body["files"] == {"face-front": ["head_base.png"], "mouth-front": ["mouth_MBP.png"]}


def test_kit_files_are_served_and_nothing_else(client: TestClient) -> None:
    r = client.get("/character-kit/learner-girl/mouth-front/mouth_MBP.png")
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"
    for bad in (
        "/character-kit/learner-girl/face-front/notes.txt",
        "/character-kit/learner-girl/other/x.png",
        "/character-kit/learner-girl/face-front/..%2F..%2Fsecret.png",
        "/character-kit/learner-girl/face-front/missing.png",
        "/character-kit/pip/face-front/head_base.png",
        "/character-kit/nobody/face-front/head_base.png",
    ):
        assert client.get(bad).status_code == 404, bad


def test_unknown_and_broken_packs(client: TestClient, dirs: tuple[Path, Path]) -> None:
    assert client.get("/api/character/nobody").status_code == 404
    assert client.get("/api/character/pip").status_code == 404  # Pip is not a pack
    (dirs[1] / "learner-girl" / "character.json").write_text(json.dumps({**PACK, "extra": 1}))
    assert client.get("/api/character/learner-girl").status_code == 422


def test_rig_round_trip(client: TestClient, dirs: tuple[Path, Path]) -> None:
    assert client.get("/api/character/learner-girl/rig").status_code == 404  # the page guesses
    r = client.post("/api/character/learner-girl/rig", json=_rig())
    assert r.status_code == 200 and r.json() == {"saved": 2}
    saved = client.get("/api/character/learner-girl/rig").json()
    assert saved["parts"]["hand_point_palm"]["tip"] == [230, 60]
    text = (dirs[1] / "learner-girl" / "rig.json").read_bytes()
    assert b"\r\n" not in text and text.endswith(b"\n")
    assert client.post("/api/character/nobody/rig", json=_rig()).status_code == 404


def test_rig_part_limit(client: TestClient, dirs: tuple[Path, Path]) -> None:
    rig = _rig()
    part = {"pivot": [0, 0]}
    rig["parts"] = {f"p{i}": part for i in range(config.CHARACTER_RIG_MAX_PARTS + 1)}
    assert client.post("/api/character/learner-girl/rig", json=rig).status_code == 400
    assert not (dirs[1] / "learner-girl" / "rig.json").exists()


def test_the_rig_page_follows_the_character(client: TestClient) -> None:
    pip = client.get("/rig").text
    assert '<script type="module" src="/static/pip-engine/rig-editor.js">' in pip
    human = client.get("/rig?character=learner-girl").text
    assert '<script type="module" src="/static/pip-engine/human-rig-editor.js">' in human
    lab = client.get("/pip-lab").text
    assert 'id="charPick"' in lab


def test_the_shipped_packs_are_valid_and_their_kits_exist() -> None:
    found = characters.ids()
    assert {"learner-boy", "learner-girl"} <= set(found)
    for cid in found:
        pack = characters.load(cid)
        assert pack is not None
        files = characters.kit_files(pack)
        assert set(files) == set(config.CHARACTER_KIT_GROUPS), cid
        assert "manifest.json" not in sum(files.values(), [])
