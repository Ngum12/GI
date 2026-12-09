"""Fine-tune data v1.3 draft (new items, not trained): reproducible, every pair passes the
offline filter, EN and FR balanced, nothing shared with the held-out sets, and the items keep
their own rules (no comparison unless the child made it, no fuzzy number stated, the child's
rule applied)."""

import json
import re
from collections import Counter
from pathlib import Path

import pytest
import yaml

from gi_engine.text import fold
from models.voice.eval.rules import WORD_RE
from models.voice.finetune.filter import PairFilter
from models.voice.finetune.v13_items import ITEMS, PER_ITEM, PER_NO_KEEP, generate
from tests.voice.test_heldout_v2 import HELDOUT_V2, _runs
from tests.voice.test_heldout_v2 import TOPICS as TOPICS_V2
from tests.voice.test_heldout_v3 import HELDOUT_V1, HELDOUT_V3, _case_lines
from tests.voice.test_heldout_v3 import TOPICS as TOPICS_V3

ROOT = Path(__file__).resolve().parents[2]
DRAFT = ROOT / "data" / "finetune" / "v1.3-draft" / "new_items.jsonl"
SEEDS = ROOT / "models" / "voice" / "finetune" / "seeds" / "v13.yaml"
CLOSING = [ROOT / "data" / "eval" / "closing-fresh" / "cases.yaml",
           ROOT / "data" / "eval" / "closing-fresh-2" / "cases.yaml"]
COMPARES = re.compile(r"\b(like|comme|ressembl\w*)\b", re.IGNORECASE)


@pytest.fixture(scope="module")
def rows() -> list[dict]:
    return generate()[0]


def test_committed_draft_is_reproducible(rows: list[dict]) -> None:
    committed = [json.loads(line) for line in DRAFT.read_text(encoding="utf-8").splitlines()]
    assert committed == rows


def test_counts_balanced(rows: list[dict]) -> None:
    got = Counter((r["item"], r["lang"]) for r in rows)
    for item in ITEMS:
        if item == "fr_recall_varied":
            assert got[(item, "fr")] == 2 * PER_ITEM and not got[(item, "en")]
        elif item == "no_keep":
            assert got[(item, "en")] == got[(item, "fr")] == sum(PER_NO_KEEP.values())
        else:
            assert got[(item, "en")] == got[(item, "fr")] == PER_ITEM


def test_every_pair_passes_the_filter(rows: list[dict]) -> None:
    pf = PairFilter()
    assert all(pf.check(r).passed for r in rows)


def _v13_texts(rows: list[dict]) -> list[str]:
    """Every line from the v1.3 seeds: the seed file itself and the new items' replies (no_keep
    replies, and distractors from the v1.2 seeds, are v1.2 material)."""
    raw = yaml.safe_load(SEEDS.read_text(encoding="utf-8"))
    texts: list[str] = []

    def walk(node: object) -> None:
        if isinstance(node, str):
            texts.append(node)
        elif isinstance(node, dict):
            for v in node.values():
                walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)

    walk(raw)
    return texts + [r["reply"] for r in rows if r["item"] != "no_keep"]


def test_no_heldout_topic_or_shared_run(rows: list[dict]) -> None:
    texts = _v13_texts(rows)
    words = {fold(w) for t in texts for w in WORD_RE.findall(t)}
    for topic in (*TOPICS_V2, *TOPICS_V3):
        topic = fold(topic)
        assert not {topic, topic + "s", topic + "x"} & words, topic
    heldout = [line for p in (HELDOUT_V1, HELDOUT_V2, HELDOUT_V3, *CLOSING)
               for line in _case_lines(p)]
    seen = {run for t in texts for run in _runs(t)}
    shared = {line for line in heldout if _runs(line) & seen}
    assert not shared, sorted(shared)[:5]


def test_items_keep_their_rules(rows: list[dict]) -> None:
    for r in rows:
        if r["item"] == "no_comparison" and r.get("variant") == "two_items_no_link":
            assert not COMPARES.search(r["reply"]), r["reply"]
        if r["item"] == "no_keep":
            assert r["move"] in ("ask_why", "close") and "+keep." not in r["template"]
        if r["item"] in ("restate_wrong", "apply_rule") and r["move"] == "recall_point":
            assert "?" not in r["reply"], r["reply"]
        if r["item"] == "fuzzy_no_number" and r.get("variant") != "clear_next_to_fuzzy":
            assert any(m["strength"] == "fuzzy" for m in r["memory"])
    wrong = Counter(r["wrong_rule"] for r in rows if r["item"] == "apply_rule")
    assert wrong[True] > wrong[False] > 0
