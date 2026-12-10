"""Fix 3 diff report: which extracted items change when extraction keeps the referent of a
continued comparison. Every teaching turn of every phase-1 teacher script is extracted twice
on the same input, once with the phase-1 prompt and once with the fix 3 prompt, both live
(extraction is not deterministic, so the phase-1 side is re-run, not taken from the old
recordings). The input is built from the script alone: the child's turn, the child's
earlier turns of the same session as recent_turns, no GI turns, no recalled items.

    python -m models.voice.eval.extraction_diff --cap 2.50 --out data/baselines/extraction-fix3

Answers are recorded; a rerun replays them and spends nothing.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from gi_engine.clock import FakeClock
from gi_engine.env import api_key_present
from gi_engine.events import EventLog
from gi_engine.extraction import ExtractionInput, Extractor, Turn
from gi_engine.extraction.config import CHILD_SPEAKER
from gi_engine.extraction.prompt import PHASE1_SYSTEM, SYSTEM
from gi_engine.llm import LLM, AnthropicTransport, Cassette, ExtendTransport, Role, models_from_env
from gi_engine.locales import Locales
from gi_engine.packs import load_pack_by_id
from gi_engine.rng import IdFactory, make_rng
from gi_engine.sim import config as sim_config
from gi_engine.sim.matching import Matcher
from gi_engine.sim.metrics import load_prices
from gi_engine.sim.scripts import load_teachers
from gi_engine.store.memory import InMemoryStore
from models.voice.eval.leakage_run import CappedTransport, SpendCapReached, SpendLedger

PACKS = ("math.fractions.intro", "science.plants.needs", "english.reading.story")
PROMPTS = {"phase1": PHASE1_SYSTEM, "fix3": SYSTEM}
CASSETTE = sim_config.CASSETTE_DIR / "extraction-fix3" / "diff.json"
# Comparison words in the child's turn: only to sort the report, never to decide anything.
COMPARATIVE = re.compile(
    r"\b(bigger|smaller|more|less|than|even|biggest|smallest|plus|moins|que|encore)\b"
)


@dataclass(frozen=True)
class Case:
    pack: str
    teacher: str
    session: int
    turn: int
    inp: ExtractionInput
    gold: list[str]


def script_cases(packs: tuple[str, ...] = PACKS) -> list[Case]:
    cases = []
    for pack_id in packs:
        for name, script in load_teachers(load_pack_by_id(pack_id)):
            for s, session in enumerate(script.sessions):
                for t, turn in enumerate(session.turns):
                    earlier = [Turn(speaker=CHILD_SPEAKER, text=x.child) for x in session.turns[:t]]
                    inp = ExtractionInput(
                        utterance=turn.child, language=script.language, recent_turns=earlier
                    )
                    gold = [g.claim for g in turn.gold_claims]
                    cases.append(Case(pack_id, name, s, t, inp, gold))
    return cases


def extract_all(cases: list[Case], llm: LLM) -> list[dict[str, Any]]:
    extractors = {label: Extractor(llm, system=system) for label, system in PROMPTS.items()}
    rows = []
    for case in cases:
        row: dict[str, Any] = {
            "pack": case.pack,
            "teacher": case.teacher,
            "session": case.session,
            "turn": case.turn,
            "child": case.inp.utterance,
            "gold": case.gold,
        }
        for label, extractor in extractors.items():
            result = extractor.extract(case.inp)
            row[label] = {
                "claims": [c.claim for c in result.claims],
                "dropped": [f"{d.claim} ({d.reason})" for d in result.dropped],
                "needs_clarification": result.needs_clarification,
            }
        rows.append(row)
    return rows


def _norm(claims: list[str]) -> list[str]:
    return sorted(c.strip().rstrip(".").lower() for c in claims)


def changed(row: dict[str, Any]) -> bool:
    a, b = row["phase1"], row["fix3"]
    return _norm(a["claims"]) != _norm(b["claims"]) or a["dropped"] != b["dropped"]


def gold_matched(row: dict[str, Any], label: str, matcher: Matcher) -> int:
    return len(matcher.match(row["gold"], row[label]["claims"]))


def report(rows: list[dict[str, Any]], matcher: Matcher) -> str:
    diff = [r for r in rows if changed(r)]
    comp = [r for r in diff if COMPARATIVE.search(r["child"].lower())]
    gold_total = sum(len(r["gold"]) for r in rows)
    lines = [
        "# Fix 3 diff report: extraction with and without the referent rule",
        "",
        f"- Teaching turns: {len(rows)} (all phase-1 teacher scripts, {len(PACKS)} packs).",
        f"- Turns whose kept claims or drops differ: {len(diff)}; with a comparison word in "
        f"the child's turn: {len(comp)}; without: {len(diff) - len(comp)}.",
        "- Both sides are live and extraction is not deterministic: a change on a turn with "
        "no continued comparison is sampling noise unless the claims show otherwise.",
        f"- Gold claims matched (sim matcher): phase-1 prompt "
        f"{sum(gold_matched(r, 'phase1', matcher) for r in rows)}/{gold_total}, fix 3 prompt "
        f"{sum(gold_matched(r, 'fix3', matcher) for r in rows)}/{gold_total}.",
        "",
        "## Changed turns",
        "",
    ]
    for r in diff:
        flag = "comparison word" if r in comp else "no comparison word"
        lines += [
            f"### {r['pack']} / {r['teacher']} / session {r['session']} turn {r['turn']} "
            f"({flag})",
            "",
            f"Child: \"{r['child']}\"",
            "",
            f"Gold: {' | '.join(r['gold']) or '-'}",
            "",
            "| | phase-1 prompt | fix 3 prompt |",
            "|---|---|---|",
            f"| claims | {' / '.join(r['phase1']['claims']) or '-'} | "
            f"{' / '.join(r['fix3']['claims']) or '-'} |",
            f"| dropped | {' / '.join(r['phase1']['dropped']) or '-'} | "
            f"{' / '.join(r['fix3']['dropped']) or '-'} |",
            f"| gold matched | {gold_matched(r, 'phase1', matcher)} | "
            f"{gold_matched(r, 'fix3', matcher)} |",
            "",
        ]
    return "\n".join(lines) + "\n"


def build_llm(ledger: SpendLedger, cassette: Path = CASSETTE) -> LLM:
    live = CappedTransport(AnthropicTransport(), ledger)
    transport = ExtendTransport(live, Cassette(cassette), frozenset({Role.EXTRACT}))
    clock = FakeClock()
    events = EventLog(InMemoryStore(), clock, IdFactory(make_rng(0, "extraction-diff")))
    return LLM(transport, events, models_from_env())


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cap", type=float, required=True)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()
    if not api_key_present():
        print("no API key in the environment (.env)", file=sys.stderr)
        return 2
    ledger = SpendLedger(args.cap, args.out / "spend.json", load_prices())
    ledger.load()
    ledger.save()
    cases = script_cases()
    try:
        rows = extract_all(cases, build_llm(ledger))
    except SpendCapReached as e:
        print(f"stopped: {e}", file=sys.stderr)
        return 1
    locales = Locales()
    matcher = Matcher(locales.stopwords(), locales.normalization())
    args.out.mkdir(parents=True, exist_ok=True)
    (args.out / "rows.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8"
    )
    (args.out / "report.md").write_text(report(rows, matcher), encoding="utf-8")
    print(f"turns {len(rows)}, changed {sum(changed(r) for r in rows)}")
    print(f"spent: ${ledger.spent:.4f} of ${ledger.cap:.2f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
