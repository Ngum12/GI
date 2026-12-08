"""Fetch public-domain children's books from Project Gutenberg through the Gutendex catalogue."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

USER_AGENT = "gi-voice-corpus/0.1 (research corpus builder)"
START_MARKERS = ("*** START OF", "***START OF")
END_MARKERS = (
    "*** END OF",
    "***END OF",
    "End of the Project Gutenberg",
    "End of Project Gutenberg",
)


def _get(url: str, timeout: int = 300, retries: int = 3, backoff_s: float = 30.0) -> bytes:
    """GET with retries: the Gutendex catalogue can take over a minute per page."""
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return resp.read()
        except (TimeoutError, urllib.error.URLError):
            if attempt == retries - 1:
                raise
            time.sleep(backoff_s)
    raise AssertionError("unreachable")


def list_books(api: str, language: str, topic: str, limit: int) -> list[dict]:
    """Public-domain (copyright=false) books for a language and topic, most downloaded first."""
    query = urllib.parse.urlencode({"languages": language, "topic": topic, "copyright": "false"})
    url: str | None = f"{api}?{query}"
    books: list[dict] = []
    while url and len(books) < limit:
        page = json.loads(_get(url))
        for b in page["results"]:
            if b.get("copyright") is False and b.get("languages") == [language] and _text_url(b):
                books.append(b)
        url = page.get("next")
    return books[:limit]


def _text_url(book: dict) -> str | None:
    for fmt, url in book.get("formats", {}).items():
        if fmt.startswith("text/plain") and not url.endswith(".zip"):
            return url
    return None


def strip_boilerplate(text: str) -> str:
    """Keep only the book body between the Gutenberg start and end markers."""
    lines = text.splitlines()
    start, end = 0, len(lines)
    for i, line in enumerate(lines):
        if line.strip().startswith(START_MARKERS):
            start = i + 1
            break
    for i in range(len(lines) - 1, start, -1):
        if lines[i].strip().startswith(END_MARKERS):
            end = i
            break
    return "\n".join(lines[start:end])


def download(books: list[dict], out_dir: Path, delay_s: float) -> list[dict]:
    """Save each book body as text and return manifest rows. Skips files already present."""
    out_dir.mkdir(parents=True, exist_ok=True)
    rows = []
    for b in books:
        path = out_dir / f"pg{b['id']}.txt"
        if not path.exists():
            raw = _get(_text_url(b))
            path.write_text(
                strip_boilerplate(raw.decode("utf-8", errors="replace")), encoding="utf-8"
            )
            time.sleep(delay_s)
        rows.append(
            {
                "id": b["id"],
                "title": b["title"],
                "language": b["languages"][0],
                "authors": [a["name"] for a in b.get("authors", [])],
                "file": path.name,
            }
        )
    return rows
