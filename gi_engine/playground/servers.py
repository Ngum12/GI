"""The playground's own model servers: our voice (llama-server) and listening (whisper-server).

Each starts only if nothing answers at its address yet (a server someone started by hand is used
and left alone), waits until /health answers, sends its output nowhere, is started again if it
stops, and is stopped with the playground. Both bind to loopback only.
"""

from __future__ import annotations

import os
import subprocess
import threading
import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlsplit

from gi_engine.playground import config, listen, voices

Healthy = Callable[[str], bool]


@dataclass(frozen=True)
class Spec:
    name: str  # "voice" | "listening"
    exe: Path
    model: Path
    url: str
    args: Sequence[str] = ()
    folders: Sequence[Path] = ()  # made before the start

    def command(self) -> list[str]:
        parts = urlsplit(self.url)
        return [
            str(self.exe),
            "-m",
            str(self.model),
            "--host",
            parts.hostname or config.HOST,
            "--port",
            str(parts.port),
            *self.args,
        ]


def specs(env: dict[str, str] | None = None) -> list[Spec]:
    env = dict(os.environ) if env is None else env
    public = config.DATA_DIR / "whisper-public"  # whisper-server wants a page folder: empty
    return [
        Spec(
            "voice",
            Path(env.get(config.LLAMA_SERVER_ENV) or config.LLAMA_SERVER_EXE),
            config.VOICE_MODEL_FILE,
            voices.server_url(env),
            config.VOICE_SERVER_ARGS,
        ),
        Spec(
            "listening",
            Path(env.get(config.WHISPER_SERVER_ENV) or config.WHISPER_SERVER_EXE),
            config.STT_MODEL_FILE,
            listen.server_url(env),
            (*config.STT_SERVER_ARGS, "--public", str(public)),
            (public,),
        ),
    ]


def healthy(url: str) -> bool:
    return voices.health_check(url)


@dataclass
class Managed:
    spec: Spec
    healthy: Healthy = healthy
    popen: Callable[..., subprocess.Popen] = subprocess.Popen
    clock: Callable[[], float] = time.monotonic
    sleep: Callable[[float], None] = time.sleep
    proc: subprocess.Popen | None = None
    note: str = ""  # why it is not answering, for the team's status
    _lock: threading.Lock = field(default_factory=threading.Lock)

    @property
    def owned(self) -> bool:
        return self.proc is not None

    def up(self) -> bool:
        return self.healthy(self.spec.url)

    def start(self, timeout_s: float = config.SERVER_START_TIMEOUT_S) -> str:
        """'running' (someone else's), 'started', or why it could not start."""
        with self._lock:
            if self.up():
                self.note = "" if self.owned else "running (not started by the playground)"
                return "running"
            for need in (self.spec.exe, self.spec.model):
                if not need.is_file():
                    self.note = f"missing {need}"
                    return self.note
            for folder in self.spec.folders:
                folder.mkdir(parents=True, exist_ok=True)
            self.proc = self.popen(
                self.spec.command(),
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            end = self.clock() + timeout_s
            while self.clock() < end:
                if self.proc.poll() is not None:
                    self.note = f"exited with code {self.proc.returncode}"
                    self.proc = None
                    return self.note
                if self.up():
                    self.note = ""
                    return "started"
                self.sleep(config.SERVER_POLL_S)
            self.note = f"no answer after {timeout_s:.0f} s"
            return self.note

    def watch(self) -> None:
        """Start again a server we started that has stopped."""
        if self.proc is not None and self.proc.poll() is not None:
            self.proc = None
            self.start()

    def stop(self) -> None:
        with self._lock:
            if self.proc is None:
                return
            self.proc.terminate()
            try:
                self.proc.wait(timeout=config.SERVER_STOP_TIMEOUT_S)
            except subprocess.TimeoutExpired:
                self.proc.kill()
            self.proc = None


class Servers:
    def __init__(self, managed: list[Managed]) -> None:
        self.managed = {m.spec.name: m for m in managed}
        self._stop = threading.Event()
        self._watcher: threading.Thread | None = None

    @classmethod
    def default(cls) -> Servers:
        return cls([Managed(s) for s in specs()])

    def start(self) -> dict[str, str]:
        """Start both at once and wait for both; then watch them."""
        out: dict[str, str] = {}
        threads = [
            threading.Thread(target=lambda m=m: out.__setitem__(m.spec.name, m.start()))
            for m in self.managed.values()
        ]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self._watcher = threading.Thread(target=self._watch, daemon=True)
        self._watcher.start()
        return out

    def _watch(self) -> None:
        while not self._stop.wait(config.SERVER_WATCH_S):
            for m in self.managed.values():
                m.watch()

    def status(self) -> dict[str, dict[str, object]]:
        return {
            name: {"up": m.up(), "started_here": m.owned, "note": m.note}
            for name, m in self.managed.items()
        }

    def stop(self) -> None:
        self._stop.set()
        for m in self.managed.values():
            m.stop()
