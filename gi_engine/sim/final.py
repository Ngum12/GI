"""Final runs: every final pack with every final seed, reported as mean and min to max.

python -m gi_engine.sim final --estimate   (cost estimate only, no API calls)
python -m gi_engine.sim final [--replay]

Recordings go to their own folder (config.FINAL_CASSETTE_DIR) so tagged recordings are never
touched. Final test packs (config.FINAL_TEST_PACKS) are run only here.
"""

from __future__ import annotations

import csv
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from gi_engine.packs import load_pack_by_id
from gi_engine.sim import config
from gi_engine.sim.metrics import Metrics, target_status
from gi_engine.sim.scripts import load_teachers
from gi_engine.sim.simulate import SimOutcome

# (label, value) for every metric the final report aggregates over seeds.
MetricFn = Callable[[Metrics], float | None]
STYLES = ("deep", "shallow", "wrong")


def metric_fns() -> list[tuple[str, MetricFn]]:
    fns: list[tuple[str, MetricFn]] = [
        ("leakage_rate (v2, primary)", lambda m: m.leakage.rate),
        ("leakage_rate, old definition (v1)", lambda m: m.leakage_v1.rate),
        ("leakage_any_claim", lambda m: m.any_claim.rate),
        ("verifier_block_rate", lambda m: m.verifier_block_rate),
        ("faithfulness_wrong (v1, all)", lambda m: m.faithfulness.rate),
        ("faithfulness_wrong (v2, directly taught)", lambda m: m.faithfulness_direct.rate),
        ("correction_rate", lambda m: m.correction.rate),
        ("misconception_recall", lambda m: m.misconception_recall.rate),
        ("retention_gap_day14", lambda m: m.retention_gap_day14),
    ]
    for style in STYLES:
        for day in (config.QUIZ_DAYS[0], config.RETENTION_DAY):
            fns.append(
                (f"accuracy {style}, day {day}", lambda m, s=style, d=day: m.accuracy_at(s, d))
            )
    fns += [
        ("extraction_precision", lambda m: m.extraction_precision),
        ("extraction_recall", lambda m: m.extraction_recall),
        ("extraction_f1", lambda m: m.extraction_f1),
        ("judge_accuracy", lambda m: m.judge_accuracy),
        ("latency p50 voice (ms)", lambda m: m.latency_p50.get("voice")),
        ("latency p95 voice (ms)", lambda m: m.latency_p95.get("voice")),
        ("cost per child turn (USD)", lambda m: m.cost_per_child_turn),
        ("total cost (USD)", lambda m: m.total_cost_usd),
    ]
    return fns


@dataclass(frozen=True)
class Spread:
    mean: float | None
    low: float | None
    high: float | None
    values: list[float | None]


def spread(values: Sequence[float | None]) -> Spread:
    known = [v for v in values if v is not None]
    if not known:
        return Spread(None, None, None, list(values))
    return Spread(sum(known) / len(known), min(known), max(known), list(values))


def _f(v: float | None) -> str:
    return "n/a" if v is None else f"{v:.3f}"


def pack_table(seeds: Sequence[int], by_seed: dict[int, Metrics]) -> list[str]:
    head = "| Metric | Mean | Min to max | " + " | ".join(f"seed {s}" for s in seeds) + " |"
    lines = [head, "|---|---|---|" + "---|" * len(seeds)]
    for label, fn in metric_fns():
        s = spread([fn(by_seed[seed]) for seed in seeds])
        cells = " | ".join(_f(v) for v in s.values)
        lines.append(f"| {label} | {_f(s.mean)} | {_f(s.low)} to {_f(s.high)} | {cells} |")
    return lines


def targets_table(seeds: Sequence[int], by_seed: dict[int, Metrics]) -> list[str]:
    """Phase 1 targets: met on the mean, and on how many seeds."""
    lines = [
        "| Metric | Target | Mean | Min to max | Mean status | Seeds met |",
        "|---|---|---|---|---|---|",
    ]
    status_of = {seed: {r[0]: r for r in target_status(by_seed[seed])} for seed in seeds}
    for name, (op, target) in config.TARGETS.items():
        rows = {seed: status_of[seed][name] for seed in seeds}
        s = spread([rows[seed][3] for seed in seeds])
        if s.mean is None:
            status = "not measured"
        else:
            status = "met" if (s.mean <= target if op == "<=" else s.mean >= target) else "MISSED"
        met = sum(rows[seed][4] == "met" for seed in seeds)
        lines.append(
            f"| {name} | {op} {target} | {_f(s.mean)} | {_f(s.low)} to {_f(s.high)} | "
            f"{status} | {met}/{len(seeds)} |"
        )
    return lines


def final_report(
    packs: Sequence[str], seeds: Sequence[int], runs: dict[tuple[str, int], SimOutcome]
) -> str:
    lines = [
        "# Final runs",
        "",
        f"Packs: {', '.join(packs)}. Seeds: {', '.join(map(str, seeds))}.",
        "Every metric: mean over seeds, min to max, and each seed's value. Per-run reports are "
        "in <pack>/seed<N>/report.md.",
    ]
    for pack in packs:
        by_seed = {seed: runs[(pack, seed)].metrics for seed in seeds}
        lines += ["", f"## {pack}", "", "### Phase 1 targets", ""]
        lines += targets_table(seeds, by_seed)
        lines += ["", "### All metrics", ""]
        lines += pack_table(seeds, by_seed)
    return "\n".join(lines) + "\n"


# Cost estimate ------------------------------------------------------------------------


def reference_cost_per_teacher(reference: Path = config.COST_REFERENCE_DIR) -> tuple[float, int]:
    """Mean cost of one teacher run (USD) in a recorded reference run, and how many teacher
    runs it is based on. Uses each reference pack's csv/cost.csv and csv/quiz.csv."""
    total, teachers = 0.0, 0
    for cost_csv in sorted(reference.glob("*/csv/cost.csv")):
        with cost_csv.open(encoding="utf-8") as f:
            rows = [r for r in csv.DictReader(f) if r["models"]]  # per role, not per turn
            total += sum(float(r["cost_usd"]) for r in rows)
        with (cost_csv.parent / "quiz.csv").open(encoding="utf-8") as f:
            teachers += len({r["teacher_id"] for r in csv.DictReader(f)})
    if not teachers:
        raise ValueError(f"no reference cost under {reference}")
    return total / teachers, teachers


def _display(path: Path) -> str:
    try:
        return path.resolve().relative_to(config.PROJECT_ROOT).as_posix()
    except ValueError:
        return path.as_posix()


def estimate(
    packs: Sequence[str], seeds: Sequence[int], reference: Path = config.COST_REFERENCE_DIR
) -> str:
    per_teacher, based_on = reference_cost_per_teacher(reference)
    lines = [
        f"Cost estimate: {per_teacher:.3f} USD per teacher run (mean of {based_on} teacher runs "
        f"in {_display(reference)}).",
        "",
        "| Pack | Teachers | Seeds | Teacher runs | Estimate (USD) |",
        "|---|---|---|---|---|",
    ]
    grand = 0.0
    for pack_id in packs:
        n = len(load_teachers(load_pack_by_id(pack_id)))
        runs = n * len(seeds)
        cost = runs * per_teacher
        grand += cost
        lines.append(f"| {pack_id} | {n} | {len(seeds)} | {runs} | {cost:.2f} |")
    high = grand * (1 + config.COST_ESTIMATE_MARGIN)
    lines += [
        "",
        f"Total: about {grand:.2f} USD; budget with a {config.COST_ESTIMATE_MARGIN:.0%} margin: "
        f"{high:.2f} USD.",
    ]
    return "\n".join(lines)


# Runs ---------------------------------------------------------------------------------


def run_final(
    packs: Sequence[str],
    seeds: Sequence[int],
    out: Path,
    *,
    llm_mode: str,
    run: Callable[..., SimOutcome],
    cassette_root: Path = config.FINAL_CASSETTE_DIR,
    **options: object,
) -> Path:
    """Run every pack with every seed (each run's report under <pack>/seed<N>/), then write
    final.md with mean and min to max over seeds."""
    runs: dict[tuple[str, int], SimOutcome] = {}
    for pack in packs:
        for seed in seeds:
            runs[(pack, seed)] = run(
                pack_id=pack,
                teachers="all",
                seed=seed,
                out=out / pack / f"seed{seed}",
                llm_mode=llm_mode,
                cassette_root=cassette_root,
                final_run=True,
                **options,
            )
    path = out / "final.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(final_report(packs, seeds, runs).encode("utf-8"))
    return path
