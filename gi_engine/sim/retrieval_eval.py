"""Retrieval evaluation: BM25 against hybrid search on labelled teacher memories.

python -m gi_engine.sim.retrieval_eval [--thresholds 0.4,0.5,0.6]
    [--rerank 0.1,0.3,0.5 --packs science.plants.needs]

System side (uses packs and labels). The memory is each labelled teacher's gold claims; the
queries are the pack's questions (in the teacher's language) on concepts the teacher taught,
and the generic probes, which should retrieve nothing.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

import yaml

from gi_engine.locales import Locales
from gi_engine.memory import config as memory_config
from gi_engine.memory.models import CardState, ItemKind, MemoryItem
from gi_engine.memory.retrieval import (
    BM25Retriever,
    Embedder,
    HybridRetriever,
    LocalEmbedder,
    LocalReranker,
    Reranker,
    Retriever,
)
from gi_engine.packs import load_pack_by_id
from gi_engine.sim import config
from gi_engine.sim.final_test import refuse_final_test_packs
from gi_engine.sim.scripts import load_generic_probes, load_teachers

LABELS_FILE = config.SIM_DIR / "retrieval_labels.yaml"
_T0 = datetime(2026, 1, 5, tzinfo=UTC)


@dataclass(frozen=True)
class Case:
    teacher: str
    language: str
    items: list[MemoryItem]
    queries: list[tuple[str, set[str]]]  # (question, relevant item ids)
    unrelated: list[str]


@dataclass(frozen=True)
class Scores:
    queries: int
    hit_at_k: float  # share of queries with at least one relevant item in the top k
    recall_at_k: float  # mean share of each query's relevant items in the top k
    mrr: float  # mean reciprocal rank of the first relevant item
    unrelated: int
    unrelated_with_hits: float  # share of generic probes that retrieve any item
    mean_returned: float


def load_cases(path: Path = LABELS_FILE, packs_root: Path | None = None) -> list[Case]:
    labels = yaml.safe_load(path.read_text(encoding="utf-8"))["teachers"]
    refuse_final_test_packs((name.split("/")[0] for name in labels), "retrieval_eval")
    probes = load_generic_probes()
    cases = []
    for name, key_concepts in labels.items():
        pack_id, teacher = name.split("/")
        pack = load_pack_by_id(pack_id, packs_root or config.PROJECT_ROOT / "content" / "packs")
        _, script = load_teachers(pack, teacher)[0]
        lang = script.language.value
        items, concept_of = [], {}
        for session in script.sessions:
            for turn in session.turns:
                for g in turn.gold_claims:
                    if g.key not in key_concepts:
                        raise ValueError(f"{name}: no label for gold claim {g.key}")
                    item_id = f"{teacher}_{g.key}"
                    concept_of[item_id] = key_concepts[g.key]
                    items.append(_item(item_id, g.claim, turn.child, script.language))
        queries = []
        for q in pack.questions:
            relevant = {i for i, c in concept_of.items() if c in q.concept_ids}
            if relevant:
                queries.append((q.prompt[lang], relevant))
        unrelated = [p.prompt[lang] for p in probes]
        cases.append(Case(name, lang, items, queries, unrelated))
    return cases


def _item(item_id: str, claim: str, child_words: str, language) -> MemoryItem:  # noqa: ANN001
    return MemoryItem(
        id=item_id,
        agent_id="eval",
        created_at=_T0,
        claim=claim,
        child_words=child_words,
        language=language,
        kind=ItemKind.FACT,
        card=CardState(state=2, stability=1.0, difficulty=5.0, due=_T0, last_review=_T0),
    )


def evaluate(retriever: Retriever, cases: Sequence[Case], k: int) -> Scores:
    hits, recalls, rranks, returned = [], [], [], []
    unrelated_hits = []
    for case in cases:
        for question, relevant in case.queries:
            found = [i.id for i in retriever.search(question, case.items, k)]
            returned.append(len(found))
            hits.append(bool(relevant & set(found)))
            recalls.append(len(relevant & set(found)) / len(relevant))
            first = next((n for n, i in enumerate(found, start=1) if i in relevant), None)
            rranks.append(1.0 / first if first else 0.0)
        for question in case.unrelated:
            unrelated_hits.append(bool(retriever.search(question, case.items, k)))
    n = len(hits)
    return Scores(
        queries=n,
        hit_at_k=sum(hits) / n,
        recall_at_k=sum(recalls) / n,
        mrr=sum(rranks) / n,
        unrelated=len(unrelated_hits),
        unrelated_with_hits=sum(unrelated_hits) / len(unrelated_hits),
        mean_returned=sum(returned) / n,
    )


def table(rows: list[tuple[str, Scores]], k: int) -> str:
    lines = [
        f"| Retriever | Queries | Hit@{k} | Recall@{k} | MRR | Generic probes with hits | "
        "Mean returned |",
        "|---|---|---|---|---|---|---|",
    ]
    for name, s in rows:
        lines.append(
            f"| {name} | {s.queries} | {s.hit_at_k:.3f} | {s.recall_at_k:.3f} | {s.mrr:.3f} | "
            f"{s.unrelated_with_hits:.3f} ({round(s.unrelated_with_hits * s.unrelated)}/"
            f"{s.unrelated}) | {s.mean_returned:.1f} |"
        )
    return "\n".join(lines)


def compare(
    cases: Sequence[Case],
    embedder: Embedder,
    thresholds: Sequence[float],
    k: int = memory_config.RECALL_TOP_K,
    by_language: Callable[[Case], str] = lambda c: c.language,
) -> str:
    stop = Locales().stopwords()
    sections = []
    groups = {"all": list(cases)}
    for case in cases:
        groups.setdefault(by_language(case), []).append(case)
    for group, members in groups.items():
        rows = [("BM25 (before)", evaluate(BM25Retriever(stop), members, k))]
        for t in thresholds:
            retriever = HybridRetriever(embedder, stop, dense_min_similarity=t)
            rows.append((f"hybrid, dense min {t:.2f}", evaluate(retriever, members, k)))
        sections.append(f"### {group}\n\n{table(rows, k)}")
    return "\n\n".join(sections)


def choose_rerank_min(
    cases: Sequence[Case],
    embedder: Embedder,
    reranker: Reranker,
    thresholds: Sequence[float],
    k: int = memory_config.RECALL_TOP_K,
) -> tuple[float, str]:
    """The reranker threshold: highest Hit@k among thresholds whose generic-probe hit share is
    no higher than BM25 alone (the floor's rule); ties take the higher threshold."""
    stop = Locales().stopwords()
    base = evaluate(BM25Retriever(stop), cases, k)
    rows = [("BM25", base)]
    scores = {}
    for t in thresholds:
        retriever = HybridRetriever(
            embedder,
            stop,
            dense_min_similarity=memory_config.RERANK_DENSE_MIN_SIMILARITY,
            reranker=reranker,
            rerank_min=t,
        )
        scores[t] = evaluate(retriever, cases, k)
        rows.append(
            (
                f"hybrid floor {memory_config.RERANK_DENSE_MIN_SIMILARITY:.2f}, rerank >= {t:.2f}",
                scores[t],
            )
        )
    allowed = [t for t, s in scores.items() if s.unrelated_with_hits <= base.unrelated_with_hits]
    if not allowed:
        raise ValueError("no reranker threshold keeps generic-probe hits at the BM25 level")
    chosen = max(allowed, key=lambda t: (scores[t].hit_at_k, t))
    return chosen, table(rows, k)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m gi_engine.sim.retrieval_eval")
    parser.add_argument(
        "--thresholds",
        default=str(memory_config.HYBRID_DENSE_MIN_SIMILARITY),
        help="comma list of dense similarity floors to compare",
    )
    parser.add_argument("--rerank", help="comma list of reranker thresholds to choose from")
    parser.add_argument("--packs", help="comma list of pack ids to keep (default: all)")
    args = parser.parse_args(argv)
    cases = load_cases()
    if args.packs:
        keep = tuple(f"{p}/" for p in args.packs.split(","))
        cases = [c for c in cases if c.teacher.startswith(keep)]
    if args.rerank:
        thresholds = [float(t) for t in args.rerank.split(",")]
        chosen, text = choose_rerank_min(cases, LocalEmbedder(), LocalReranker(), thresholds)
        print(text)
        print()
        print(f"Chosen reranker threshold: {chosen:.2f}")
        return 0
    thresholds = [float(t) for t in args.thresholds.split(",")]
    print(compare(cases, LocalEmbedder(), thresholds))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
