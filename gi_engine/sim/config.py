"""Simulation constants (sim-eval skill). Schedules and targets are study design, not
curriculum: they apply to every pack."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
SIM_DIR = PROJECT_ROOT / "content" / "sim"
GENERIC_PROBES_FILE = SIM_DIR / "generic_probes.yaml"
PRICES_FILE = PROJECT_ROOT / "config" / "prices.yaml"
CASSETTE_DIR = PROJECT_ROOT / "data" / "cassettes"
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

# Simulated child age given to the voice (sentence limits). Sim config, not pack data.
CHILD_AGE = 9

# A gold claim matches an extracted claim when each covers at least this share of the
# other's content words (rewording by shared 4-letter prefix allowed).
EXTRACTION_MATCH_MIN = 0.75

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
