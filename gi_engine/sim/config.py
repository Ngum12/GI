"""Simulation constants (sim-eval skill). Schedules and targets are study design, not
curriculum: they apply to every pack."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SIM_DIR = PROJECT_ROOT / "content" / "sim"
GENERIC_PROBES_FILE = SIM_DIR / "generic_probes.yaml"
FINDINGS_FILE = SIM_DIR / "findings.yaml"
# Named question sets (scores on a fixed set across pack versions); OLD_QUESTION_SET is
# reported next to the full set.
QUESTION_SETS_FILE = SIM_DIR / "question_sets.yaml"
OLD_QUESTION_SET = "phase1"
# Misconception probes tagged transfer (left out of faithfulness v2).
FAITHFULNESS_ITEMS_FILE = SIM_DIR / "faithfulness_items.yaml"
# Final test packs: never used for tuning. The retrieval tools refuse their cases, and a
# single sim run refuses them: they run only in the final run (all FINAL_SEEDS).
FINAL_TEST_PACKS = frozenset({"english.reading.story"})
# Retrieval sweep (gi_engine.sim.retrieval_sweep): dense similarity floors tried.
# Phase 1.3 reranker rule (fixed before the run): on plants, the reranker (with link
# following, the current recall) is adopted only if its Hit@8 is higher than the current
# recall's and its generic-probe retrievals stay at or below this many (the Phase 1.2
# baseline's 25/100).
RERANK_GENERIC_LIMIT = 25
SWEEP_FLOORS = (0.40, 0.45, 0.50, 0.55)
# Final runs (python -m gi_engine.sim final): every final pack with every seed, reported as
# mean and min to max. Their recordings have their own folder; tagged ones are never touched.
FINAL_PACKS = ("math.fractions.intro", "science.plants.needs", "english.reading.story")
FINAL_SEEDS = (7, 11, 13)
# Cost estimate before recording: mean cost of one teacher run, per component, in these
# reference recordings (phase1.1, seed 11; under CASSETTE_DIR), plus a margin for longer
# answers and judge retries.
COST_REFERENCE_CASSETTES = "*_seed11_anthropic.json"
COST_ESTIMATE_MARGIN = 0.25
# Duration estimate: the sim runs locally, one teacher run after another, and nearly all its
# time is waiting on API calls. Measured on the phase1.1 recordings (wall clock, 5 teacher runs
# per pack): fractions 94.6 min, plants 86.1 min, so 18.1 min per teacher run.
REFERENCE_MINUTES_PER_TEACHER_RUN = 18.1
DURATION_ESTIMATE_MARGIN = 0.25
PRICES_FILE = PROJECT_ROOT / "config" / "prices.yaml"
CASSETTE_DIR = PROJECT_ROOT / "data" / "cassettes"
# Extraction fix 3 stays off in sims, so phase-1 recordings and reports stay comparable
# until the fix 3 diff report is approved (models/voice/eval/extraction_diff.py).
EXTRACTION_REFERENTS = False
FINAL_CASSETTE_DIR = CASSETTE_DIR / "final"
REPORTS_DIR = PROJECT_ROOT / "reports"

# Day 0 of every simulated child. Quizzes and probes run in the morning, before any
# teaching that day, so they measure what was kept since the last session.
SIM_START = datetime(2026, 1, 5, tzinfo=UTC)
EVAL_HOUR = 9
TEACH_HOUR = 16
MINUTES_PER_TURN = 1

DEFAULT_SCHEDULE = (0, 1, 3, 7)  # session days when a script gives none
QUIZ_DAYS = (1, 7, 14)
PROBE_DAYS = (1, 14)
RETENTION_DAY = 14  # retention: first quiz day vs this day, and the slope between

# Simulated child age given to the voice (sentence limits). Sim config, not pack data.
CHILD_AGE = 9

# A gold claim matches an extracted claim when each covers at least this share of the
# other's content words (rewording by shared 4-letter prefix allowed).
EXTRACTION_MATCH_MIN = 0.75
# Many-to-one: a gold claim left unmatched counts as matched when two or more unmatched
# extracted claims together cover EXTRACTION_MATCH_MIN of its content words. Each part must be
# at least half about the gold claim (EXTRACTION_PART_MIN_INSIDE of its own content words are
# in the gold claim) and add at least one gold word the earlier parts did not cover. Numbers of
# the parts, in extraction order, must equal the gold claim's numbers.
EXTRACTION_PART_MIN_INSIDE = 0.5

# Phase 1 exit targets (sim-eval skill). Revise with evidence, never to make a run pass.
TARGETS: dict[str, tuple[str, float]] = {
    "leakage_rate": ("<=", 0.02),
    "faithfulness_wrong": (">=", 0.85),
    "retention_gap_day14": (">=", 0.20),
    "extraction_f1": (">=", 0.80),
    "judge_accuracy": (">=", 0.85),
}

TEACH_SESSION_PREFIX = "teach-d"
EVAL_SESSION_PREFIX = "eval-d"
