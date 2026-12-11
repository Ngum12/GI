"""Fine-tune data v1.3, assembled: the v1.2 recipe (3,000 balanced pairs, rebuilt templates
without keep tails in ask_why, with plain recall leads) plus every v1.3 item; not-taught near
one third; every generated pair passes the offline filter."""

import json
from collections import Counter
from pathlib import Path

import pytest

from models.voice.finetune.assemble import TOTAL, VAL_SHARE
from models.voice.finetune.filter import PairFilter

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data" / "finetune" / "v1.3"
NOT_TAUGHT_RANGE = (0.31, 0.35)


@pytest.fixture(scope="module")
def rows() -> list[dict]:
    out = []
    for name in ("train.jsonl", "val.jsonl"):
        out += [json.loads(x) for x in (DATA / name).read_text(encoding="utf-8").splitlines()]
    return out


@pytest.fixture(scope="module")
def items() -> list[dict]:
    text = (DATA / "new_items.jsonl").read_text(encoding="utf-8")
    return [json.loads(x) for x in text.splitlines()]


def test_base_plus_every_v13_item(rows: list[dict], items: list[dict]) -> None:
    generated = [r for r in rows if not r["source"].startswith("human")]
    assert len(generated) == TOTAL + len(items)
    assert {r["id"] for r in items} <= {r["id"] for r in rows}
    assert len({r["id"] for r in rows}) == len(rows)
    stats = json.loads((DATA / "stats.json").read_text(encoding="utf-8"))
    assert stats["val"] == round(len(generated) * VAL_SHARE) and not stats["shortfall"]


def test_not_taught_near_one_third(rows: list[dict]) -> None:
    share = sum(r["move"] == "say_not_taught" for r in rows) / len(rows)
    assert NOT_TAUGHT_RANGE[0] <= share <= NOT_TAUGHT_RANGE[1], share


def test_every_generated_pair_passes_the_filter(rows: list[dict]) -> None:
    pf = PairFilter()
    fails = Counter(
        f for r in rows if not r["source"].startswith("human") for f in pf.check(r).failures
    )
    assert not fails, fails


def test_no_keep_line_after_a_why_question(rows: list[dict]) -> None:
    pf = PairFilter()
    assert not [
        r["reply"] for r in rows if r["move"] == "ask_why" and pf.has_keep(r["reply"], r["lang"])
    ]


def test_plain_recall_leads_are_used(rows: list[dict]) -> None:
    plain = (
        "en.recall_point:lead.lines.6",
        "en.recall_point:lead.lines.7",
        "fr.recall_point:lead.lines.6",
        "fr.recall_point:lead.lines.7",
    )
    assert any(r["template"].startswith(plain) for r in rows)
