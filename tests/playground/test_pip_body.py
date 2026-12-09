"""Pip's body engine routes: the rig editor and lab pages, the kit files, the rig file."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from gi_engine.playground import config
from gi_engine.playground import rig as pip_rig
from gi_engine.playground.app import create_app

from ..sim.conftest import FakeFactory

PNG = b"\x89PNG\r\n\x1a\n" + b"\x00" * 16
STATIC = Path(config.__file__).parent / config.STATIC_DIR_NAME


@pytest.fixture
def kit(tmp_path: Path) -> Path:
    root = tmp_path / "kits"
    for group, name in [("body", "pip_body_01_body.png"), ("mouth", "pip_mouth_02_MBP.png")]:
        (root / group).mkdir(parents=True)
        (root / group / name).write_bytes(PNG)
    (root / "body" / "notes.txt").write_text("not a part")
    (tmp_path / "secret.png").write_bytes(PNG)
    return root


@pytest.fixture
def client(tmp_path: Path, kit: Path) -> TestClient:
    app = create_app(
        data_dir=tmp_path / "data",
        kit_dir=kit,
        rig_file=tmp_path / "rig" / "pip-rig.json",
        transport_factory=FakeFactory(),
        retriever_kind="bm25",
    )
    return TestClient(app)


def _rig() -> dict:
    return {
        "version": 1,
        "parts": {
            "body": {"pivot": [148.5, 370.0], "pos": [0, 0], "rot": 0, "scale": 1},
            "hand_point": {"pivot": [80, 210], "tip": [230, 60], "set_by_hand": True},
            "mouth_MBP": {"pivot": [107, 40], "scale": 1.2},
        },
    }


def test_rig_and_lab_pages_load_the_engine_as_modules(client: TestClient) -> None:
    for path, script in (("/rig", "rig-editor.js"), ("/pip-lab", "pip-lab.js")):
        r = client.get(path)
        assert r.status_code == 200
        assert f'<script type="module" src="/static/pip-engine/{script}">' in r.text
    for path in ("/static/pip-engine/pip.js", "/static/vendor/pixi-8.23.0.min.mjs"):
        r = client.get(path)
        assert r.status_code == 200
        assert r.headers["content-type"].startswith("text/javascript")  # module scripts


def test_playground_page_runs_pip_from_the_engine(client: TestClient) -> None:
    page = client.get("/").text
    assert '<script type="module" src="/static/pip-engine/playground.js">' in page
    assert 'id="pipBody"' in page


def test_kit_lists_and_serves_only_part_images(client: TestClient) -> None:
    assert client.get("/api/pip-kit").json() == {
        "body": ["pip_body_01_body.png"],
        "mouth": ["pip_mouth_02_MBP.png"],
    }
    r = client.get("/pip-kit/body/pip_body_01_body.png")
    assert r.status_code == 200 and r.headers["content-type"] == "image/png"
    for bad in (
        "/pip-kit/body/notes.txt",
        "/pip-kit/secrets/pip_body_01_body.png",
        "/pip-kit/body/..%2F..%2Fsecret.png",
        "/pip-kit/body/pip_body_99_missing.png",
    ):
        assert client.get(bad).status_code == 404, bad


def test_rig_round_trip(client: TestClient, tmp_path: Path) -> None:
    assert client.get("/api/rig").status_code == 404  # nothing saved yet: the page guesses
    r = client.post("/api/rig", json=_rig())
    assert r.status_code == 200 and r.json() == {"saved": 3}
    saved = client.get("/api/rig").json()
    assert saved["parts"]["hand_point"]["tip"] == [230, 60]
    assert saved["parts"]["hand_point"]["set_by_hand"] is True
    assert saved["parts"]["mouth_MBP"]["pos"] == [0, 0]  # defaults filled in
    text = (tmp_path / "rig" / "pip-rig.json").read_bytes()
    assert b"\r\n" not in text and text.endswith(b"\n")


@pytest.mark.parametrize(
    "change",
    [
        lambda r: r["parts"]["body"].update(scale=0),
        lambda r: r["parts"]["body"].update(scale=50),
        lambda r: r["parts"]["body"].update(colour="orange"),
        lambda r: r["parts"]["body"].pop("pivot"),
        lambda r: r["parts"].update({"../body": {"pivot": [0, 0]}}),
        lambda r: r.update(extra=1),
    ],
)
def test_rig_rejects_bad_files(client: TestClient, tmp_path: Path, change) -> None:  # noqa: ANN001
    rig = _rig()
    change(rig)
    assert client.post("/api/rig", json=rig).status_code == 422
    assert not (tmp_path / "rig" / "pip-rig.json").exists()


def test_rig_rejects_numbers_that_are_not_finite(tmp_path: Path) -> None:
    rig = _rig()
    rig["parts"]["body"]["rot"] = float("nan")
    with pytest.raises(ValueError):
        pip_rig.Rig.model_validate(rig)


def test_a_broken_rig_file_is_reported(client: TestClient, tmp_path: Path) -> None:
    path = tmp_path / "rig" / "pip-rig.json"
    path.parent.mkdir(parents=True)
    path.write_text('{"version": 1, "parts": {"body": {}}}')
    assert client.get("/api/rig").status_code == 422


def test_engine_files_call_pip_it() -> None:
    files = [
        STATIC / "rig.html",
        STATIC / "pip-lab.html",
        *sorted((STATIC / "pip-engine").glob("*.js")),
    ]
    for f in files:
        text = f.read_text(encoding="utf-8")
        assert not re.search(r"\b(he|him|his|himself)\b", text, re.IGNORECASE), f.name
