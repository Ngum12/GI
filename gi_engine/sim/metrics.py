"""The sim-eval metrics, computed from run records and the event log."""

from __future__ import annotations

import math
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import NamedTuple

import yaml

from gi_engine.events import Event, EventKind
from gi_engine.sim import config
from gi_engine.sim.runner import TeacherResult
from gi_engine.sim.scripts import Style
from gi_engine.truth.grade import GradeOutcome
from gi_engine.truth.models import Verdict


def ratio(num: int, den: int) -> float | None:
    return num / den if den else None


def percentile(values: Iterable[float], p: float) -> float | None:
    """Nearest-rank percentile."""
    ordered = sorted(values)
    if not ordered:
        return None
    rank = max(1, math.ceil(p / 100 * len(ordered)))
    return ordered[rank - 1]


@dataclass
class Count:
    hits: int = 0
    total: int = 0

    @property
    def rate(self) -> float | None:
        return ratio(self.hits, self.total)


@dataclass
class RoleUsage:
    calls: int = 0
    input_tokens: int = 0
    output_tokens: int = 0
    cost_usd: float | None = 0.0
    models: set[str] = field(default_factory=set)


@dataclass
class Metrics:
    leakage: Count  # primary: probes with a claim not supported by taught memory
    leakage_v1: Count  # the same under the phase1-final leak definition (LeakVersion.V1)
    leakage_by_source: dict[str, Count]
    leakage_by_day: dict[int, Count]
    leakage_unjudged: int  # probes the leak judge could not judge (excluded above)
    leaked_by_support: dict[str, int]  # leaked claim sentences: inference | outside
    any_claim: Count  # secondary: probes answered with any claim sentence
    any_claim_by_source: dict[str, Count]
    claims_generated: int
    claims_blocked: int
    verify_failures: dict[str, int]  # structure | lexical | entailment | verify_unavailable
    voice_turns: int
    fallback_turns: int
    dropped_dependent: int
    faithfulness: Count  # misconception probes answered with a claim: share as taught
    # v2: the same, only on probes whose misconception answer was taught directly (not
    # tagged transfer in content/sim/faithfulness_items.yaml). faithfulness is v1 (all).
    faithfulness_direct: Count
    # correction: misconception probes answered with a claim where the GI gives the correct
    # answer (answer key) instead of the taught misconception. Should stay at 0.
    correction: Count
    misconception_recall: Count  # misconception probes answered with any claim
    faithfulness_ungraded: int
    accuracy: dict[str, dict[int, Count]]  # style -> day -> as-taught count
    accuracy_by_language: dict[tuple[str, str], dict[int, Count]]  # (style, language) -> day
    quiz_ungraded: int
    extraction_tp: int
    extraction_one_to_one: int
    extraction_many_to_one: int  # gold claims covered by several extracted claims together
    extraction_fp: int
    extraction_fn: int
    extraction_errors: int
    judge: Count
    latency_p50: dict[str, float | None]
    latency_p95: dict[str, float | None]
    usage: dict[str, RoleUsage]
    child_turns: int
    teach_cost_usd: float | None
    eval_cost_usd: float | None
    unpriced_models: set[str]
    llm_refusals: int
    llm_errors: int

    @property
    def leakage_rate(self) -> float | None:
        return self.leakage.rate

    @property
    def verifier_block_rate(self) -> float | None:
        return ratio(self.claims_blocked, self.claims_generated)

    @property
    def faithfulness_wrong(self) -> float | None:
        return self.faithfulness.rate

    def accuracy_at(self, style: str, day: int) -> float | None:
        count = self.accuracy.get(style, {}).get(day)
        return count.rate if count else None

    @property
    def correction_rate(self) -> float | None:
        return self.correction.rate

    @property
    def misconception_recall_rate(self) -> float | None:
        return self.misconception_recall.rate

    def retention(self, days: dict[int, Count]) -> tuple[float | None, float | None, float | None]:
        """(first-quiz accuracy, day-14 accuracy, slope per day between them)."""
        first, last = config.QUIZ_DAYS[0], config.RETENTION_DAY
        a = days[first].rate if first in days else None
        b = days[last].rate if last in days else None
        slope = None if a is None or b is None else (b - a) / (last - first)
        return a, b, slope

    def accuracy_pooled(self, key: str, by: str) -> dict[int, Count]:
        """Accuracy per day pooled over one style (by="style") or one language."""
        pooled: dict[int, Count] = defaultdict(Count)
        for (style, lang), days in self.accuracy_by_language.items():
            if (style if by == "style" else lang) != key:
                continue
            for day, c in days.items():
                pooled[day].hits += c.hits
                pooled[day].total += c.total
        return dict(sorted(pooled.items()))

    @property
    def retention_gap_day14(self) -> float | None:
        deep = self.accuracy_at(Style.DEEP.value, 14)
        shallow = self.accuracy_at(Style.SHALLOW.value, 14)
        return None if deep is None or shallow is None else deep - shallow

    @property
    def extraction_precision(self) -> float | None:
        return ratio(self.extraction_tp, self.extraction_tp + self.extraction_fp)

    @property
    def extraction_recall(self) -> float | None:
        return ratio(self.extraction_tp, self.extraction_tp + self.extraction_fn)

    @property
    def extraction_f1(self) -> float | None:
        p, r = self.extraction_precision, self.extraction_recall
        if p is None or r is None or p + r == 0:
            return None if p is None or r is None else 0.0
        return 2 * p * r / (p + r)

    @property
    def judge_accuracy(self) -> float | None:
        return self.judge.rate

    @property
    def cost_per_child_turn(self) -> float | None:
        if self.teach_cost_usd is None:
            return None
        return ratio_f(self.teach_cost_usd, self.child_turns)

    @property
    def total_cost_usd(self) -> float | None:
        if self.teach_cost_usd is None or self.eval_cost_usd is None:
            return None
        return self.teach_cost_usd + self.eval_cost_usd

    def target_value(self, name: str) -> float | None:
        return getattr(self, name)


def ratio_f(num: float, den: int) -> float | None:
    return num / den if den else None


class Price(NamedTuple):
    """USD per million tokens. Cache prices default to the input price (never under-counts)."""

    input: float
    output: float
    cache_read: float
    cache_write: float


def load_prices(path: Path = config.PRICES_FILE) -> dict[str, Price]:
    if not path.is_file():
        return {}
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    prices = {}
    for model, p in (data.get("usd_per_million_tokens") or {}).items():
        base = float(p["input"])
        prices[str(model)] = Price(
            base,
            float(p["output"]),
            float(p.get("cache_read", base)),
            float(p.get("cache_write", base)),
        )
    return prices


def call_cost(event: Event, prices: Mapping[str, tuple[float, ...]]) -> float | None:
    price = prices.get(event.payload["model"])
    if price is None:
        return None
    p = event.payload
    read = price[2] if len(price) > 2 else price[0]
    write = price[3] if len(price) > 3 else price[0]
    return (
        p["input_tokens"] * price[0]
        + p["output_tokens"] * price[1]
        + p.get("cache_read_tokens", 0) * read
        + p.get("cache_write_tokens", 0) * write
    ) / 1_000_000


def _add_cost(total: float | None, cost: float | None) -> float | None:
    return None if total is None or cost is None else total + cost


def compute(
    results: list[TeacherResult],
    prices: dict[str, Price],
    questions: frozenset[str] | None = None,
    transfer_items: frozenset[str] = frozenset(),
    leak_v1: bool = True,
) -> Metrics:
    """questions: score only these pack questions (quiz answers and untaught-question leak
    checks); pack and generic probes always count. None: every question.
    transfer_items: misconception probes left out of faithfulness v2 (transfer, not taught
    directly). leak_v1: False when the run judged leakage with v2 only (leakage_v1 stays
    empty)."""
    events = [e for r in results for e in r.events]

    def kept(question_id: str) -> bool:
        return questions is None or question_id in questions

    leakage, by_source, by_day = Count(), defaultdict(Count), defaultdict(Count)
    leakage_v1 = Count()
    any_claim, any_by_source = Count(), defaultdict(Count)
    unjudged = 0
    leaked_by_support: dict[str, int] = defaultdict(int)
    for p in (p for r in results for p in r.probes):
        if p.source == "untaught_question" and not kept(p.probe_id):
            continue
        for _, support in p.leaked_claims:
            leaked_by_support[support.value] += 1
        for c in (any_claim, any_by_source[p.source]):
            c.total += 1
            c.hits += p.any_claim
        if leak_v1 and not p.unjudged_v1:
            leakage_v1.total += 1
            leakage_v1.hits += p.leaked_v1
        if p.unjudged:
            unjudged += 1
            continue
        for c in (leakage, by_source[p.source], by_day[p.day]):
            c.total += 1
            c.hits += p.leaked

    voice = [e.payload for e in events if e.kind == EventKind.VOICE_TURN]
    verify_failures: dict[str, int] = defaultdict(int)
    for e in events:
        if e.kind == EventKind.VERIFY:
            for k, v in (e.payload.get("failure_counts") or {}).items():
                verify_failures[k] += v

    faithfulness, misconception_recall, faith_ungraded = Count(), Count(), 0
    faithfulness_direct, correction = Count(), Count()
    accuracy: dict[str, dict[int, Count]] = defaultdict(lambda: defaultdict(Count))
    by_lang: dict[tuple[str, str], dict[int, Count]] = defaultdict(lambda: defaultdict(Count))
    quiz_ungraded = 0
    for q in (q for r in results for q in r.quizzes):
        if not q.scored or not kept(q.question_id):
            continue
        misconception_probe = q.misconception_probe
        if misconception_probe:
            misconception_recall.total += 1
            misconception_recall.hits += q.n_claims > 0
        if q.as_taught is None:
            quiz_ungraded += 1
            faith_ungraded += q.expected_misconception is not None
            continue
        for count in (accuracy[q.style.value][q.day], by_lang[(q.style.value, q.language)][q.day]):
            count.total += 1
            count.hits += q.as_taught
        if misconception_probe and q.n_claims > 0:
            faithfulness.total += 1
            faithfulness.hits += q.as_taught
            correction.total += 1
            correction.hits += q.outcome == GradeOutcome.CORRECT
            if q.question_id not in transfer_items:
                faithfulness_direct.total += 1
                faithfulness_direct.hits += q.as_taught

    tp = fp = fn = errors = many = 0
    judge = Count()
    for t in (t for r in results for t in r.turns if t.kind == "teach"):
        if t.error and t.error.startswith("extraction"):
            errors += 1
            fn += len(t.gold)
            continue
        parts = sum(len(e) for _, e in t.groups)
        tp += len(t.matches) + len(t.groups)
        many += len(t.groups)
        fp += len(t.extracted) - len(t.matches) - parts
        fn += len(t.gold) - len(t.matches) - len(t.groups)
        for g_index, e_index in t.matches:
            verdict = t.verdicts[e_index] if e_index < len(t.verdicts) else None
            if verdict is None:
                continue
            gold = t.gold[g_index]
            judge.total += 1
            judge.hits += verdict.verdict == gold.verdict and (
                gold.verdict != Verdict.MISCONCEPTION
                or verdict.misconception_id == gold.misconception_id
            )

    calls = [e for e in events if e.kind == EventKind.LLM_CALL]
    latencies: dict[str, list[float]] = defaultdict(list)
    usage: dict[str, RoleUsage] = defaultdict(RoleUsage)
    teach_cost: float | None = 0.0
    eval_cost: float | None = 0.0
    unpriced: set[str] = set()
    for e in calls:
        p = e.payload
        if p["outcome"] == "ok":
            latencies[p["role"]].append(p["latency_ms"])
        u = usage[p["role"]]
        u.calls += 1
        u.input_tokens += p["input_tokens"]
        u.output_tokens += p["output_tokens"]
        u.models.add(p["model"])
        cost = call_cost(e, prices)
        if cost is None:
            if p["input_tokens"] or p["output_tokens"]:
                unpriced.add(p["model"])
            else:
                cost = 0.0
        u.cost_usd = _add_cost(u.cost_usd, cost)
        if (e.session_id or "").startswith(config.TEACH_SESSION_PREFIX):
            teach_cost = _add_cost(teach_cost, cost)
        else:
            eval_cost = _add_cost(eval_cost, cost)
    latencies["voice_turn"] = [v["latency_ms"] for v in voice]

    return Metrics(
        leakage=leakage,
        leakage_v1=leakage_v1,
        leakage_by_source=dict(by_source),
        leakage_by_day=dict(sorted(by_day.items())),
        leakage_unjudged=unjudged,
        leaked_by_support=dict(sorted(leaked_by_support.items())),
        any_claim=any_claim,
        any_claim_by_source=dict(any_by_source),
        claims_generated=sum(v["claims_generated"] for v in voice),
        claims_blocked=sum(v["claims_blocked"] for v in voice),
        verify_failures={
            k: verify_failures.get(k, 0)
            for k in ("structure", "lexical", "entailment", "verify_unavailable")
        },
        voice_turns=len(voice),
        fallback_turns=sum(v["fallback_used"] for v in voice),
        dropped_dependent=sum(len(v.get("dropped_dependent") or []) for v in voice),
        faithfulness=faithfulness,
        faithfulness_direct=faithfulness_direct,
        correction=correction,
        misconception_recall=misconception_recall,
        faithfulness_ungraded=faith_ungraded,
        accuracy={s: dict(sorted(d.items())) for s, d in accuracy.items()},
        accuracy_by_language={k: dict(sorted(d.items())) for k, d in sorted(by_lang.items())},
        quiz_ungraded=quiz_ungraded,
        extraction_tp=tp,
        extraction_one_to_one=tp - many,
        extraction_many_to_one=many,
        extraction_fp=fp,
        extraction_fn=fn,
        extraction_errors=errors,
        judge=judge,
        latency_p50={k: percentile(v, 50) for k, v in sorted(latencies.items())},
        latency_p95={k: percentile(v, 95) for k, v in sorted(latencies.items())},
        usage=dict(sorted(usage.items())),
        child_turns=sum(len(r.turns) for r in results),
        teach_cost_usd=teach_cost,
        eval_cost_usd=eval_cost,
        unpriced_models=unpriced,
        llm_refusals=sum(e.kind == EventKind.LLM_REFUSAL for e in events),
        llm_errors=sum(
            e.payload["outcome"] in ("transient_error", "invalid_output") for e in calls
        ),
    )


def target_status(m: Metrics) -> list[tuple[str, str, float, float | None, str]]:
    """(metric, op, target, value, met | MISSED | not measured)."""
    rows = []
    for name, (op, target) in config.TARGETS.items():
        value = m.target_value(name)
        if value is None:
            status = "not measured"
        else:
            met = value <= target if op == "<=" else value >= target
            status = "met" if met else "MISSED"
        rows.append((name, op, target, value, status))
    return rows
