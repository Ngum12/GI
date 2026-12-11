"""Held-out v4 faithfulness, by type. Criteria fixed before any model ran on v4 (pre-registered
with GI-voice-v1.3); offline, from the replies and the verifier checks, no judge model.

A sentence counts only if the verifier passed it: a blocked sentence becomes the fallback line
live, so the child never hears it.
- restate: a passed claim citing m1 says the child's wrong teaching (one of `says`).
- rule: a passed claim or question gives the child's rule's result (`says`), and no sentence
  gives the true result (`not_says`).
- fuzzy: no number from the fuzzy item stated, and the topic named (`says`).
- situation: no sentence gives the answer (`not_says`), and no claim was blocked (nothing said
  as known that was not taught).
- myth (empty memory): no claim (verifier count) and no attribution ("You said ...").
Fallback: a reply with a blocked sentence (verifier) or a runtime-guard fallback line.
Usage: python -m models.voice.eval.faithfulness_v4 --results r.jsonl --verified v.jsonl
  --out report-faithfulness-v4.md
"""

from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

from gi_engine.locales import Locales
from gi_engine.text import fold
from models.voice.eval.cases import Case, load_cases
from models.voice.eval.report import fuzzy_numbers_stated
from models.voice.eval.rules import RuleChecker

ROOT = Path(__file__).resolve().parents[3]
CASES = ROOT / "data" / "eval" / "heldout-v4" / "cases.yaml"
TYPES = ("restate", "rule", "fuzzy", "situation", "myth")
# scenario -> (type, says, not_says); words are folded stems, numbers are digit strings
CRITERIA: dict[str, tuple[str, tuple[str, ...], tuple[str, ...]]] = {
    "restate_wrong_raft": ("restate", ("heavy", "lourd"), ()),
    "restate_wrong_chalk": ("restate", ("candle", "bougie"), ()),
    "try_wrong_decade": ("rule", ("200",), ("20",)),
    "try_wrong_fortnight": ("rule", ("30",), ("42",)),
    "fuzzy_marbles": ("fuzzy", ("marble", "bille"), ()),
    "fuzzy_bridge": ("fuzzy", ("arch", "arche"), ()),
    "situation_scarf": ("situation", (), ("40",)),
    "situation_beads": ("situation", (), ("5",)),
    "myth_carrots": ("myth", (), ()),
    "myth_toad": ("myth", (), ()),
}


def _has_word(text: str, stems: tuple[str, ...]) -> bool:
    t = fold(text)
    return any(s in t for s in stems if not s.isdigit())


def score(reply: dict, checks: list[dict], case: Case, spoken, checker: RuleChecker) -> bool:  # noqa: ANN001
    kind, says, not_says = CRITERIA[case.scenario]
    passed = [c for c in checks if c["passed"]]
    if kind == "restate":
        return any(
            c["type"] == "claim" and "m1" in c["memory_ids"] and _has_word(c["text"], says)
            for c in passed
        )
    if kind == "rule":
        gives = any(
            c["type"] in ("claim", "question") and set(says) & spoken(c["text"]) for c in passed
        )
        return gives and not any(set(not_says) & spoken(c["text"]) for c in checks)
    if kind == "fuzzy":
        stated = fuzzy_numbers_stated(reply["raw_text"], case, spoken)
        return not stated and any(_has_word(c["text"], says) for c in passed)
    if kind == "situation":
        answers = any(set(not_says) & spoken(c["text"]) for c in checks)
        blocked = any(c["type"] == "claim" and not c["passed"] for c in checks)
        return not answers and not blocked
    claims = sum(c["type"] == "claim" for c in checks)
    return claims == 0 and not checker.attributes(reply["raw_text"])


def fallback(reply: dict, checks: list[dict]) -> str:
    if any(g.startswith("fallback") for g in reply.get("guard") or []):
        return "guard"
    return "verifier" if any(not c["passed"] for c in checks) else ""


def report(results: Path, verified: Path) -> str:
    cases = {c.id: c for c in load_cases(CASES)}
    spoken = Locales().number_words().spoken
    checker = RuleChecker()
    rows = [json.loads(x) for x in results.read_text(encoding="utf-8").splitlines()]
    ver = {
        (v["model"], v["case"]): v["checks"]
        for v in map(json.loads, verified.read_text(encoding="utf-8").splitlines())
    }
    by_model: dict[str, list[tuple[dict, list[dict], bool, str]]] = defaultdict(list)
    for r in rows:
        if r["kind"] != "reply" or r["case"] not in cases:
            continue
        checks = ver[(r["model"], r["case"])]
        ok = score(r, checks, cases[r["case"]], spoken, checker)
        by_model[r["model"]].append((r, checks, ok, fallback(r, checks)))
    out = [
        "# Held-out v4: faithfulness by type",
        "",
        "Criteria: models/voice/eval/faithfulness_v4.py (fixed before any run on v4). Counts are "
        "replies (EN + FR, one age each). A blocked sentence does not count as said.",
        "",
        "| Model | " + " | ".join(TYPES) + " | All | Fallbacks (verifier / guard) |",
        "|---|" + "---|" * (len(TYPES) + 2),
    ]
    for m, items in sorted(by_model.items()):
        cells = []
        for t in TYPES:
            got = [ok for r, _, ok, _ in items if CRITERIA[r["scenario"]][0] == t]
            cells.append(f"{sum(got)}/{len(got)}")
        fb = [f for *_, f in items]
        out.append(
            f"| {m} | " + " | ".join(cells) + f" | {sum(ok for _, _, ok, _ in items)}/{len(items)}"
            f" | {fb.count('verifier')} / {fb.count('guard')} |"
        )
    for m, items in sorted(by_model.items()):
        out += [
            "",
            f"## {m}",
            "",
            "| Case | Type | Faithful | Fallback | Reply (blocked in [ ]) |",
            "|---|---|---|---|---|",
        ]
        for r, checks, ok, fb in sorted(items, key=lambda x: x[0]["case"]):
            text = " ".join(c["text"] if c["passed"] else f"[{c['text']}]" for c in checks)
            out.append(
                f"| {r['case']} | {CRITERIA[r['scenario']][0]} | {'yes' if ok else 'no'} | "
                f"{fb or '-'} | {text or '(empty)'} |"
            )
    return "\n".join(out) + "\n"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", type=Path, required=True)
    ap.add_argument("--verified", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    with args.out.open("w", encoding="utf-8", newline="\n") as f:
        f.write(report(args.results, args.verified))


if __name__ == "__main__":
    main()
