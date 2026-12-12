"""The whole child app flow in headless Chrome, with fake models (e2e/flow.mjs, e2e/serve.py).

Skipped without Chrome or Node. Screenshots go to GI_E2E_SHOTS when it is set, else a temp dir.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

E2E = Path(__file__).parent / "e2e"
ROOT = Path(__file__).resolve().parents[2]
CHROME = os.environ.get("CHROME", "C:/Program Files/Google/Chrome/Application/chrome.exe")
NODE = shutil.which("node")
FLOW_TIMEOUT_S = 900

pytestmark = pytest.mark.skipif(
    not (NODE and Path(CHROME).exists()), reason="needs Node and Chrome"
)


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def listening(port: int) -> bool:
    """A loopback probe (the test guard keeps loopback open and refuses everything else)."""
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", port)) == 0


@pytest.fixture
def server(tmp_path: Path):
    port = free_port()
    proc = subprocess.Popen(
        [sys.executable, "-m", "tests.childapp.e2e.serve", str(port), str(tmp_path / "data")],
        cwd=ROOT,
    )
    base = f"http://127.0.0.1:{port}"
    try:
        for _ in range(240):
            if listening(port):
                break
            time.sleep(0.25)
        else:
            raise RuntimeError("the e2e server did not start")
        yield base
    finally:
        proc.terminate()
        proc.wait(timeout=20)


def test_whole_flow(server: str, tmp_path: Path) -> None:
    shots = Path(os.environ.get("GI_E2E_SHOTS") or tmp_path / "shots")
    run = subprocess.run(
        [NODE, str(E2E / "flow.mjs"), server, str(shots)],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=FLOW_TIMEOUT_S,
    )
    report = json.loads(run.stdout.strip().splitlines()[-1])
    (shots / "report.json").write_text(json.dumps(report, indent=1), encoding="utf-8")
    assert "failed" not in report, report["failed"] + "\n" + run.stderr[-2000:]
    assert report["errors"] == []
    # Accessibility: every control named, every target at least 56 px, text contrast.
    assert report["labels"] == []
    assert report["targets"] == []
    assert report["covered"] == []
    assert report["contrast"] == []
    # No right/wrong marks anywhere; no raw string keys on screen.
    assert report["marks"] == []
    assert report["keys"] == []
    # Focus order: the keyboard only reaches what is shown, top bar before the screen's controls.
    for name, seq in report["focus"].items():
        assert not [f for f in seq if f.startswith("HIDDEN")], (name, seq)
    teach = report["focus"]["teach"]
    marks = ("#homeBtn", "#finishBtn", "#typeBtn", "#micBtn", "button Send Pip a heart")
    order = [next((i for i, f in enumerate(teach) if f.startswith(k)), -1) for k in marks]
    assert -1 not in order and order == sorted(order), teach
    assert "Consent" in report["consent"]
    # Coming back: Pip greets the child, then recalls something taught last time (from memory).
    said = report["returnSaid"]
    assert "Hello, Zuri!" in said, said
    after = said[said.index("Hello, Zuri!") + 1 :]
    assert any("half" in line or "cake" in line for line in after), said
    assert report["frTitle"] == "Qu'est-ce que tu vas m'apprendre aujourd'hui ?"
    assert report["offline"] is True
    # Pip speaks with Kokoro (our server's /tts); the browser's voice is only the fallback.
    voice = report["voice"]
    assert voice["kokoro"] > 10 and voice["browser"] == 0 and voice["mime"] == 0, voice
    assert len(report["shots"]) == 24 * 2
    # Talking to Pip: English, switch on with consent; the words appear in the text box.
    assert report["heard"] == "the sun is a star"
    assert report["frMic"] == {"live": False, "shown": False}  # French: no microphone yet
    # The teaching mat: no number appears that the child did not make by building and tapping,
    # on the mat or in Pip's words.
    mat = report["mat"]
    assert mat["before"] == [] and mat["inCircle"] == [], mat
    assert mat["half"] == ["1"], mat  # one bean counted; the circle waits for the child
    assert mat["reset"] == [], mat  # a counted bean tapped again: the counting starts over
    assert sorted(mat["counted"]) == ["1", "2", "2"], mat  # beans 1 and 2, the circle's 2
    assert mat["sentence"] == "2 beans, I counted 2", mat
    assert mat["snapshot"] == "data:image/png;base64,", mat
    made = set(mat["made"])
    for line in [*mat["pip"], mat["bubble"]]:
        assert set(re.findall(r"\d+", line)) <= made, (line, mat)
