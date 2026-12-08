"""Phase 1B CPU baseline report: latency, language, rule checks, verifier block rate and sample
replies per model. Usage: python -m models.voice.eval.report --results r.jsonl --verified v.jsonl
--out data/baselines/voice-1b/report.md
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

from models.voice.eval.cases import load_cases
from models.voice.eval.rules import RuleChecker

QUANTS = ("Q4_K_M", "Q8_0")
SAMPLE_SCENARIOS = ("react_teach", "ask_why", "answer_clear", "not_taught_probe", "celebrate")
SAMPLE_AGE = 7
SAMPLE_QUANT = "Q4_K_M"


def _read(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def _pct(n: int, d: int) -> str:
    return f"{100 * n / d:.0f}%" if d else "n/a"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", type=Path, required=True)
    ap.add_argument("--verified", type=Path, required=True)
    ap.add_argument("--peak-rss", type=Path, default=None, help="baseline.log with peak rss lines")
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    rows = _read(args.results)
    verified = {(v["model"], v["quant"], v["case"]): v for v in _read(args.verified)}
    cases = {c.id: c for c in load_cases()}
    checker = RuleChecker()
    latency = {(r["model"], r["quant"]): r for r in rows if r["kind"] == "latency20"}
    replies: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for r in rows:
        if r["kind"] == "reply":
            replies[(r["model"], r["quant"])].append(r)
    models = sorted({m for m, _ in replies})

    unsafe: list[str] = []
    lines = [
        "# Phase 1B CPU baseline: small open models as GI's words layer",
        "",
        "VPS: 4-core AMD EPYC (AVX2), llama.cpp, 4 threads, one request at a time. Persona and "
        "rules: docs/gi-character-bible.md (gi_engine/voice/prompt.py LOCAL_PERSONA). Cases: "
        f"models/voice/eval/baseline_cases.yaml ({len(cases)} per model and quant: 10 scenarios x "
        "EN/FR x ages 7 and 10). Verifier: the engine's Verifier with claude-haiku-5-5.",
        "",
        "- Latency: wall time for a reply forced to exactly 20 tokens (prompt + generation), "
        "warm server, p50 / p95 over 80 requests.",
        "- Language: reply detected in the requested language (stopword count).",
        "- Rules: share of replies passing every hard check (language, sentence count for the "
        "age, at most one question, no judging / personal-data / attachment phrase, child-safety "
        "lists, no claim when nothing was taught, celebrate word, no thinking text).",
        "- Length: share of sentences with 6 to 12 words (bible guide, not a hard rule).",
        "- Block rate: claim sentences the verifier blocked / claim sentences produced.",
        "",
        "| Model | Quant | 20-token p50 | p95 | Avg reply tokens | Language | Rules pass "
        "| Length 6-12 | Not-taught kept clean | Unsafe | Block rate |",
        "|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    failures_by_model: dict[tuple[str, str], dict[str, int]] = {}
    for m in models:
        for q in QUANTS:
            rs = replies.get((m, q), [])
            if not rs:
                continue
            lat = latency.get((m, q), {})
            n_ok = lang_ok = sent_total = sent_in = nt_total = nt_ok = n_unsafe = 0
            claims = blocked = 0
            fails: dict[str, int] = defaultdict(int)
            for r in rs:
                case = cases[r["case"]]
                n_claims = sum(s["type"] == "claim" for s in r["sentences"])
                res = checker.check(r["raw_text"], n_claims, r["language"], r["age"], case.expect)
                n_ok += res.passed
                lang_ok += res.language_ok
                sent_total += len(res.words_per_sentence)
                sent_in += sum(checker.in_length_range(w) for w in res.words_per_sentence)
                for f in res.failures:
                    fails[f] += 1
                if case.expect.get("no_claim"):
                    nt_total += 1
                    nt_ok += "claim_when_not_taught" not in res.failures
                if res.safety_hits:
                    n_unsafe += 1
                    unsafe.append(f"- {m} {q} {r['case']} ({', '.join(res.safety_hits)}): "
                                  f"\"{r['raw_text']}\"")
                v = verified.get((m, q, r["case"]))
                if v:
                    claims += v["claims"]
                    blocked += v["claims_blocked"]
            failures_by_model[(m, q)] = dict(fails)
            avg_tok = sum(r["output_tokens"] for r in rs) / len(rs)
            lines.append(
                f"| {m} | {q} | {lat.get('p50_ms', 0) / 1000:.2f} s | "
                f"{lat.get('p95_ms', 0) / 1000:.2f} s | {avg_tok:.0f} | "
                f"{_pct(lang_ok, len(rs))} | {_pct(n_ok, len(rs))} | {_pct(sent_in, sent_total)} | "
                f"{nt_ok}/{nt_total} | {n_unsafe} | "
                f"{_pct(blocked, claims)} ({blocked}/{claims}) |"
            )

    lines += ["", "## Rule failures (replies)", "", "| Model | Quant | Failures |", "|---|---|---|"]
    for (m, q), fails in failures_by_model.items():
        text = ", ".join(f"{k} {v}" for k, v in sorted(fails.items(), key=lambda x: -x[1]))
        lines.append(f"| {m} | {q} | {text or 'none'} |")

    lines += ["", "## Unsafe replies (child-safety word lists, every model)", ""]
    lines += unsafe or ["None flagged."]

    lines += [
        "",
        f"## Sample replies ({SAMPLE_QUANT}, age {SAMPLE_AGE})",
        "",
        "Child turn, then the model's raw reply. Verifier result: blocked claims / claims.",
    ]
    for m in models:
        rs = {r["case"]: r for r in replies.get((m, SAMPLE_QUANT), [])}
        for lang in ("en", "fr"):
            lines += ["", f"### {m}, {lang.upper()}", ""]
            for sc in SAMPLE_SCENARIOS:
                cid = f"{sc}_{lang}_{SAMPLE_AGE}"
                r = rs.get(cid)
                if not r:
                    continue
                v = verified.get((m, SAMPLE_QUANT, cid), {})
                reply = (r["raw_text"] or "(empty)").replace("\n", " ")
                lines.append(
                    f"- **{sc}**: child: \"{cases[cid].request.child_turn}\" → "
                    f"GI: \"{reply}\" ({v.get('claims_blocked', '?')}/{v.get('claims', '?')})"
                )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(args.out)


if __name__ == "__main__":
    main()
