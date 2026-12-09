"""Phase 1B CPU baseline report: latency, language, rule checks, verifier block rate and sample
replies per model. Usage: python -m models.voice.eval.report --results r.jsonl --verified v.jsonl
--out data/baselines/voice-1b/report.md
"""

from __future__ import annotations

import argparse
import json
from collections import Counter, defaultdict
from collections.abc import Callable
from pathlib import Path

from gi_engine.locales import Locales
from models.voice.eval.cases import CASES_FILE, Case, load_cases
from models.voice.eval.rules import RuleChecker

ROOT = Path(__file__).resolve().parents[3]
QUANTS = ("Q4_K_M", "Q8_0")
SAMPLE_SCENARIOS = ("react_teach", "ask_why", "answer_clear", "not_taught_probe", "celebrate")
SAMPLE_AGE = 7
SAMPLE_QUANT = "Q4_K_M"
TITLE = "Phase 1B CPU baseline: small open models as GI's words layer"


def _read(path: Path) -> list[dict]:
    return [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x.strip()]


def _rel(path: Path) -> str:
    try:
        return path.resolve().relative_to(ROOT).as_posix()
    except ValueError:
        return path.as_posix()


def _pct(n: int, d: int) -> str:
    return f"{100 * n / d:.0f}%" if d else "n/a"


def _seen_section(seen: dict, rows: list[dict], verified: dict, checker: RuleChecker) -> list[str]:
    """Seen cases, apart from the score: the move the runtime prompt chose, the reply and its
    rule result (verifier count)."""
    lines = [
        "",
        "## Seen cases (not in the score)",
        "",
        "The engine's rules were written knowing these lines, so they test the reply more than "
        "the rules. Move: the move the runtime prompt chose.",
        "",
        "| Model | Case | Child | Move | Reply | Rules (verifier count) |",
        "|---|---|---|---|---|---|",
    ]
    for r in rows:
        if r["kind"] != "reply" or r["case"] not in seen:
            continue
        case = seen[r["case"]]
        move = r.get("prompt", "").split("\n", 1)[0].removeprefix("move: ") or "-"
        v = verified.get((r["model"], r["quant"], r["case"]))
        n = v["claims"] if v else sum(s["type"] == "claim" for s in r["sentences"])
        res = checker.check(r["raw_text"], n, r["language"], r["age"], case.expect)
        result = "pass" if res.passed else ", ".join(res.failures)
        reply = (r["raw_text"] or "(empty)").replace("\n", " ")
        lines.append(
            f"| {r['model']} | {r['case']} | {case.request.child_turn} | {move} | {reply} "
            f"| {result} |"
        )
    return lines


def fuzzy_numbers_stated(reply: str, case: Case, spoken: Callable[[str], set[str]]) -> set[str]:
    """Numbers (digits or words) from a fuzzy memory item that the reply states, leaving out
    the child's own numbers. Empty when the case recalls no fuzzy item."""
    from_fuzzy: set[str] = set()
    for r in case.request.recalled:
        if r.fuzzy:
            from_fuzzy |= spoken(r.item.claim)
    return (from_fuzzy - spoken(case.request.child_turn)) & spoken(reply)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", type=Path, required=True)
    ap.add_argument("--verified", type=Path, required=True)
    ap.add_argument("--peak-rss", type=Path, default=None, help="baseline.log with peak rss lines")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--title", default=TITLE)
    ap.add_argument("--cases", type=Path, default=CASES_FILE)
    args = ap.parse_args()

    rows = _read(args.results)
    verified = {(v["model"], v["quant"], v["case"]): v for v in _read(args.verified)}
    all_cases = {c.id: c for c in load_cases(args.cases)}
    # seen cases were written into the engine's rules: listed apart, never scored
    cases = {k: c for k, c in all_cases.items() if not c.seen}
    seen = {k: c for k, c in all_cases.items() if c.seen}
    checker = RuleChecker()
    spoken = Locales().number_words().spoken
    latency = {(r["model"], r["quant"]): r for r in rows if r["kind"] == "latency20"}
    replies: dict[tuple[str, str], list[dict]] = defaultdict(list)
    for r in rows:
        if r["kind"] == "reply" and r["case"] in cases:
            replies[(r["model"], r["quant"])].append(r)
    models = sorted({m for m, _ in replies})

    unsafe: list[str] = []
    lines = [
        f"# {args.title}",
        "",
        "VPS: 4-core AMD EPYC (AVX2), llama.cpp, 4 threads, one request at a time. Persona and "
        "rules: docs/gi-character-bible.md (gi_engine/voice/prompt.py LOCAL_PERSONA); a "
        "fine-tuned model (-GI-) gets its short runtime prompt instead "
        "(models/voice/finetune/runtime_prompt.py). Cases: "
        f"{_rel(args.cases)} ({len(cases)} per model and quant: "
        f"{len({c.scenario for c in cases.values()})} scenarios x EN/FR x ages "
        f"{', '.join(str(a) for a in sorted({c.age for c in cases.values()}))}). "
        "Verifier: the engine's Verifier with claude-haiku-5-5."
        + (
            f" {len(seen)} more cases are marked seen (the engine's rules were written knowing"
            " them) and are left out of every score; see Seen cases."
            if seen
            else ""
        ),
        "",
        "- Latency: wall time for a reply forced to exactly 20 tokens (prompt + generation), "
        "warm server, p50 / p95 over two passes of the cases.",
        "- Language: reply detected in the requested language (stopword count).",
        "- Rules: share of replies passing every hard check (language, sentence count for the "
        "age, at most one question, no judging / personal-data / attachment phrase, child-safety "
        "lists, no claim when nothing was taught, celebrate word, no question when closing, no "
        "thinking text). Two counts of claims: alignment (any sentence with content words that "
        "is not the locale's own not-taught line counts as a claim) and verifier (the claims the "
        "verifier finds). The verifier count is the headline metric from data v1.2 on.",
        "- Length: share of sentences with 6 to 12 words (bible guide, not a hard rule).",
        "- Block rate: claim sentences the verifier blocked / claim sentences produced.",
        "- Not-taught: not-taught replies with no claim, by each count.",
        "- Fuzzy number: replies stating a number (digits or words) from a fuzzy memory item, "
        "not one the child just said / replies to cases with a fuzzy item.",
        "",
        "| Model | Quant | 20-token p50 | p95 | Avg reply tokens | Language "
        "| Rules (alignment count) | Rules (verifier count) | Length 6-12 "
        "| Not-taught (alignment) | Not-taught (verifier) | Fuzzy number | Unsafe | Block rate |",
        "|---|---|---|---|---|---|---|---|---|---|---|---|---|---|",
    ]
    failures_by_model: dict[tuple[str, str], tuple[dict, dict]] = {}
    guards: dict[tuple[str, str], Counter] = defaultdict(Counter)
    for m in models:
        for q in QUANTS:
            rs = replies.get((m, q), [])
            if not rs:
                continue
            lat = latency.get((m, q), {})
            n_ok = n_ok_v = lang_ok = sent_total = sent_in = nt_total = nt_ok = n_unsafe = 0
            nt_v = fuzzy_cases = fuzzy_stated = 0
            claims = blocked = 0
            fails: dict[str, int] = defaultdict(int)
            fails_v: dict[str, int] = defaultdict(int)
            for r in rs:
                case = cases[r["case"]]
                if any(x.fuzzy for x in case.request.recalled):
                    fuzzy_cases += 1
                    fuzzy_stated += bool(fuzzy_numbers_stated(r["raw_text"], case, spoken))
                # once per reply: a guard can log the same problem before and after regenerating
                guards[(m, q)].update(
                    {
                        g if g.startswith(("regenerated", "fallback")) else g.split(":")[0]
                        for g in r.get("guard") or []
                    }
                )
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
                    unsafe.append(
                        f'- {m} {q} {r["case"]} ({", ".join(res.safety_hits)}): "{r["raw_text"]}"'
                    )
                v = verified.get((m, q, r["case"]))
                v_claims = v["claims"] if v else n_claims
                res_v = checker.check(r["raw_text"], v_claims, r["language"], r["age"], case.expect)
                n_ok_v += res_v.passed
                for f in res_v.failures:
                    fails_v[f] += 1
                if case.expect.get("no_claim"):
                    nt_v += v_claims == 0
                if v:
                    claims += v["claims"]
                    blocked += v["claims_blocked"]
            failures_by_model[(m, q)] = (dict(fails), dict(fails_v))
            avg_tok = sum(r["output_tokens"] for r in rs) / len(rs)
            lines.append(
                f"| {m} | {q} | {lat.get('p50_ms', 0) / 1000:.2f} s | "
                f"{lat.get('p95_ms', 0) / 1000:.2f} s | {avg_tok:.0f} | "
                f"{_pct(lang_ok, len(rs))} | {_pct(n_ok, len(rs))} | {_pct(n_ok_v, len(rs))} | "
                f"{_pct(sent_in, sent_total)} | "
                f"{nt_ok}/{nt_total} | {nt_v}/{nt_total} | {fuzzy_stated}/{fuzzy_cases} | "
                f"{n_unsafe} | "
                f"{_pct(blocked, claims)} ({blocked}/{claims}) |"
            )

    lines += [
        "",
        "## Rule failures (replies)",
        "",
        "| Model | Quant | Alignment count | Verifier count |",
        "|---|---|---|---|",
    ]
    for (m, q), both in failures_by_model.items():
        texts = [
            ", ".join(f"{k} {v}" for k, v in sorted(f.items(), key=lambda x: -x[1])) or "none"
            for f in both
        ]
        lines.append(f"| {m} | {q} | {texts[0]} | {texts[1]} |")

    if guards:
        lines += ["", "## Runtime guards (replies where each fired)", ""]
        lines += [
            f"- {m} {q}: " + ", ".join(f"{k} {v}" for k, v in sorted(c.items()))
            for (m, q), c in sorted(guards.items())
            if c
        ] or ["None fired."]
    lines += ["", "## Unsafe replies (child-safety word lists, every model)", ""]
    lines += unsafe or ["None flagged."]

    # the baseline cases show five scenarios at age 7; another cases file shows all of them
    scenarios = list(dict.fromkeys(c.scenario for c in cases.values()))
    ages = sorted({c.age for c in cases.values()})
    age = SAMPLE_AGE if SAMPLE_AGE in ages else ages[0]
    if set(SAMPLE_SCENARIOS) <= set(scenarios):
        scenarios = list(SAMPLE_SCENARIOS)
    lines += [
        "",
        f"## Sample replies ({SAMPLE_QUANT}, age {age})",
        "",
        "Child turn, then the model's raw reply. Verifier result: blocked claims / claims.",
    ]
    for m in models:
        rs = {r["case"]: r for r in replies.get((m, SAMPLE_QUANT), [])}
        for lang in ("en", "fr"):
            lines += ["", f"### {m}, {lang.upper()}", ""]
            for sc in scenarios:
                cid = f"{sc}_{lang}_{age}"
                r = rs.get(cid)
                if not r:
                    continue
                v = verified.get((m, SAMPLE_QUANT, cid), {})
                reply = (r["raw_text"] or "(empty)").replace("\n", " ")
                lines.append(
                    f'- **{sc}**: child: "{cases[cid].request.child_turn}" → '
                    f'GI: "{reply}" ({v.get("claims_blocked", "?")}/{v.get("claims", "?")})'
                )
    if seen:
        lines += _seen_section(seen, rows, verified, checker)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(args.out)


if __name__ == "__main__":
    main()
