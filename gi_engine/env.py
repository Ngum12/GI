"""Environment loading. The .env file (never committed) holds the API key.

`python -m gi_engine.check_env` reports only whether the key is set, never its value.
"""

from __future__ import annotations

import os
from pathlib import Path

from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DOTENV_PATH = PROJECT_ROOT / ".env"
API_KEY_ENV = "ANTHROPIC_API_KEY"


def load_env(path: Path = DOTENV_PATH) -> None:
    """Load .env into os.environ without overriding variables already set."""
    if path.is_file():
        load_dotenv(path, override=False)


def api_key_present() -> bool:
    return bool(os.environ.get(API_KEY_ENV, "").strip())


def key_status() -> str:
    return f"API key present: {'yes' if api_key_present() else 'no'}"
