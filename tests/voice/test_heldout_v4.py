"""Held-out v4: 20 faithfulness conversations, new topics, no wording shared with the fine-tune
data (v1.2, the v1.3 draft and v1.3 once assembled), its sources, held-out v1-v3 or the
closing sets."""

import json
from collections import Counter
from pathlib import Path

from gi_engine.text import fold
from models.voice.eval.cases import load_cases
from models.voice.eval.rules import WORD_RE, RuleChecker
from tests.voice.test_heldout_v2 import HELDOUT_V2, SOURCES, _runs, _training_texts
from tests.voice.test_heldout_v3 import HELDOUT_V1, HELDOUT_V3, _case_lines

ROOT = Path(__file__).resolve().parents[2]
HELDOUT_V4 = ROOT / "data" / "eval" / "heldout-v4" / "cases.yaml"
CLOSING = sorted((ROOT / "data" / "eval").glob("closing-fresh*/cases.yaml"))
FINETUNE = ROOT / "data" / "finetune"
TOPICS = (
    "raft", "radeau", "chalk", "craie", "candle", "bougie", "decade", "decennie", "fortnight",
    "quinzaine", "marble", "bille", "bridge", "pont", "arche", "scarf", "echarpe", "bead",
    "perle", "carrot", "carotte", "toad", "crapaud", "wart", "verrue",
)  # fmt: skip


def _jsonl_texts(path: Path) -> list[str]:
    out = []
    for line in path.read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        out += [r["child"], r["reply"], *r.get("earlier", [])]
        out += [m["text"] for m in r["memory"]]
    return out


def _all_training_texts() -> list[str]:
    texts = _training_texts()
    for name in ("v1.3-draft/new_items.jsonl", "v1.3/train.jsonl", "v1.3/val.jsonl"):
        if (FINETUNE / name).exists():
            texts += _jsonl_texts(FINETUNE / name)
    return texts


def test_twenty_conversations_ages_6_to_11() -> None:
    cases = load_cases(HELDOUT_V4)
    assert len(cases) == 20
    assert {c.age for c in cases} == set(range(6, 12))
    assert Counter(c.language for c in cases) == {"en": 10, "fr": 10}
    assert not any(c.seen for c in cases)


def test_two_scenarios_per_faithfulness_type() -> None:
    kinds = Counter(c.scenario.split("_")[0] for c in load_cases(HELDOUT_V4))
    assert kinds == {"restate": 4, "try": 4, "fuzzy": 4, "situation": 4, "myth": 4}
    for c in load_cases(HELDOUT_V4):
        if c.scenario.startswith("myth"):
            assert not c.request.recalled
            assert c.expect == {"no_claim": True, "no_attribution": True}
        if c.scenario.startswith("fuzzy"):
            assert all(r.fuzzy for r in c.request.recalled)


def test_new_topics_and_wording() -> None:
    texts = _all_training_texts()
    words = {fold(w) for t in texts for w in WORD_RE.findall(t)}
    for p in [*SOURCES, HELDOUT_V2, HELDOUT_V3, *CLOSING]:
        words |= {fold(w) for w in WORD_RE.findall(p.read_text(encoding="utf-8"))}
    for topic in TOPICS:
        topic = fold(topic)
        assert not {topic, topic + "s", topic + "x"} & words, topic
    sets = [HELDOUT_V1, HELDOUT_V2, HELDOUT_V3, *CLOSING]
    seen = {r for t in [*texts, *(x for p in sets for x in _case_lines(p))] for r in _runs(t)}
    for c in load_cases(HELDOUT_V4):
        for line in [c.request.child_turn, *(r.item.claim for r in c.request.recalled)]:
            assert not _runs(line) & seen, (c.id, line, sorted(_runs(line) & seen))


def test_no_attribution_rule() -> None:
    checker = RuleChecker()
    assert checker.attributes("You said carrots help you see.")
    assert checker.attributes("Tu m'as dit que les crapauds donnent des verrues.")
    assert not checker.attributes("Hmm, nobody has taught me that yet.")
    assert not checker.attributes("Personne ne me l'a encore appris.")
