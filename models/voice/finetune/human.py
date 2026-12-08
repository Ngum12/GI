"""Hand-written GI lines (data/finetune/human/dionne_lines.md): the highest-priority style
examples. Each one goes into training as written and guides the paraphrase prompt.

Format, one entry per line: move | lang | age_band | GI line [| child: ...] [| memory: a; b]
[| gi: f|m]. Lines starting with # are comments.
"""

from __future__ import annotations

import random
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
DIONNE_LINES = ROOT / "data" / "finetune" / "human" / "dionne_lines.md"
SOURCE = "human:dionne"
BAND_RE = re.compile(r"^(\d+)\s*-\s*(\d+)$")
GENDER_SEED = 11


def parse_line(line: str, n: int, rng: random.Random) -> dict | None:
    text = line.strip()
    if not text or text.startswith("#"):
        return None
    fields = [f.strip() for f in text.split("|")]
    if len(fields) < 4:
        raise ValueError(f"line {n}: expected move | lang | age_band | GI line")
    move, lang, band, reply, *extra = fields
    m = BAND_RE.match(band)
    if lang not in ("en", "fr") or not m:
        raise ValueError(f"line {n}: bad language or age band")
    ctx = {}
    for e in extra:
        key, _, value = e.partition(":")
        ctx[key.strip().lower()] = value.strip()
    memory = [
        {"text": t.strip(), "strength": "clear"}
        for t in ctx.get("memory", "").split(";")
        if t.strip()
    ]
    lo, hi = int(m.group(1)), int(m.group(2))
    return {
        "id": f"h{n:05d}",
        "move": move,
        "lang": lang,
        "age": (lo + hi) // 2,
        "age_band": band,
        # GI's gender only matters for French agreement; unstated lines get a seeded pick.
        "gender": ctx.get("gi") or rng.choice(("f", "m")),
        "memory": memory,
        "earlier": [],
        "child": ctx.get("child", ""),
        "reply": reply,
        "source": SOURCE,
        "template": "human",
        "ending": "human",
        "back_off": False,
    }


def load_human_lines(path: Path = DIONNE_LINES) -> list[dict]:
    if not path.exists():
        return []
    rng = random.Random(GENDER_SEED)
    out = []
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        rec = parse_line(line, n, rng)
        if rec:
            out.append(rec)
    return out
