from __future__ import annotations

from pathlib import Path

from gi_engine.locales import Locales
from gi_engine.memory import config as memory_config
from gi_engine.memory.retrieval import HybridRetriever
from gi_engine.sim import retrieval_sweep as sweep
from gi_engine.sim.retrieval_cases import CaseItem, RetrievalCase, write_cases
from gi_engine.sim.retrieval_eval import _item
from gi_engine.sim.retrieval_sweep import CURRENT, Setting, SweepScores

from ..memory.test_retrieval import FakeEmbedder

ITEMS = [
    CaseItem("m0", "The parts must be the same size.", "same size parts"),
    CaseItem("m1", "Plants need light.", "plants need light"),
]


def case(source: str, cue: str, relevant: list[str], scored: bool = True) -> RetrievalCase:
    stop = tuple(Locales().stopwords())
    items = [_item(i.id, i.claim, i.child_words, "en") for i in ITEMS]
    found = HybridRetriever(FakeEmbedder(), stop).search(cue, items, 8)
    return RetrievalCase(
        "pack", "t", "en", 1, source, "q", scored, cue, ITEMS, relevant, [i.id for i in found]
    )


def scores(hits: int, generic_hits: int) -> SweepScores:
    return SweepScores(10, hits, 0.0, 0.0, 0, 0, 0, 5, generic_hits, 0, 0, 0, 0, 0)


def test_current_setting_reproduces_the_recorded_search(tmp_path: Path) -> None:
    cases = [
        case("quiz", "When we make halves, are the pieces fair?", ["m0"]),
        case("quiz", "Why does the sun matter?", ["m1"]),
        case("generic", "Who won the football match?", []),
    ]
    out = sweep.sweep(cases, FakeEmbedder(), [CURRENT], Locales())[CURRENT]
    assert out.mismatched == 0
    assert (out.quiz, out.hits, out.generic, out.generic_hits) == (2, 2, 1, 0)


def test_choose_takes_best_hits_without_more_generic_hits() -> None:
    noisy = Setting(0.40, "both")
    better = Setting(0.45, "dense")
    tie_low = Setting(0.40, "none")
    table = {
        CURRENT: scores(5, 1),
        noisy: scores(9, 2),  # more generic hits than current: not allowed
        better: scores(7, 1),
        tie_low: scores(7, 0),
    }
    assert sweep.choose(table) == better  # tie on hits: the higher floor


def test_choose_keeps_current_on_a_tie() -> None:
    assert sweep.choose({CURRENT: scores(5, 1), Setting(0.55, "none"): scores(5, 0)}) == CURRENT


def test_run_writes_both_tables(tmp_path: Path) -> None:
    select, held = tmp_path / "select.jsonl", tmp_path / "held.jsonl"
    write_cases(select, [case("quiz", "Why does the sun matter?", ["m1"])])
    write_cases(held, [case("quiz", "Are the halves the same size?", ["m0"])])
    chosen, text = sweep.run(select, held, FakeEmbedder())
    assert "## Selection cases" in text and "## Held-out cases" in text
    assert f"Chosen: {chosen.name}." in text
    assert chosen.rewrite in memory_config.QUERY_REWRITE_MODES
