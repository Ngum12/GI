"""Retrieval cases: what each assessment recall searched, kept for offline diagnosis.

System side only. A case holds the cue, every recallable item the search saw, which of them
the judge put on the question's concepts (relevant) and what the search returned, so a
retrieval setting can be re-tried later without any model call (gi_engine.sim.retrieval_sweep).
"""

from __future__ import annotations

import json
from collections.abc import Sequence
from dataclasses import asdict, dataclass, field
from pathlib import Path

from gi_engine.memory.models import MemoryItem
from gi_engine.memory.retrieval import Ranking, Retriever

CASES_FILE = "retrieval_cases.jsonl"


class CapturingRetriever:
    """Passes every search through unchanged and remembers the last one."""

    def __init__(self, inner: Retriever) -> None:
        self.inner = inner
        self.last: tuple[str, list[MemoryItem]] | None = None

    def search(self, cue: str, items: Sequence[MemoryItem], k: int) -> list[MemoryItem]:
        self.last = (cue, list(items))
        return self.inner.search(cue, items, k)

    def explain(self, cue: str, items: Sequence[MemoryItem]) -> list[Ranking]:
        explain = getattr(self.inner, "explain", None)
        if explain is None:
            return [Ranking(i.id, None, None, None, None) for i in items]
        return explain(cue, items)


@dataclass
class CaseItem:
    id: str
    claim: str
    child_words: str
    links: list[list[str]] = field(default_factory=list)  # [target id, kind], as stored
    r_eff: float | None = None  # just before the recall


@dataclass
class RetrievalCase:
    pack_id: str
    teacher_id: str
    language: str
    day: int
    source: str  # quiz | pack | generic
    question_id: str
    scored: bool
    cue: str
    items: list[CaseItem]
    relevant: list[str]
    retrieved: list[str]
    cause: str | None = None
    rankings: list[Ranking] = field(default_factory=list)  # relevant items only

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False, sort_keys=True)

    @classmethod
    def from_json(cls, line: str) -> RetrievalCase:
        data = json.loads(line)
        data["items"] = [CaseItem(**i) for i in data["items"]]
        data["rankings"] = [Ranking(**r) for r in data["rankings"]]
        return cls(**data)


def case_items(
    items: Sequence[MemoryItem], r_effs: dict[str, float] | None = None
) -> list[CaseItem]:
    r_effs = r_effs or {}
    return [
        CaseItem(
            i.id,
            i.claim,
            i.child_words,
            [[link.target_id, link.kind.value] for link in i.links],
            round(r_effs[i.id], 6) if i.id in r_effs else None,
        )
        for i in items
    ]


def write_cases(path: Path, cases: Sequence[RetrievalCase]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes("".join(c.to_json() + "\n" for c in cases).encode("utf-8"))


def load_cases(path: Path) -> list[RetrievalCase]:
    text = path.read_text(encoding="utf-8")
    return [RetrievalCase.from_json(line) for line in text.splitlines() if line.strip()]
