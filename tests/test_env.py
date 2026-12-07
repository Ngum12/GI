from __future__ import annotations

import os
from pathlib import Path

import pytest

from gi_engine import env


def test_key_status_never_shows_the_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(env.API_KEY_ENV, "sk-test-secret-value")
    assert env.key_status() == "API key present: yes"
    assert "secret" not in env.key_status()


@pytest.mark.parametrize("value", ["", "   "])
def test_empty_key_counts_as_absent(value: str, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(env.API_KEY_ENV, value)
    assert env.key_status() == "API key present: no"


def test_load_env_reads_file_without_overriding(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    dotenv = tmp_path / ".env"
    dotenv.write_text("GI_TEST_FROM_FILE=file\nGI_TEST_ALREADY_SET=file\n", encoding="utf-8")
    monkeypatch.delenv("GI_TEST_FROM_FILE", raising=False)
    monkeypatch.setenv("GI_TEST_ALREADY_SET", "process")
    env.load_env(dotenv)
    assert os.environ["GI_TEST_FROM_FILE"] == "file"
    assert os.environ["GI_TEST_ALREADY_SET"] == "process"
    monkeypatch.delenv("GI_TEST_FROM_FILE")


def test_missing_file_is_fine(tmp_path: Path) -> None:
    env.load_env(tmp_path / "absent.env")
