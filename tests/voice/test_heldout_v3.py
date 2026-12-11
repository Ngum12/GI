"""Held-out v3: 20 new conversations, new topics, no wording shared with training or v1/v2."""

from collections import Counter
from pathlib import Path

from gi_engine.text import fold
from models.voice.eval.cases import load_cases
from models.voice.eval.rules import WORD_RE
from tests.voice.test_heldout_v2 import HELDOUT_V2, SOURCES, _runs, _training_texts

ROOT = Path(__file__).resolve().parents[2]
HELDOUT_V3 = ROOT / "data" / "eval" / "heldout-v3" / "cases.yaml"
HELDOUT_V1 = ROOT / "models" / "voice" / "eval" / "heldout_cases.yaml"
TOPICS = (
    "ladybird", "coccinelle", "tent", "tente", "peg", "piquet", "aquarium", "triple", "glove",
    "gant", "koala", "eucalyptus", "canoe", "canoë", "trumpet", "trompette", "lizard", "lezard",
    "cricket", "grillon",
)  # fmt: skip


def _case_lines(path: Path) -> list[str]:
    return [
        line
        for c in load_cases(path)
        for line in [c.request.child_turn, *(r.item.claim for r in c.request.recalled)]
    ]


def test_twenty_conversations_ages_6_to_11() -> None:
    cases = load_cases(HELDOUT_V3)
    assert len(cases) == 20
    assert {c.age for c in cases} == set(range(6, 12))
    assert Counter(c.language for c in cases) == {"en": 10, "fr": 10}
    assert not any(c.seen for c in cases)


def test_weighted_to_the_v1_2_failure_types() -> None:
    cases = load_cases(HELDOUT_V3)
    fuzzy = [c for c in cases if any(r.fuzzy for r in c.request.recalled)]
    assert len(fuzzy) == 6
    assert sum(c.request.mode == "try_problem" for c in cases) == 6


def test_new_topics_and_wording() -> None:
    texts = _training_texts()
    words = {fold(w) for t in texts for w in WORD_RE.findall(t)}
    for p in [*SOURCES, HELDOUT_V2]:
        words |= {fold(w) for w in WORD_RE.findall(p.read_text(encoding="utf-8"))}
    for topic in TOPICS:
        topic = fold(topic)
        assert not {topic, topic + "s", topic + "x"} & words, topic
    seen = {
        r for t in [*texts, *_case_lines(HELDOUT_V1), *_case_lines(HELDOUT_V2)] for r in _runs(t)
    }
    for c in load_cases(HELDOUT_V3):
        for line in [c.request.child_turn, *(r.item.claim for r in c.request.recalled)]:
            assert not _runs(line) & seen, (c.id, line, sorted(_runs(line) & seen))
