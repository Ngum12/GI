"""Fine-tune data v1.3 new items: reproducible, every pair passes the offline filter, EN and
FR balanced, nothing shared with the held-out sets (v1-v4, closing), and the items keep their
own rules (no comparison unless the child made it, no fuzzy number stated, the child's rule
applied, "You said" only about memory, every restate and rule question paired with an
empty-memory not-taught reply, fraction-like seeds apart from the fractions pack)."""

import json
import random
import re
from collections import Counter
from pathlib import Path

import pytest
import yaml

from gi_engine.text import fold
from models.voice.eval.rules import WORD_RE
from models.voice.finetune.filter import PairFilter
from models.voice.finetune.v13_items import (
    ITEMS,
    MIN_ATTRIBUTION_SHARE,
    NT_PER_QUESTION,
    PER_ITEM,
    PER_NO_KEEP,
    PER_SITUATION,
    V13Builder,
    fallback_lines,
    generate,
    says_fallback,
)
from tests.voice.test_heldout_v2 import HELDOUT_V2, _runs
from tests.voice.test_heldout_v2 import TOPICS as TOPICS_V2
from tests.voice.test_heldout_v3 import HELDOUT_V1, HELDOUT_V3, _case_lines
from tests.voice.test_heldout_v3 import TOPICS as TOPICS_V3
from tests.voice.test_heldout_v4 import HELDOUT_V4
from tests.voice.test_heldout_v4 import TOPICS as TOPICS_V4

ROOT = Path(__file__).resolve().parents[2]
ITEMS_FILE = ROOT / "data" / "finetune" / "v1.3" / "new_items.jsonl"
FRACTIONS = [
    ROOT / "content" / "packs" / "math.fractions.intro" / "pack.yaml",
    *sorted((ROOT / "content" / "sim" / "math.fractions.intro").glob("*.yaml")),
]
SEEDS = ROOT / "models" / "voice" / "finetune" / "seeds" / "v13.yaml"
CLOSING = [
    ROOT / "data" / "eval" / "closing-fresh" / "cases.yaml",
    ROOT / "data" / "eval" / "closing-fresh-2" / "cases.yaml",
]
COMPARES = re.compile(r"\b(like|comme|ressembl\w*)\b", re.IGNORECASE)


@pytest.fixture(scope="module")
def rows() -> list[dict]:
    return generate()[0]


def test_committed_items_are_reproducible(rows: list[dict]) -> None:
    lines = ITEMS_FILE.read_text(encoding="utf-8").splitlines()
    assert [json.loads(line) for line in lines] == rows


def test_counts_balanced(rows: list[dict]) -> None:
    got = Counter((r["item"], r["lang"]) for r in rows)
    for item in ITEMS:
        if item == "fr_recall_varied":
            assert got[(item, "fr")] == 2 * PER_ITEM and not got[(item, "en")]
        elif item == "no_keep":
            assert got[(item, "en")] == got[(item, "fr")] == sum(PER_NO_KEEP.values())
        elif item == "situation":
            assert got[(item, "en")] == got[(item, "fr")] == PER_SITUATION
        elif item == "not_taught_pair":
            assert got[(item, "en")] > 0 and got[(item, "fr")] > 0
        elif item == "no_comparison":  # French: fewer distinct pairs than wanted
            assert got[(item, "en")] == PER_ITEM and 0 < got[(item, "fr")] <= PER_ITEM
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
    for topic in (*TOPICS_V2, *TOPICS_V3, *TOPICS_V4):
        topic = fold(topic)
        assert not {topic, topic + "s", topic + "x"} & words, topic
    heldout = [
        line
        for p in (HELDOUT_V1, HELDOUT_V2, HELDOUT_V3, HELDOUT_V4, *CLOSING)
        for line in _case_lines(p)
    ]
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


def test_no_duplicate_pairs(rows: list[dict]) -> None:
    keys = Counter((r["lang"], r["move"], fold(r["child"]), fold(r["reply"])) for r in rows)
    assert max(keys.values()) == 1
    assert len({r["id"] for r in rows}) == len(rows)


@pytest.mark.parametrize("item", ["restate_wrong", "fraction_like"])
@pytest.mark.parametrize("lang", ["en", "fr"])
def test_restate_says_who_taught_it(rows: list[dict], item: str, lang: str) -> None:
    pf = PairFilter()
    said = [
        r
        for r in rows
        if r["item"] == item
        and r["lang"] == lang
        and r["move"] == "recall_point"
        and r.get("variant") in (None, "restate")
    ]
    share = sum(pf.attributes(r["reply"]) for r in said) / len(said)
    assert share >= MIN_ATTRIBUTION_SHARE, share


def test_every_restate_and_rule_question_has_a_paired_negative(rows: list[dict]) -> None:
    b = V13Builder(random.Random(0))
    pf = PairFilter()
    pairs = Counter((r["lang"], r["child"]) for r in rows if r["item"] == "not_taught_pair")
    for lang in ("en", "fr"):
        for _, question in b.questions(lang):
            assert pairs[(lang, question)] == NT_PER_QUESTION, (lang, question)
    for r in rows:
        if r["item"] == "not_taught_pair":
            assert r["move"] == "say_not_taught" and r["memory"] == []
        if r["move"] == "say_not_taught":
            assert not pf.attributes(r["reply"]), r["reply"]


def test_fuzzy_asks_are_not_the_fallback_line(rows: list[dict]) -> None:
    fallback = fallback_lines()
    fuzzy = [r for r in rows if r["item"] == "fuzzy_no_number"]
    assert not [r["reply"] for r in fuzzy if says_fallback(r, fallback)]


def test_situation_pairs_refer_without_knowing(rows: list[dict]) -> None:
    pf = PairFilter()
    sit = [r for r in rows if r["item"] == "situation"]
    refers = [r for r in sit if r["variant"] == "refers_to_situation"]
    assert refers and all(pf.refers_to_situation(r["reply"]) for r in refers)
    for r in sit:
        assert r["move"] == "say_not_taught" and len(r["memory"]) <= 1
        assert set(re.findall(r"\d+", r["reply"])) <= set(re.findall(r"\d+", r["child"]))


def _fraction_texts() -> list[str]:
    raw = yaml.safe_load(SEEDS.read_text(encoding="utf-8"))
    out: list[str] = []
    for lang in ("en", "fr"):
        out += [f["fact"] for f in raw[lang]["fraction_facts"]]
        out += [f["question"] for f in raw[lang]["fraction_facts"]]
        for r in raw[lang]["fraction_rules"]:
            out += [r["rule"], r["short"], *(x for p in r["problems"] for x in p)]
    return out


def test_fraction_like_seeds_share_no_wording_with_the_pack_or_scripts(rows: list[dict]) -> None:
    source = [p.read_text(encoding="utf-8") for p in FRACTIONS]
    seen = {run for t in source for line in t.splitlines() for run in _runs(line)}
    texts = _fraction_texts() + [r["reply"] for r in rows if r["item"] == "fraction_like"]
    shared = {t: sorted(_runs(t) & seen) for t in texts if _runs(t) & seen}
    assert not shared, shared
