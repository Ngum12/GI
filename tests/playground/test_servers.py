from __future__ import annotations

import subprocess
from pathlib import Path

import pytest

from gi_engine.playground import config, servers


class FakeProc:
    def __init__(self, exit_code: int | None = None) -> None:
        self.returncode = exit_code
        self.terminated = False

    def poll(self) -> int | None:
        return self.returncode

    def terminate(self) -> None:
        self.terminated = True
        self.returncode = 0

    def wait(self, timeout: float | None = None) -> int:
        return 0

    def kill(self) -> None:
        self.returncode = -9


class World:
    """A fake machine: a health answer that turns on after some polls, and a clock."""

    def __init__(self, healthy_after: int | None = 2, exit_code: int | None = None) -> None:
        self.healthy_after = healthy_after
        self.exit_code = exit_code
        self.started: list[list[str]] = []
        self.kwargs: list[dict] = []
        self.polls = 0
        self.now = 0.0
        self.running = False

    def healthy(self, url: str) -> bool:
        if not self.running:
            return False
        self.polls += 1
        return self.healthy_after is not None and self.polls > self.healthy_after

    def popen(self, cmd: list[str], **kwargs: object) -> FakeProc:
        self.started.append(cmd)
        self.kwargs.append(kwargs)
        self.running = True
        return FakeProc(self.exit_code)

    def clock(self) -> float:
        return self.now

    def sleep(self, s: float) -> None:
        self.now += s


def spec(tmp_path: Path) -> servers.Spec:
    exe, model = tmp_path / "llama-server.exe", tmp_path / "model.gguf"
    exe.write_bytes(b"")
    model.write_bytes(b"")
    return servers.Spec(
        "voice", exe, model, "http://127.0.0.1:8080", ("-t", "4"), (tmp_path / "pub",)
    )


def managed(tmp_path: Path, world: World) -> servers.Managed:
    return servers.Managed(
        spec(tmp_path),
        healthy=world.healthy,
        popen=world.popen,
        clock=world.clock,
        sleep=world.sleep,
    )


def test_starts_on_loopback_waits_until_it_answers_and_sends_output_nowhere(tmp_path: Path) -> None:
    world = World(healthy_after=3)
    m = managed(tmp_path, world)
    assert m.start() == "started"
    assert world.started == [
        [
            str(tmp_path / "llama-server.exe"),
            "-m",
            str(tmp_path / "model.gguf"),
            "--host",
            "127.0.0.1",
            "--port",
            "8080",
            "-t",
            "4",
        ]
    ]
    assert world.kwargs[0]["stdout"] is subprocess.DEVNULL
    assert world.kwargs[0]["stderr"] is subprocess.DEVNULL
    assert (tmp_path / "pub").is_dir()
    assert m.owned and m.note == ""
    m.stop()
    assert not m.owned


def test_a_server_already_answering_is_used_and_left_alone(tmp_path: Path) -> None:
    world = World(healthy_after=0)
    world.running = True  # started by hand
    m = managed(tmp_path, world)
    assert m.start() == "running"
    assert world.started == [] and not m.owned
    m.stop()  # nothing of ours to stop


def test_missing_files_exits_and_timeouts_are_reported(tmp_path: Path) -> None:
    world = World()
    m = servers.Managed(
        servers.Spec("voice", tmp_path / "nope.exe", tmp_path / "m", "http://127.0.0.1:8080"),
        healthy=world.healthy,
        popen=world.popen,
    )
    assert m.start().startswith("missing") and world.started == []
    crashed = managed(tmp_path, World(exit_code=1))
    assert crashed.start() == "exited with code 1" and not crashed.owned
    silent = managed(tmp_path, World(healthy_after=None))
    assert silent.start(timeout_s=3) == "no answer after 3 s"


def test_a_server_we_started_that_stops_is_started_again(tmp_path: Path) -> None:
    world = World(healthy_after=0)
    m = managed(tmp_path, world)
    m.start()
    m.proc.returncode = 1  # it stopped
    world.running = False
    m.watch()
    assert len(world.started) == 2 and m.owned


def test_default_servers_are_our_voice_and_listening_on_loopback() -> None:
    got = {s.name: s for s in servers.specs({})}
    assert got["voice"].url == "http://127.0.0.1:8080"
    assert got["listening"].url == config.STT_URL
    assert got["voice"].model == config.VOICE_MODEL_FILE
    assert got["listening"].model == config.STT_MODEL_FILE
    assert "--convert" not in got["listening"].command()  # no temporary audio files
    with pytest.raises(Exception, match="loopback"):
        servers.specs({config.STT_URL_ENV: "http://10.0.0.2:8081"})
