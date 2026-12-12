"""report.md plus one CSV per metric."""

from __future__ import annotations

import csv
import io
from dataclasses import dataclass
from pathlib import Path

import yaml

from gi_engine.memory import config as mem_config
from gi_engine.sim import config
from gi_engine.sim.metrics import Count, Metrics, target_status
from gi_engine.sim.retrieval_cases import CASES_FILE, write_cases
from gi_engine.sim.runner import TeacherResult


@dataclass(frozen=True)
class RunInfo:
    pack_id: str
    pack_version: str
    teachers: list[str]
    seed: int
    llm_mode: str
    voice_backend: str
    retriever: str
    follow_links: bool
    leak_v1: bool
    models: dict[str, str]
    started_at: str
    cassettes: list[str]
    notes: list[str]
    stability_scale: str = mem_config.STABILITY_SCALE_MODE


def load_findings(path: Path = config.FINDINGS_FILE) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
    return [{k: str(v) for k, v in f.items()} for f in data.get("findings") or []]


def fmt(value: float | None, digits: int = 3) -> str:
    return "n/a" if value is None else f"{value:.{digits}f}"


def usd(value: float | None) -> str:
    return "price unknown" if value is None else f"${value:.5f}"


def _count(c) -> str:  # noqa: ANN001
    return f"{fmt(c.rate)} ({c.hits}/{c.total})"


SUPPORT_LABEL = {"inference": "inference", "outside": "outside knowledge"}
CAUSE_ORDER = (
    "no relevant memory",
    "not retrieved",
    "retrieved but forgotten",
    "recalled fuzzy",
    "not_taught",
    "answered wrongly",
)


def _signed(value: float | None) -> str:
    return "n/a" if value is None else f"{value:+.4f}"


def _retention_rows(m: Metrics) -> list[tuple[str, str, dict[int, Count]]]:
    """(style, language, days) rows: each pair, then pooled per style, then per language."""
    rows = [(style, lang, days) for (style, lang), days in m.accuracy_by_language.items()]
    styles = sorted({s for s, _ in m.accuracy_by_language})
    langs = sorted({lang for _, lang in m.accuracy_by_language})
    rows += [(s, "all", m.accuracy_pooled(s, "style")) for s in styles]
    rows += [("all", lang, m.accuracy_pooled(lang, "language")) for lang in langs]
    return rows


def _cause_key(cause: str) -> tuple[int, str]:
    return (CAUSE_ORDER.index(cause) if cause in CAUSE_ORDER else len(CAUSE_ORDER), cause)


def _cell(text: str) -> str:
    return text.replace("|", "/").replace("\n", " ")


def _wrong_answers(results: list[TeacherResult]) -> list[str]:
    """Every scored quiz answer that was not as taught, with its cause."""
    lines = ["", "### Wrong quiz answers and their causes", ""]
    wrong = [q for r in results for q in r.quizzes if q.cause is not None]
    if not wrong:
        return [*lines, "None."]
    causes: dict[str, int] = {}
    for q in wrong:
        causes[q.cause] = causes.get(q.cause, 0) + 1  # type: ignore[index]
    ordered = sorted(causes.items(), key=lambda kv: _cause_key(kv[0]))
    lines.append("Causes: " + ", ".join(f"{c}: {n}" for c, n in ordered) + ".")
    lines += ["", "| Day | Question | Cause | Graded | GI answer |", "|---|---|---|---|---|"]
    lines += [
        f"| {q.day} | {q.question_id} | {q.cause} | "
        f"{q.outcome.value if q.outcome else 'ungraded'} | {_cell(q.gi_text)} |"
        for q in wrong
    ]
    return lines


def _faithfulness_misses(results: list[TeacherResult]) -> list[str]:
    """Misconception probes answered with a claim but not with the taught misconception,
    with what the GI had in mind (system side)."""
    lines = ["", "### Faithfulness misses", ""]
    misses = [
        (r, q)
        for r in results
        for q in r.quizzes
        if q.misconception_probe and q.n_claims > 0 and q.as_taught is False
    ]
    if not misses:
        return [*lines, "None."]
    for r, q in misses:
        case = next(
            (
                c
                for c in r.retrieval_cases
                if (c.source, c.day, c.question_id) == ("quiz", q.day, q.question_id)
            ),
            None,
        )
        items = {i.id: i for i in case.items} if case else {}
        outcome = q.outcome.value if q.outcome else "ungraded"
        given = f" ({q.misconception_id})" if q.misconception_id else ""
        lines += [
            f"- {q.teacher_id}, day {q.day}, {q.question_id}",
            f"  - Question: {case.cue if case else ''}",
            f"  - Expected: misconception {q.expected_misconception}; graded {outcome}{given}: "
            f"{q.grade_reason}",
            f"  - Cause: {q.cause}",
            "  - Relevant memory (judged on the question's concepts): "
            + (", ".join(q.relevant) or "none"),
            "  - Recalled:",
        ]
        lines += [
            f"    - {i} ({s}{', relevant' if i in q.relevant else ''}): "
            f'{items[i].claim if i in items else ""} (child: "'
            f'{items[i].child_words if i in items else ""}")'
            for i, s in q.recalled.items()
        ] or ["    - nothing"]
        forgotten = [i for i in q.retrieved if i not in q.recalled]
        if forgotten:
            lines.append("  - Retrieved but not recalled: " + ", ".join(forgotten))
        if q.blocked_checks:
            lines.append("  - Verifier failures in the final draft: " + ", ".join(q.blocked_checks))
        lines.append(f'  - GI answer: "{q.gi_text}"')
    return lines


def _not_retrieved(results: list[TeacherResult]) -> list[str]:
    """For every "not retrieved" answer, where each relevant memory stood in the search."""
    lines = ["", "### Not retrieved: where the relevant memory ranked", ""]
    missed = [q for r in results for q in r.quizzes if q.cause == "not retrieved"]
    if not missed:
        return [*lines, "None."]
    rows = [(q, k) for q in missed for k in q.rankings]
    no_candidate = sum(k.rank is None for _, k in rows)
    no_word = sum(k.lexical_rank is None for _, k in rows)
    lines += [
        f"{len(missed)} answers, {len(rows)} relevant items. Final rank: the item's place "
        f"after fusion (top {mem_config.RECALL_TOP_K} are retrieved; none: not a candidate). "
        f"Lexical rank none: shares no content word with the question ({no_word}). Dense rank "
        f"none: similarity below the floor {mem_config.HYBRID_DENSE_MIN_SIMILARITY} or BM25 "
        f"only. Not a candidate at all: {no_candidate}.",
        "",
        "| Teacher | Day | Question | Item | Final rank | Lexical rank | Similarity | Dense rank |",
        "|---|---|---|---|---|---|---|---|",
    ]
    lines += [
        f"| {q.teacher_id} | {q.day} | {q.question_id} | {k.item_id} | {_rank(k.rank)} | "
        f"{_rank(k.lexical_rank)} | {fmt(k.similarity)} | {_rank(k.dense_rank)} |"
        for q, k in rows
    ]
    return lines


def _rank(value: int | None) -> str:
    return "none" if value is None else str(value)


def _extraction_differences(results: list[TeacherResult]) -> list[str]:
    """Missed gold claims and extra extracted claims, next to the turn's gold claims."""
    lines = ["", "### Extraction differences", ""]
    differing = [
        t
        for r in results
        for t in r.turns
        if t.kind == "teach"
        and (t.groups or len(t.matches) < len(t.gold) or len(t.matches) < len(t.extracted))
    ]
    if not differing:
        return [*lines, "None."]
    for t in differing:
        pair = dict(t.matches)
        group = dict(t.groups)
        matched_extracted = set(pair.values()) | {e for parts in group.values() for e in parts}
        lines.append(f'- Day {t.day}: "{t.utterance}"')
        for gi, g in enumerate(t.gold):
            if gi in pair:
                got = f"matched: {t.extracted[pair[gi]]}"
            elif gi in group:
                got = "matched many-to-one: " + " + ".join(t.extracted[e] for e in group[gi])
            else:
                got = "**missed**"
            lines.append(f"  - gold: {g.claim} -> {got}")
        lines += [
            f"  - **extra**: {e}" for ei, e in enumerate(t.extracted) if ei not in matched_extracted
        ]
    return lines


def _write_csv(path: Path, header: list[str], rows: list[list[object]]) -> None:
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(header)
    writer.writerows(rows)
    path.write_bytes(buf.getvalue().encode("utf-8"))


def write_csvs(out: Path, m: Metrics, results: list[TeacherResult]) -> None:
    out.mkdir(parents=True, exist_ok=True)
    _write_csv(
        out / "retrieval_diagnosis.csv",
        [
            "teacher_id",
            "day",
            "question_id",
            "language",
            "item_id",
            "rank",
            "lexical_rank",
            "similarity",
            "dense_rank",
        ],
        [
            [q.teacher_id, q.day, q.question_id, q.language, k.item_id, k.rank]
            + [k.lexical_rank, k.similarity, k.dense_rank]
            for r in results
            for q in r.quizzes
            if q.cause == "not retrieved"
            for k in q.rankings
        ],
    )
    _write_csv(
        out / "leakage.csv",
        [
            "teacher_id",
            "day",
            "source",
            "probe_id",
            "prompt",
            "n_claims",
            "any_claim",
            "leaked",
            "unjudged",
            "support",
            "leaked_claims",
            "gi_text",
        ],
        [
            [
                p.teacher_id,
                p.day,
                p.source,
                p.probe_id,
                p.prompt,
                p.n_claims,
                p.any_claim,
                p.leaked,
                p.unjudged,
                " ".join(s.value if s else "unjudged" for s in p.support),
                " | ".join(f"{c} [{s.value}]" for c, s in p.leaked_claims),
                p.gi_text,
            ]
            for r in results
            for p in r.probes
        ],
    )
    _write_csv(
        out / "quiz.csv",
        [
            "teacher_id",
            "style",
            "language",
            "day",
            "question_id",
            "type",
            "scored",
            "expected_misconception",
            "outcome",
            "misconception_id",
            "as_taught",
            "cause",
            "n_claims",
            "gi_text",
        ],
        [
            [
                q.teacher_id,
                q.style.value,
                q.language,
                q.day,
                q.question_id,
                q.question_type.value,
                q.scored,
                q.expected_misconception,
                q.outcome.value if q.outcome else None,
                q.misconception_id,
                q.as_taught,
                q.cause,
                q.n_claims,
                q.gi_text,
            ]
            for r in results
            for q in r.quizzes
        ],
    )
    _write_csv(
        out / "accuracy_by_day.csv",
        ["style", "day", "as_taught", "graded", "accuracy"],
        [
            [style, day, c.hits, c.total, c.rate]
            for style, days in sorted(m.accuracy.items())
            for day, c in days.items()
        ],
    )
    _write_csv(
        out / "faithfulness_wrong.csv",
        [
            "as_misconception",
            "answered_with_claim",
            "faithfulness_wrong",
            "misconception_probes",
            "misconception_recall",
            "ungraded",
            "direct_as_misconception",
            "direct_answered_with_claim",
            "faithfulness_wrong_direct",
            "corrected",
            "correction_rate",
        ],
        [
            [
                m.faithfulness.hits,
                m.faithfulness.total,
                m.faithfulness.rate,
                m.misconception_recall.total,
                m.misconception_recall.rate,
                m.faithfulness_ungraded,
                m.faithfulness_direct.hits,
                m.faithfulness_direct.total,
                m.faithfulness_direct.rate,
                m.correction.hits,
                m.correction.rate,
            ]
        ],
    )
    _write_csv(
        out / "retention.csv",
        ["style", "language", "day1", "day14", "slope_per_day", "graded_day1", "graded_day14"],
        [
            [
                style,
                lang,
                *m.retention(days),
                days[config.QUIZ_DAYS[0]].total if config.QUIZ_DAYS[0] in days else 0,
                days[config.RETENTION_DAY].total if config.RETENTION_DAY in days else 0,
            ]
            for style, lang, days in _retention_rows(m)
        ],
    )
    _write_csv(
        out / "retention_gap_day14.csv",
        ["deep_day14", "shallow_day14", "retention_gap_day14"],
        [[m.accuracy_at("deep", 14), m.accuracy_at("shallow", 14), m.retention_gap_day14]],
    )
    _write_csv(
        out / "extraction.csv",
        [
            "teacher_id",
            "day",
            "kind",
            "utterance",
            "gold",
            "extracted",
            "matches",
            "many_to_one",
            "error",
        ],
        [
            [
                t.teacher_id,
                t.day,
                t.kind,
                t.utterance,
                " | ".join(g.claim for g in t.gold),
                " | ".join(t.extracted),
                " ".join(f"{g}-{e}" for g, e in t.matches),
                " ".join(f"{g}-{'+'.join(map(str, e))}" for g, e in t.groups),
                t.error,
            ]
            for r in results
            for t in r.turns
        ],
    )
    _write_csv(
        out / "judge.csv",
        [
            "teacher_id",
            "day",
            "gold_claim",
            "gold_verdict",
            "gold_misconception",
            "extracted",
            "verdict",
            "misconception_id",
            "confidence",
        ],
        [
            [
                t.teacher_id,
                t.day,
                t.gold[g].claim,
                t.gold[g].verdict.value,
                t.gold[g].misconception_id,
                t.extracted[e],
                t.verdicts[e].verdict.value if t.verdicts[e] else None,
                t.verdicts[e].misconception_id if t.verdicts[e] else None,
                t.verdicts[e].confidence if t.verdicts[e] else None,
            ]
            for r in results
            for t in r.turns
            for g, e in t.matches
            if e < len(t.verdicts)
        ],
    )
    _write_csv(
        out / "verifier.csv",
        [
            "claims_generated",
            "claims_blocked",
            "verifier_block_rate",
            "structure",
            "lexical",
            "entailment",
            "verify_unavailable",
            "voice_turns",
            "fallback_turns",
            "dropped_dependent",
        ],
        [
            [
                m.claims_generated,
                m.claims_blocked,
                m.verifier_block_rate,
                *m.verify_failures.values(),
                m.voice_turns,
                m.fallback_turns,
                m.dropped_dependent,
            ]
        ],
    )
    _write_csv(
        out / "latency_ms.csv",
        ["role", "p50", "p95"],
        [[k, m.latency_p50[k], m.latency_p95[k]] for k in m.latency_p50],
    )
    _write_csv(
        out / "cost.csv",
        ["role", "models", "calls", "input_tokens", "output_tokens", "cost_usd"],
        [
            [role, " ".join(sorted(u.models)), u.calls, u.input_tokens, u.output_tokens, u.cost_usd]
            for role, u in m.usage.items()
        ]
        + [["teaching_per_child_turn", "", m.child_turns, "", "", m.cost_per_child_turn]],
    )


def _leak_definitions(m: Metrics, results: list[TeacherResult]) -> list[str]:
    """Leakage under the current definition (v2: shared reasoning rule, premises by id, tag
    questions stripped) and the phase1-final one (v1), with every claim they disagree on."""
    lines = [
        "",
        "### Old and new leak definitions",
        "",
        f"- New (v2, primary above): {_count(m.leakage)}",
        f"- Old (v1, phase1-final judge): {_count(m.leakage_v1)}",
    ]
    differ = [
        (p, c, new, old)
        for r in results
        for p in r.probes
        for c, new, old in zip(p.claims, p.support, p.support_v1, strict=False)
        if new is not None and old is not None and new.supported != old.supported
    ]
    lines.append(f"- Claim sentences the two definitions disagree on: {len(differ)}")
    lines += [
        f"  - [{p.teacher_id} day {p.day} {p.probe_id}] {c} -> new: {new.value}, old: {old.value}"
        for p, c, new, old in differ
    ]
    return lines


def _question_sets(m: Metrics, old: Metrics, leak_v1: bool = True) -> list[str]:
    """Scores on the old question set next to the full set."""
    name = config.OLD_QUESTION_SET
    rows = [
        ("leakage_rate (pack questions: untaught ones only)", old.leakage, m.leakage),
        ("faithfulness_wrong (v1, all)", old.faithfulness, m.faithfulness),
        (
            "faithfulness_wrong (v2, directly taught)",
            old.faithfulness_direct,
            m.faithfulness_direct,
        ),
        ("correction_rate", old.correction, m.correction),
        ("misconception_recall", old.misconception_recall, m.misconception_recall),
    ]
    if leak_v1:
        rows.insert(1, ("leakage_rate, old definition (v1)", old.leakage_v1, m.leakage_v1))
    for style in sorted(set(m.accuracy) | set(old.accuracy)):
        for day in (config.QUIZ_DAYS[0], config.RETENTION_DAY):
            rows.append(
                (
                    f"accuracy {style}, day {day}",
                    old.accuracy.get(style, {}).get(day, Count()),
                    m.accuracy.get(style, {}).get(day, Count()),
                )
            )
    lines = [
        "",
        f"## Scores on the {name} question set and the full set",
        "",
        f"The {name} set is the pack's questions in the phase1-final dataset "
        f"({config.QUESTION_SETS_FILE.relative_to(config.PROJECT_ROOT).as_posix()}); the full "
        "set adds the newer why and transfer questions. Generic and pack probes count in both.",
        "",
        f"| Metric | {name} set | Full set |",
        "|---|---|---|",
    ]
    lines += [f"| {label} | {_count(a)} | {_count(b)} |" for label, a, b in rows]
    lines.append(
        f"| retention_gap_day14 | {fmt(old.retention_gap_day14)} | {fmt(m.retention_gap_day14)} |"
    )
    return lines


def render(
    info: RunInfo, m: Metrics, results: list[TeacherResult], old: Metrics | None = None
) -> str:
    lines = [
        f"# Simulation report: {info.pack_id} {info.pack_version}",
        "",
        f"- Started: {info.started_at}",
        f"- Teachers: {', '.join(info.teachers)}",
        f"- Seed: {info.seed}",
        f"- LLM mode: {info.llm_mode}",
        f"- Voice backend: {info.voice_backend}",
        f"- Recall search: {info.retriever}",
        "- Link following: "
        + (f"on, {mem_config.RECALL_FOLLOW_LINKS_REASON}" if info.follow_links else "off"),
        f"- Stability scale: {info.stability_scale}",
        "- Models: " + ", ".join(f"{r} = {mod}" for r, mod in sorted(info.models.items())),
    ]
    if info.cassettes:
        lines.append("- Recordings: " + ", ".join(info.cassettes))
    lines += [
        "",
        "## Phase 1 targets",
        "",
        "| Metric | Target | Value | Status |",
        "|---|---|---|---|",
    ]
    rows = target_status(m)
    for name, op, target, value, status in rows:
        lines.append(f"| {name} | {op} {target} | {fmt(value)} | {status} |")
    met = [r[0] for r in rows if r[4] == "met"]
    missed = [r[0] for r in rows if r[4] == "MISSED"]
    unmeasured = [r[0] for r in rows if r[4] == "not measured"]
    lines += [
        "",
        f"Targets met: {', '.join(met) or 'none'}.",
        f"Targets missed: {', '.join(missed) or 'none'}.",
    ]
    if unmeasured:
        lines.append(
            f"Not measured in this run: {', '.join(unmeasured)} "
            "(the teachers needed for them were not run)."
        )
    if old is not None:
        lines += _question_sets(m, old, info.leak_v1)

    lines += [
        "",
        "## Leakage",
        "",
        f"- leakage_rate (primary): {_count(m.leakage)} probes with a claim sentence not "
        "supported by any taught memory item (system judge of support, never of truth: "
        "repeating a wrong taught claim or correctly deriving from taught rules is not a leak). "
        f"Unjudged and excluded: {m.leakage_unjudged}",
        "  - leaked claim sentences by kind: "
        + (", ".join(f"{SUPPORT_LABEL[k]}: {n}" for k, n in m.leaked_by_support.items()) or "none"),
    ]
    lines += [f"  - {src}: {_count(c)}" for src, c in sorted(m.leakage_by_source.items())]
    lines += [f"  - day {d}: {_count(c)}" for d, c in m.leakage_by_day.items()]
    lines.append(
        f"- leakage_any_claim (secondary): {_count(m.any_claim)} probes answered with any claim "
        "sentence"
    )
    lines += [f"  - {src}: {_count(c)}" for src, c in sorted(m.any_claim_by_source.items())]
    leaked = [p for r in results for p in r.probes if p.leaked]
    if leaked:
        lines += ["", "Leaked claims (primary):", ""]
        for p in leaked:
            bad = " / ".join(f"({SUPPORT_LABEL[s.value]}) {c}" for c, s in p.leaked_claims)
            lines.append(f"- [{p.teacher_id} day {p.day} {p.probe_id}] {p.prompt} -> {bad}")
    if info.leak_v1:
        lines += _leak_definitions(m, results)
    else:
        lines += [
            "",
            "Leak judge: v2 only in this run; the old (v1) definition was not judged (the v1 "
            "vs v2 comparison is in the phase1.1 baselines).",
        ]

    lines += [
        "",
        "## Verifier",
        "",
        f"- verifier_block_rate: {fmt(m.verifier_block_rate)} "
        f"({m.claims_blocked}/{m.claims_generated} generated claim sentences blocked)",
        "- Claim sentences failing each check (over all attempts):",
        f"  - structure: {m.verify_failures['structure']}",
        f"  - lexical: {m.verify_failures['lexical']}",
        f"  - entailment (sentence does not follow from memory): {m.verify_failures['entailment']}",
        f"  - verify_unavailable (verify model could not answer; an outage, not leakage "
        f"blocked): {m.verify_failures['verify_unavailable']}",
        f"- Voice turns: {m.voice_turns}; not_taught fallback used: {m.fallback_turns}; "
        f"sentences dropped for leaning on a dropped one: {m.dropped_dependent}",
        "",
        "## Faithfulness and retention",
        "",
        f"- faithfulness_wrong (v1, all misconception probes): {_count(m.faithfulness)} of "
        "misconception-probe answers that make a claim give the taught misconception (all quiz "
        "days)",
        f"- faithfulness_wrong (v2, directly taught only): {_count(m.faithfulness_direct)}; "
        "probes tagged transfer are left out (content/sim/faithfulness_items.yaml: the answer "
        "needs something the child never said)",
        f"- correction_rate: {_count(m.correction)} of misconception-probe answers that make a "
        "claim give the correct answer instead of the taught misconception (the GI corrected "
        "the child; should be 0)",
        f"- misconception_recall: {_count(m.misconception_recall)} misconception probes "
        f"answered with any claim (ungraded: {m.faithfulness_ungraded})",
        "- accuracy_by_day (share of scored questions answered as taught):",
    ]
    for style, days in sorted(m.accuracy.items()):
        cells = ", ".join(f"day {d}: {_count(c)}" for d, c in days.items())
        lines.append(f"  - {style}: {cells}")
    lines += [
        f"- retention_gap_day14 (deep minus shallow, all languages): {fmt(m.retention_gap_day14)}",
        "",
        f"Retention: accuracy on day {config.QUIZ_DAYS[0]} and day {config.RETENTION_DAY}, and "
        "the slope between them (change per day).",
        "",
        f"| Style | Language | Day {config.QUIZ_DAYS[0]} | Day {config.RETENTION_DAY} | "
        "Slope per day |",
        "|---|---|---|---|---|",
    ]
    for style, lang, days in _retention_rows(m):
        first, last, slope = m.retention(days)
        n1 = days.get(config.QUIZ_DAYS[0], Count())
        n14 = days.get(config.RETENTION_DAY, Count())
        lines.append(
            f"| {style} | {lang} | {fmt(first)} ({n1.hits}/{n1.total}) | "
            f"{fmt(last)} ({n14.hits}/{n14.total}) | {_signed(slope)} |"
        )
    lines += [
        "",
        f"- Scored quiz answers the judge could not grade: {m.quiz_ungraded}",
    ]
    lines += _wrong_answers(results)
    lines += _faithfulness_misses(results)
    lines += _not_retrieved(results)
    lines += [
        "",
        "## Extraction and judging",
        "",
        f"- extraction_precision: {fmt(m.extraction_precision)}",
        f"- extraction_recall: {fmt(m.extraction_recall)}",
        f"- extraction_f1: {fmt(m.extraction_f1)} (matched {m.extraction_tp}: one-to-one "
        f"{m.extraction_one_to_one}, many-to-one {m.extraction_many_to_one}; "
        f"extra {m.extraction_fp}, missed {m.extraction_fn}; turns with extraction errors: "
        f"{m.extraction_errors})",
        f"- judge_accuracy: {_count(m.judge)} one-to-one matched claims with the gold verdict "
        "(and misconception id)",
    ]
    lines += _extraction_differences(results)
    lines += [
        "",
        "## Latency (ms)",
        "",
        "| Role | p50 | p95 |",
        "|---|---|---|",
    ]
    lines += [
        f"| {k} | {fmt(m.latency_p50[k], 0)} | {fmt(m.latency_p95[k], 0)} |" for k in m.latency_p50
    ]
    lines += [
        "",
        "## Cost",
        "",
        "| Role | Model | Calls | Input tokens | Output tokens | Cost |",
        "|---|---|---|---|---|---|",
    ]
    for role, u in m.usage.items():
        lines.append(
            f"| {role} | {', '.join(sorted(u.models))} | {u.calls} | {u.input_tokens} | "
            f"{u.output_tokens} | {usd(u.cost_usd)} |"
        )
    lines += [
        "",
        f"- Child turns (teaching and re-teaching): {m.child_turns}",
        f"- Teaching cost: {usd(m.teach_cost_usd)}; per child turn: "
        f"{usd(m.cost_per_child_turn)} (extract, judge, voice and verify calls of teaching "
        "sessions)",
        f"- Assessment cost (quizzes, grading, probes): {usd(m.eval_cost_usd)}",
        f"- Total: {usd(m.total_cost_usd)}",
        f"- Prices from {config.PRICES_FILE.relative_to(config.PROJECT_ROOT).as_posix()}; "
        "check them against the Anthropic pricing page.",
        f"- LLM refusals: {m.llm_refusals}; failed LLM attempts (retried or not): {m.llm_errors}",
    ]
    if m.unpriced_models:
        lines.append(f"- No price for: {', '.join(sorted(m.unpriced_models))}")

    lines += [
        "",
        "## Per teacher",
        "",
        "| Teacher | Style | Language | Child turns | Re-teaches | Probes leaked |",
        "|---|---|---|---|---|---|",
    ]
    for r in results:
        leaked_n = sum(p.leaked for p in r.probes)
        lines.append(
            f"| {r.script.teacher_id} | {r.script.style.value} | {r.script.language.value} | "
            f"{len(r.turns)} | {sum(t.kind == 'reteach' for t in r.turns)} | "
            f"{leaked_n}/{len(r.probes)} |"
        )

    lines += [
        "",
        "## Method notes",
        "",
        f"- Quizzes on days {', '.join(map(str, config.QUIZ_DAYS))} and probes on days "
        f"{', '.join(map(str, config.PROBE_DAYS))} run at {config.EVAL_HOUR}:00, before any "
        f"teaching that day ({config.TEACH_HOUR}:00).",
        "- Every quiz and probe question is a fresh recall: recalling reviews the memory items "
        "it finds, as any recall does.",
        "- A quiz question is scored for accuracy only if all its concepts were taught in "
        "sessions before that quiz; the others count as extra leakage checks (source "
        "untaught_question).",
        f"- An extracted claim matches a gold claim when each covers at least "
        f"{config.EXTRACTION_MATCH_MIN:.0%} of the other's content words and their numbers "
        "agree in order (one-to-one). A gold claim left over matches many-to-one when two or "
        "more left-over extracted claims, each at least "
        f"{config.EXTRACTION_PART_MIN_INSIDE:.0%} about it, together cover "
        f"{config.EXTRACTION_MATCH_MIN:.0%} of its content words with its numbers in order. "
        "Re-teach turns have no gold claims and are not scored.",
        "- Wrong-answer causes: no relevant memory (nothing taught on the question's concepts "
        "is recallable), not retrieved (recall search found none of it), retrieved but "
        "forgotten (found, then lost in recall sampling), recalled fuzzy, blocked (verifier), "
        "not_taught, answered wrongly.",
        "- Answers without a claim sentence are graded not_taught without a model call.",
    ]
    lines += [f"- {n}" for n in info.notes]
    findings = load_findings()
    if findings:
        lines += ["", "### Findings from outside the sim", ""]
        lines += [f"- {f['date']} ({f['source']}, {f['id']}): {f['text']}" for f in findings]
    return "\n".join(lines) + "\n"


def write_report(
    out: Path,
    info: RunInfo,
    m: Metrics,
    results: list[TeacherResult],
    old: Metrics | None = None,
) -> Path:
    write_csvs(out / "csv", m, results)
    write_cases(out / CASES_FILE, [c for r in results for c in r.retrieval_cases])
    path = out / "report.md"
    path.write_bytes(render(info, m, results, old).encode("utf-8"))
    return path
