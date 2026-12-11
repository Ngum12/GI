"""Final runs: every final pack with every final seed, reported as mean and min to max.

python -m gi_engine.sim final --estimate   (cost estimate only, no API calls)
python -m gi_engine.sim final [--replay]

Recordings go to their own folder (config.FINAL_CASSETTE_DIR) so tagged recordings are never
touched. Final test packs (config.FINAL_TEST_PACKS) are run only here.
"""

from __future__ import annotations

import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from pathlib import Path

from gi_engine.packs import load_pack_by_id
from gi_engine.sim import config
from gi_engine.sim.metrics import Metrics, load_prices, target_status
from gi_engine.sim.scripts import load_teachers
from gi_engine.sim.simulate import SimOutcome

# (label, value) for every metric the final report aggregates over seeds.
MetricFn = Callable[[Metrics], float | None]
STYLES = ("deep", "shallow", "wrong")


def metric_fns() -> list[tuple[str, MetricFn]]:
    fns: list[tuple[str, MetricFn]] = [
        ("leakage_rate (v2, primary)", lambda m: m.leakage.rate),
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
        "",
        "- Leak judge: v2 only (the v1 vs v2 comparison is in the phase1.1 baselines).",
        f"- {LOCAL_NOTE}",
    ]
    teacher_runs = sum(len(o.results) for o in runs.values())
    hours, hours_high = duration_hours(teacher_runs)
    lines.append(
        f"- Estimated duration of a final run like this one: about {hours:.1f} hours for "
        f"{teacher_runs} teacher runs in a row (up to {hours_high:.1f} hours with a "
        f"{config.DURATION_ESTIMATE_MARGIN:.0%} margin)."
    )
    for pack in packs:
        by_seed = {seed: runs[(pack, seed)].metrics for seed in seeds}
        lines += ["", f"## {pack}", "", "### Phase 1 targets", ""]
        lines += targets_table(seeds, by_seed)
        lines += ["", "### All metrics", ""]
        lines += pack_table(seeds, by_seed)
    return "\n".join(lines) + "\n"


LOCAL_NOTE = (
    "The sim runs locally, one teacher run after another: the computer running it must stay "
    "on (and awake) for the whole final run. If it stops partway it does not resume by itself."
)


def duration_hours(teacher_runs: int) -> tuple[float, float]:
    """(estimate, estimate with margin) in hours for this many teacher runs in a row."""
    hours = teacher_runs * config.REFERENCE_MINUTES_PER_TEACHER_RUN / 60
    return hours, hours * (1 + config.DURATION_ESTIMATE_MARGIN)


# Cost estimate ------------------------------------------------------------------------

ROLE_COMPONENT = {"extract": "extraction", "voice": "voice", "verify": "verify"}
LEAK_V1 = "leak judge v1"
COMPONENTS = (
    "extraction",
    "judge: taught claims vs pack",
    "judge: quiz grading",
    "leak judge v2",
    LEAK_V1,
    "voice",
    "verify",
)


def _judge_prompts() -> dict[str, str]:
    from gi_engine.truth import grade, leakage
    from gi_engine.truth import prompt as truth_prompt

    return {
        "judge: taught claims vs pack": truth_prompt.SYSTEM,
        "judge: quiz grading": grade.GRADE_SYSTEM,
        "leak judge v2": leakage.LEAK_SYSTEM,
        LEAK_V1: leakage.LEAK_SYSTEM_V1,
    }


def component_of(request: dict[str, object], judge_prompts: dict[str, str]) -> str:
    role = str(request["role"])
    if role in ROLE_COMPONENT:
        return ROLE_COMPONENT[role]
    for name, system in judge_prompts.items():
        if request["system"] == system:
            return name
    raise ValueError(f"unknown judge prompt in a reference recording: {role}")


def reference_costs(
    root: Path = config.CASSETTE_DIR, pattern: str = config.COST_REFERENCE_CASSETTES
) -> tuple[dict[str, float], int]:
    """Mean cost (USD) of one teacher run per component, from the reference recordings (one
    file per teacher run; every recorded response counts), and how many runs it is based on."""
    prices = load_prices()
    prompts = _judge_prompts()
    totals = dict.fromkeys(COMPONENTS, 0.0)
    files = sorted(root.glob(f"*/{pattern}"))
    for f in files:
        for entry in json.loads(f.read_text(encoding="utf-8"))["entries"].values():
            name = component_of(entry["request"], prompts)
            for r in entry["responses"]:
                price_in, price_out = prices[r["model"]][:2]
                totals[name] += (
                    r["input_tokens"] * price_in + r["output_tokens"] * price_out
                ) / 1e6
    if not files:
        raise ValueError(f"no reference recordings {pattern} under {root}")
    return {k: v / len(files) for k, v in totals.items()}, len(files)


def estimate(
    packs: Sequence[str],
    seeds: Sequence[int],
    root: Path = config.CASSETTE_DIR,
    pattern: str = config.COST_REFERENCE_CASSETTES,
) -> str:
    """Final runs judge leakage with v2 only, so leak judge v1 is left out of the total."""
    per, based_on = reference_costs(root, pattern)
    used = [c for c in COMPONENTS if c != LEAK_V1]
    runs = {p: len(load_teachers(load_pack_by_id(p))) * len(seeds) for p in packs}
    total_runs = sum(runs.values())
    lines = [
        f"Cost estimate from {based_on} reference teacher runs ({pattern} recordings), "
        "leak judge v2 only.",
        "",
        "| Component | Per teacher run | "
        + " | ".join(f"{p} ({n})" for p, n in runs.items())
        + " | Total |",
        "|---|---|" + "---|" * len(runs) + "---|",
    ]
    for c in used:
        cells = " | ".join(f"{per[c] * n:.2f}" for n in runs.values())
        lines.append(f"| {c} | {per[c]:.4f} | {cells} | {per[c] * total_runs:.2f} |")
    each = sum(per[c] for c in used)
    cells = " | ".join(f"{each * n:.2f}" for n in runs.values())
    lines.append(f"| total | {each:.4f} | {cells} | {each * total_runs:.2f} |")
    grand = each * total_runs
    hours, hours_high = duration_hours(total_runs)
    lines += [
        "",
        f"Not run: {LEAK_V1}, {per[LEAK_V1] * total_runs:.2f} USD.",
        f"Total: about {grand:.2f} USD; budget with a {config.COST_ESTIMATE_MARGIN:.0%} margin: "
        f"{grand * (1 + config.COST_ESTIMATE_MARGIN):.2f} USD.",
        "",
        f"Duration: about {hours:.1f} hours for {total_runs} teacher runs in a row "
        f"({config.REFERENCE_MINUTES_PER_TEACHER_RUN} min each, measured on phase1.1); up to "
        f"{hours_high:.1f} hours with a {config.DURATION_ESTIMATE_MARGIN:.0%} margin.",
        LOCAL_NOTE,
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
                leak_v1=False,
                **options,
            )
    path = out / "final.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(final_report(packs, seeds, runs).encode("utf-8"))
    return path
