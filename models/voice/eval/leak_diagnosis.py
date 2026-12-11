"""Diagnosis of the GI-voice-v1.2-fix2 leakage run from its saved event logs (no API calls).

Joins the hand labels (diagnosis/labels.yaml) with the logs and writes diagnosis.md:
1a, every missed or unfaithful misconception probe by cause; 1b, every fractions answer whose
final reply was the verifier fallback by what was blocked. Counts per pack and seed and three
examples per class. Also adds 95% Wilson intervals to the faithfulness and misconception
recall cells of report.md (--report).

Usage: python -m models.voice.eval.leak_diagnosis data/baselines/voice-leak-v12fix2 [--report]
"""

from __future__ import annotations

import argparse
import json
import math
import re
from collections import Counter, defaultdict
from collections.abc import Iterator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

Z95 = 1.959964
EXAMPLES_PER_CLASS = 3
TEXT_CAP = 220


def wilson(k: int, n: int, z: float = Z95) -> tuple[float, float]:
    """95% Wilson score interval for k successes out of n."""
    if n == 0:
        return (0.0, 1.0)
    p = k / n
    den = 1 + z * z / n
    mid = (p + z * z / (2 * n)) / den
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (max(0.0, mid - half), min(1.0, mid + half))


def rate_cell(k: int, n: int) -> str:
    lo, hi = wilson(k, n)
    pct = 100 * k / n if n else 0.0
    return f"{pct:.1f}% ({k}/{n}; 95% CI {100 * lo:.0f}-{100 * hi:.0f}%)"


@dataclass
class Answer:
    key: str
    run: str
    teacher: str
    question_id: str
    payload: dict[str, Any]
    turn: dict[str, Any]
    attempts: list[dict[str, Any]] = field(default_factory=list)

    @property
    def pack_seed(self) -> str:
        return self.run.removeprefix("ours-")


def iter_answers(root: Path) -> Iterator[Answer]:
    """Every eval answer with its voice turn and the verify attempts that made it.

    Within one eval session the k-th voice_turn is the k-th quiz_answer; the verify events
    logged before a voice_turn are its attempts.
    """
    for run in sorted(root.glob("ours-*")):
        for events in sorted(run.glob("local/teachers/*/events.jsonl")):
            rows = [json.loads(line) for line in events.read_text(encoding="utf-8").splitlines()]
            turns: dict[str, list[tuple[dict, list[dict]]]] = defaultdict(list)
            pending: list[dict] = []
            for e in rows:
                session = e.get("session_id") or ""
                if not session.startswith("eval"):
                    continue
                if e["kind"] == "verify":
                    pending.append(e["payload"])
                elif e["kind"] == "voice_turn":
                    turns[session].append((e["payload"], pending))
                    pending = []
            seen: Counter[str] = Counter()
            for e in rows:
                if e["kind"] != "quiz_answer":
                    continue
                session = e["session_id"]
                turn, attempts = turns[session][seen[session]]
                seen[session] += 1
                qid = e["payload"]["question_id"]
                teacher = events.parent.name
                yield Answer(
                    f"{run.name}/{teacher}/{session}/{qid}",
                    run.name,
                    teacher,
                    qid,
                    e["payload"],
                    turn,
                    attempts,
                )


def is_misconception_miss(a: Answer) -> bool:
    """A scored misconception probe that was missed (no claim) or answered unfaithfully."""
    p = a.payload
    if not (p.get("scored") and p.get("expected_misconception")):
        return False
    return p.get("n_claims", 0) == 0 or not p.get("as_taught")


def is_verifier_fallback(a: Answer) -> bool:
    """Fractions answer whose final reply is the verifier fallback (not a guard's safe line)."""
    if "fractions" not in a.run or not a.turn.get("fallback_used"):
        return False
    return any(not c["passed"] for att in a.attempts for c in att.get("checks", []))


def _short(text: str) -> str:
    text = " ".join(text.split())
    return text if len(text) <= TEXT_CAP else text[: TEXT_CAP - 3] + "..."


def blocked_lines(a: Answer) -> list[str]:
    out = []
    for att in a.attempts:
        for c in att.get("checks", []):
            if not c["passed"]:
                kinds = ",".join(c["failures"])
                out.append(f"a{att['attempt']} blocked [{kinds}]: {_short(c['text'])}")
    return out


def example(a: Answer, with_drafts: bool) -> list[str]:
    lines = [f"- `{a.key}`", f"  - final: {_short(a.payload.get('gi_text', ''))}"]
    if with_drafts:
        lines += [
            f"  - draft a{att['attempt']}: {_short(att.get('raw_text', ''))}" for att in a.attempts
        ]
    lines += [f"  - {b}" for b in blocked_lines(a)]
    return lines


def section(
    title: str,
    classes: dict[str, str],
    labelled: list[tuple[Answer, str]],
    with_drafts: bool,
    notes: list[str],
) -> list[str]:
    runs = sorted({a.pack_seed for a, _ in labelled})
    out = [
        f"## {title}",
        "",
        "| Class | " + " | ".join(runs) + " | Total |",
        "|---|" + "---|" * (len(runs) + 1),
    ]
    table: dict[str, Counter[str]] = defaultdict(Counter)
    for a, cls in labelled:
        table[cls][a.pack_seed] += 1
    for cls, desc in classes.items():
        row = [str(table[cls][r]) for r in runs]
        out.append(f"| {cls}: {desc} | " + " | ".join(row) + f" | {sum(table[cls].values())} |")
    totals = [str(sum(1 for a, _ in labelled if a.pack_seed == r)) for r in runs]
    out += [f"| Total | {' | '.join(totals)} | {len(labelled)} |", ""]
    out += [f"- {n}" for n in notes] + [""]
    for cls in classes:
        picked = [a for a, c in labelled if c == cls][:EXAMPLES_PER_CLASS]
        if not picked:
            continue
        out += [f"### {cls}", ""]
        for a in picked:
            out += example(a, with_drafts)
        out.append("")
    return out


def join(selected: list[Answer], labels: dict[str, str], what: str) -> list[tuple[Answer, str]]:
    keys = {a.key for a in selected}
    missing = sorted(keys - labels.keys())
    extra = sorted(labels.keys() - keys)
    if missing or extra:
        raise ValueError(f"{what}: unlabelled {missing[:5]}, labels with no answer {extra[:5]}")
    return [(a, labels[a.key]) for a in selected]


def diagnose(root: Path) -> str:
    labels = yaml.safe_load((root / "diagnosis" / "labels.yaml").read_text(encoding="utf-8"))
    answers = list(iter_answers(root))
    misses = join(
        [a for a in answers if is_misconception_miss(a)], labels["misconception"], "misconception"
    )
    fallbacks = join(
        [a for a in answers if is_verifier_fallback(a)], labels["fallback"], "fallback"
    )
    out = [
        "# Diagnosis of the leakage run (GI-voice-v1.2-fix2, seeds 7 and 11)",
        "",
        "Built by models/voice/eval/leak_diagnosis.py from the saved event logs and the hand "
        "labels in diagnosis/labels.yaml. No API calls. Examples show the final reply, "
        "the drafts (1a) and every blocked sentence with the failing check.",
        "",
    ]
    notes = labels.get("notes", {})
    out += section(
        "1a. Missed or unfaithful misconception probes",
        labels["classes"]["misconception"],
        misses,
        True,
        notes.get("misconception", []),
    )
    out += section(
        "1b. Fractions verifier fallbacks, by what was blocked",
        labels["classes"]["fallback"],
        fallbacks,
        False,
        notes.get("fallback", []),
    )
    return "\n".join(out) + "\n"


_CELL = re.compile(r"(\d+\.\d)% \((\d+)/(\d+)\)")


def annotate_report(
    text: str, columns: tuple[str, ...] = ("Faithfulness", "Misconception recall")
) -> str:
    """Add a Wilson interval to every k/n cell of the named columns of each markdown table."""
    out, header = [], None
    for line in text.splitlines():
        if line.startswith("| ") and "---" not in line and header is None:
            header = [c.strip() for c in line.strip("|").split("|")]
        elif not line.startswith("|"):
            header = None
        if (
            header
            and line.startswith("| ")
            and "---" not in line
            and not line.startswith("| " + header[0] + " |")
        ):
            cells = line.strip().strip("|").split("|")
            for i, name in enumerate(header):
                if name in columns and i < len(cells) and "CI" not in cells[i]:
                    cells[i] = _CELL.sub(lambda m: rate_cell(int(m[2]), int(m[3])), cells[i])
            line = "|" + "|".join(cells) + "|"
        out.append(line)
    return "\n".join(out) + ("\n" if text.endswith("\n") else "")


def _write(path: Path, text: str) -> None:
    with path.open("w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("root", type=Path)
    ap.add_argument("--report", action="store_true", help="also add Wilson intervals to report.md")
    args = ap.parse_args()
    _write(args.root / "diagnosis" / "diagnosis.md", diagnose(args.root))
    if args.report:
        report = args.root / "report.md"
        _write(report, annotate_report(report.read_text(encoding="utf-8")))


if __name__ == "__main__":
    main()
