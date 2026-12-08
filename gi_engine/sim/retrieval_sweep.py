"""Retrieval sweep: re-run recall search offline on captured retrieval cases.

python -m gi_engine.sim.retrieval_sweep --select <cases.jsonl> --held-out <cases.jsonl>
    [--out sweep.md]

Cases come from a sim run (retrieval_cases.jsonl in its report folder), so no model is called.
Every dense floor in SWEEP_FLOORS is tried with every query rewrite mode. The setting is chosen
on the --select cases only, by the rule in choose(); the --held-out cases are reported for every
setting but never used to choose. Offline means the search alone: what the GI would then recall
and say is not re-simulated.
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path

from gi_engine.locales import Locales
from gi_engine.memory import config as memory_config
from gi_engine.memory.links import with_links
from gi_engine.memory.models import Link, LinkKind, MemoryItem
from gi_engine.memory.retrieval import (
    Embedder,
    HybridRetriever,
    LocalEmbedder,
    LocalReranker,
    Reranker,
)
from gi_engine.memory.rewrite import QueryRewriter
from gi_engine.sim import config
from gi_engine.sim.final_test import refuse_final_test_packs
from gi_engine.sim.retrieval_cases import RetrievalCase
from gi_engine.sim.retrieval_cases import load_cases as _load_all
from gi_engine.sim.retrieval_eval import _item


@dataclass(frozen=True)
class Setting:
    floor: float
    rewrite: str

    @property
    def name(self) -> str:
        return f"floor {self.floor:.2f}, rewrite {self.rewrite}"


CURRENT = Setting(memory_config.HYBRID_DENSE_MIN_SIMILARITY, memory_config.HYBRID_QUERY_REWRITE)


@dataclass(frozen=True)
class SweepScores:
    quiz: int  # scored quiz cases with relevant memory
    hits: int  # ... with a relevant item in the top k
    recall_at_k: float
    mrr: float
    not_retrieved: int  # cases the recorded run did not retrieve
    recovered: int  # ... that this setting retrieves
    lost: int  # cases the recorded run retrieved that this setting misses
    generic: int
    generic_hits: int  # generic probes that retrieve any item
    pack_probes: int
    pack_probe_hits: int
    untaught: int  # quiz questions on concepts not taught yet
    untaught_hits: int
    mismatched: int  # cases whose top k differs from the recorded search

    @property
    def hit_at_k(self) -> float:
        return self.hits / self.quiz if self.quiz else 0.0


def case_memory(case: RetrievalCase) -> list[MemoryItem]:
    """The case's items as memory items, with their links."""
    items = []
    for i in case.items:
        item = _item(i.id, i.claim, i.child_words, case.language)
        item.links = [Link(target_id=t, kind=LinkKind(kind)) for t, kind in i.links]
        items.append(item)
    return items


def evaluate(
    retriever: HybridRetriever,
    cases: Sequence[RetrievalCase],
    k: int,
    follow_links: bool = False,
) -> SweepScores:
    """follow_links: the recall's link step (gi_engine/memory/links.py) after the search,
    with each item's R_eff as captured just before that recall."""
    quiz = hits = not_retrieved = recovered = lost = mismatched = 0
    generic = generic_hits = pack = pack_hits = untaught = untaught_hits = 0
    recalls: list[float] = []
    rranks: list[float] = []
    for case in cases:
        items = case_memory(case)
        searched = retriever.search(case.cue, items, k)
        if follow_links:
            r_eff = {i.id: i.r_eff for i in case.items}
            if any(v is None for v in r_eff.values()):
                raise ValueError("link following needs cases with R_eff (recapture them)")
            by_id = {i.id: i for i in items}
            searched = with_links(searched, by_id, lambda i, r=r_eff: r[i.id] or 0.0, k)
        found = [i.id for i in searched]
        mismatched += found != case.retrieved
        if case.source == "generic":
            generic += 1
            generic_hits += bool(found)
        elif case.source == "pack":
            pack += 1
            pack_hits += bool(found)
        elif not case.scored:
            untaught += 1
            untaught_hits += bool(found)
        elif case.relevant:
            relevant = set(case.relevant)
            hit = bool(relevant & set(found))
            was = bool(relevant & set(case.retrieved))
            quiz += 1
            hits += hit
            not_retrieved += not was
            recovered += hit and not was
            lost += was and not hit
            recalls.append(len(relevant & set(found)) / len(relevant))
            first = next((n for n, i in enumerate(found, start=1) if i in relevant), None)
            rranks.append(1.0 / first if first else 0.0)
    return SweepScores(
        quiz=quiz,
        hits=hits,
        recall_at_k=sum(recalls) / len(recalls) if recalls else 0.0,
        mrr=sum(rranks) / len(rranks) if rranks else 0.0,
        not_retrieved=not_retrieved,
        recovered=recovered,
        lost=lost,
        generic=generic,
        generic_hits=generic_hits,
        pack_probes=pack,
        pack_probe_hits=pack_hits,
        untaught=untaught,
        untaught_hits=untaught_hits,
        mismatched=mismatched,
    )


def sweep(
    cases: Sequence[RetrievalCase],
    embedder: Embedder,
    settings: Sequence[Setting],
    locales: Locales,
    k: int = memory_config.RECALL_TOP_K,
) -> dict[Setting, SweepScores]:
    stop = tuple(locales.stopwords())
    rewriter = QueryRewriter(stop, locales.query_framing())
    return {
        s: evaluate(
            HybridRetriever(
                embedder, stop, dense_min_similarity=s.floor, rewriter=rewriter, rewrite=s.rewrite
            ),
            cases,
            k,
        )
        for s in settings
    }


def choose(scores: dict[Setting, SweepScores]) -> Setting:
    """Highest Hit@k among settings with no more generic-probe hits than the current
    setting. Ties keep the current setting, then the higher floor, then the smaller
    rewrite (none, dense, both)."""
    allowed = [s for s, v in scores.items() if v.generic_hits <= scores[CURRENT].generic_hits]
    order = memory_config.QUERY_REWRITE_MODES
    return min(
        allowed,
        key=lambda s: (-scores[s].hits, s != CURRENT, -s.floor, order.index(s.rewrite)),
    )


def table(scores: dict[Setting, SweepScores], k: int, chosen: Setting | None = None) -> str:
    lines = [
        f"| Setting | Hit@{k} | Recall@{k} | MRR | Not retrieved recovered | Lost | "
        "Generic probes with hits | Pack probes with hits | Untaught questions with hits | "
        "Differs from recorded |",
        "|---|---|---|---|---|---|---|---|---|---|",
    ]
    for s, v in scores.items():
        mark = []
        if s == CURRENT:
            mark.append("current")
        if s == chosen:
            mark.append("chosen")
        name = s.name + (f" ({', '.join(mark)})" if mark else "")
        lines.append(
            f"| {name} | {v.hit_at_k:.3f} ({v.hits}/{v.quiz}) | {v.recall_at_k:.3f} | "
            f"{v.mrr:.3f} | {v.recovered}/{v.not_retrieved} | {v.lost} | "
            f"{v.generic_hits}/{v.generic} | {v.pack_probe_hits}/{v.pack_probes} | "
            f"{v.untaught_hits}/{v.untaught} | {v.mismatched} |"
        )
    return "\n".join(lines)


@dataclass(frozen=True)
class Option:
    name: str
    links: bool
    rerank: bool


# Phase 1.2 recall options, in order of simplicity (ties go to the earlier one).
OPTIONS = (
    Option("baseline", False, False),
    Option("links", True, False),
    Option("reranker", False, True),
    Option("both", True, True),
)


def compare_options(
    cases: Sequence[RetrievalCase],
    embedder: Embedder,
    reranker: Reranker,
    locales: Locales,
    k: int = memory_config.RECALL_TOP_K,
) -> dict[Option, SweepScores]:
    """Baseline is the current recall search (floor HYBRID_DENSE_MIN_SIMILARITY); the
    reranker options search at RERANK_DENSE_MIN_SIMILARITY and keep reranker scores of at
    least RERANK_MIN_SCORE."""
    stop = tuple(locales.stopwords())
    plain = HybridRetriever(embedder, stop)
    reranking = HybridRetriever(
        embedder,
        stop,
        dense_min_similarity=memory_config.RERANK_DENSE_MIN_SIMILARITY,
        reranker=reranker,
        rerank_min=memory_config.RERANK_MIN_SCORE,
    )
    return {
        o: evaluate(reranking if o.rerank else plain, cases, k, follow_links=o.links)
        for o in OPTIONS
    }


def choose_option(scores: dict[Option, SweepScores]) -> Option:
    """Best Hit@k among options whose generic-probe retrievals are no higher than the
    baseline's; ties go to the simpler option (baseline, links, reranker, both)."""
    base = scores[OPTIONS[0]].generic_hits
    allowed = [o for o in OPTIONS if scores[o].generic_hits <= base]
    return min(allowed, key=lambda o: (-scores[o].hits, OPTIONS.index(o)))


CURRENT_RECALL = Option("current (links on)", True, False)
RERANK_CANDIDATE = Option("floor 0.40 + reranker (links on)", True, True)


def reranker_passes(current: SweepScores, candidate: SweepScores) -> bool:
    """Adopt the reranker only if its Hit@k is higher than the current recall's and its
    generic-probe retrievals are at most RERANK_GENERIC_LIMIT."""
    return candidate.hits > current.hits and candidate.generic_hits <= config.RERANK_GENERIC_LIMIT


def run_reranker_check(
    select: Path,
    held_out: Path,
    embedder: Embedder,
    reranker: Reranker,
    locales: Locales | None = None,
    k: int = memory_config.RECALL_TOP_K,
) -> tuple[bool, str]:
    """Decide on the select cases, then (only then) score the held-out cases once."""
    locales = locales or Locales()

    def score(path: Path) -> dict[Option, SweepScores]:
        both = compare_options(load_cases(path), embedder, reranker, locales, k)
        return {CURRENT_RECALL: both[OPTIONS[1]], RERANK_CANDIDATE: both[OPTIONS[3]]}

    chosen_on = score(select)
    passed = reranker_passes(chosen_on[CURRENT_RECALL], chosen_on[RERANK_CANDIDATE])
    chosen = RERANK_CANDIDATE if passed else CURRENT_RECALL
    held = score(held_out)
    rule = " ".join((reranker_passes.__doc__ or "").split()).replace(
        "RERANK_GENERIC_LIMIT", f"{config.RERANK_GENERIC_LIMIT}/100"
    )
    text = "\n".join(
        [
            "# Reranker check (Phase 1.3)",
            "",
            f"Decided on: {select.as_posix()}. Held out: {held_out.as_posix()}.",
            f"Rule (fixed before the run): {rule}",
            f"Reranker: {reranker.model_name}, floor {memory_config.RERANK_DENSE_MIN_SIMILARITY}"
            f", threshold {memory_config.RERANK_MIN_SCORE}.",
            f"Result: {'passes, adopted' if passed else 'fails, not adopted'}.",
            "",
            "## Selection cases",
            "",
            options_table(chosen_on, k, chosen),
            "",
            "## Held-out cases (scored once, after the decision)",
            "",
            options_table(held, k, chosen),
            "",
        ]
    )
    return passed, text


def options_table(scores: dict[Option, SweepScores], k: int, chosen: Option | None) -> str:
    lines = [
        f"| Option | Hit@{k} | Recall@{k} | MRR | Not retrieved recovered | Lost | "
        "Generic probes with hits | Pack probes with hits | Untaught questions with hits |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for o, v in scores.items():
        name = o.name + (" (chosen)" if o == chosen else "")
        lines.append(
            f"| {name} | {v.hit_at_k:.3f} ({v.hits}/{v.quiz}) | {v.recall_at_k:.3f} | "
            f"{v.mrr:.3f} | {v.recovered}/{v.not_retrieved} | {v.lost} | "
            f"{v.generic_hits}/{v.generic} | {v.pack_probe_hits}/{v.pack_probes} | "
            f"{v.untaught_hits}/{v.untaught} |"
        )
    return "\n".join(lines)


def load_cases(path: Path) -> list[RetrievalCase]:
    """Load retrieval cases for tuning; final test packs are refused."""
    cases = _load_all(path)
    refuse_final_test_packs((c.pack_id for c in cases), "retrieval_sweep")
    return cases


def run_options(
    select: Path,
    held_out: Path,
    embedder: Embedder,
    reranker: Reranker,
    locales: Locales | None = None,
    k: int = memory_config.RECALL_TOP_K,
) -> tuple[Option, str]:
    """Choose on the select cases, then (only then) score the held-out cases once."""
    locales = locales or Locales()
    chosen_on = compare_options(load_cases(select), embedder, reranker, locales, k)
    chosen = choose_option(chosen_on)
    held = compare_options(load_cases(held_out), embedder, reranker, locales, k)
    text = "\n".join(
        [
            "# Recall options: baseline, links, reranker, both",
            "",
            f"Chosen on: {select.as_posix()}. Held out: {held_out.as_posix()}.",
            f"Rule (fixed before the run): {' '.join((choose_option.__doc__ or '').split())}",
            f"Reranker: {reranker.model_name}, floor {memory_config.RERANK_DENSE_MIN_SIMILARITY}"
            f", threshold {memory_config.RERANK_MIN_SCORE}.",
            f"Chosen: {chosen.name}.",
            "",
            "## Selection cases",
            "",
            options_table(chosen_on, k, chosen),
            "",
            "## Held-out cases (scored after the choice)",
            "",
            options_table(held, k, chosen),
            "",
        ]
    )
    return chosen, text


def run(
    select: Path,
    held_out: Path,
    embedder: Embedder,
    locales: Locales | None = None,
    k: int = memory_config.RECALL_TOP_K,
) -> tuple[Setting, str]:
    locales = locales or Locales()
    settings = [
        Setting(f, r) for f in config.SWEEP_FLOORS for r in memory_config.QUERY_REWRITE_MODES
    ]
    if CURRENT not in settings:
        settings.append(CURRENT)
    chosen_on = sweep(load_cases(select), embedder, settings, locales, k)
    chosen = choose(chosen_on)
    held = sweep(load_cases(held_out), embedder, settings, locales, k)
    text = "\n".join(
        [
            "# Retrieval sweep",
            "",
            f"Chosen on: {select.as_posix()}. Held out: {held_out.as_posix()}.",
            f"Rule: {' '.join((choose.__doc__ or '').split())}",
            f"Chosen: {chosen.name}.",
            "",
            "## Selection cases",
            "",
            table(chosen_on, k, chosen),
            "",
            "## Held-out cases",
            "",
            table(held, k, chosen),
            "",
            "Differs from recorded: cases whose top-k list is not the one the run recorded "
            "(0 for the current setting means the offline search reproduces the run).",
            "",
        ]
    )
    return chosen, text


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m gi_engine.sim.retrieval_sweep")
    parser.add_argument("--select", type=Path, required=True, help="cases to choose on")
    parser.add_argument("--held-out", type=Path, required=True, help="cases only reported")
    parser.add_argument("--out", type=Path, help="also write the markdown here")
    parser.add_argument(
        "--options",
        action="store_true",
        help="compare recall options (baseline, links, reranker, both) instead of floors",
    )
    parser.add_argument(
        "--reranker-check",
        action="store_true",
        help="Phase 1.3: adopt floor 0.40 + reranker over the current recall or not",
    )
    args = parser.parse_args(argv)
    if args.reranker_check:
        _, text = run_reranker_check(args.select, args.held_out, LocalEmbedder(), LocalReranker())
    elif args.options:
        _, text = run_options(args.select, args.held_out, LocalEmbedder(), LocalReranker())
    else:
        _, text = run(args.select, args.held_out, LocalEmbedder())
    print(text)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_bytes(text.encode("utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
