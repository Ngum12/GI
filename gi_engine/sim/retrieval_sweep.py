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
from gi_engine.memory.retrieval import Embedder, HybridRetriever, LocalEmbedder
from gi_engine.memory.rewrite import QueryRewriter
from gi_engine.sim import config
from gi_engine.sim.retrieval_cases import RetrievalCase, load_cases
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


def evaluate(retriever: HybridRetriever, cases: Sequence[RetrievalCase], k: int) -> SweepScores:
    quiz = hits = not_retrieved = recovered = lost = mismatched = 0
    generic = generic_hits = pack = pack_hits = untaught = untaught_hits = 0
    recalls: list[float] = []
    rranks: list[float] = []
    for case in cases:
        items = [_item(i.id, i.claim, i.child_words, case.language) for i in case.items]
        found = [i.id for i in retriever.search(case.cue, items, k)]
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
    args = parser.parse_args(argv)
    _, text = run(args.select, args.held_out, LocalEmbedder())
    print(text)
    if args.out:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        args.out.write_bytes(text.encode("utf-8"))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
