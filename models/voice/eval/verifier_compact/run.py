"""Compact verifier experiment: the current verify format (twice: the model's own run-to-run
noise) and the compact format, live, on the same items: every draft of the v1.3 and
v1.2-on-v1.3 evaluations (baseline, heldout, heldout-v2/v3/v4, closing-fresh-2) plus the four
labelled reasoning cases. Spend ledger from the priced llm_call events; stops before the cap.
Live API calls (2026-12-11: 543 verify calls, $0.065). Results kept in results/.
Usage (from the repo root): python -m models.voice.eval.verifier_compact.run OUT_DIR
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from gi_engine.clock import FakeClock
from gi_engine.env import key_status
from gi_engine.events import EventKind, EventLog
from gi_engine.llm import LLM, AnthropicTransport, Role
from gi_engine.locales import Locales
from gi_engine.rng import IdFactory, make_rng
from gi_engine.sim.metrics import call_cost, load_prices
from gi_engine.store.memory import InMemoryStore
from gi_engine.voice import Draft, Sentence, Verifier
from models.voice.eval.cases import T0, load_cases
from tests.voice.reasoning_cases import CASES as REASONING
from tests.voice.reasoning_cases import run_case

CAP_USD = 0.95
VERIFY_MODEL = "claude-haiku-5-5"
RUNS = Path("data/baselines/voice-1b-ft-v13")
SETS = {
    "baseline": Path("models/voice/eval/baseline_cases.yaml"),
    "heldout": Path("models/voice/eval/heldout_cases.yaml"),
    "heldout-v2": Path("data/eval/heldout-v2/cases.yaml"),
    "heldout-v3": Path("data/eval/heldout-v3/cases.yaml"),
    "heldout-v4": Path("data/eval/heldout-v4/cases.yaml"),
    "closing-fresh-2": Path("data/eval/closing-fresh-2/cases.yaml"),
}
FORMATS = ("current", "compact", "current_again")

out_dir = Path(sys.argv[1])
out_dir.mkdir(parents=True, exist_ok=True)
print(key_status())
prices = load_prices()
transport = AnthropicTransport()
locales = Locales()


def verifier(compact: bool) -> tuple[Verifier, EventLog]:
    events = EventLog(InMemoryStore(), FakeClock(T0), IdFactory(make_rng(11, "ids")))
    llm = LLM(transport, events, {r: VERIFY_MODEL for r in Role})
    v = Verifier(
        llm,
        locales.stopwords(),
        locales.hedge_words(),
        [locales.text(lang, "not_taught") for lang in ("en", "fr")],
        locales.vocabulary(),
        locales.question_markers(),
        compact=compact,
    )
    return v, events


judges = {f: verifier(f == "compact") for f in FORMATS}


def spent() -> float:
    total = 0.0
    for _, events in judges.values():
        for e in events.all(kind=EventKind.LLM_CALL):
            total += call_cost(e, prices) or 0.0
    return total


items = []
for name, cases_path in SETS.items():
    cases = {c.id: c for c in load_cases(cases_path)}
    for model in ("v13", "v12on13"):
        for line in (RUNS / f"{model}-{name}.jsonl").read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            if row["kind"] == "reply":
                items.append((f"{model}/{name}/{row['case']}", row, cases[row["case"]].request))
print("draft items", len(items), "+ reasoning cases", len(REASONING))

rows = []
stopped = None
for i, (key, row, req) in enumerate(items):
    if spent() > CAP_USD:
        stopped = key
        break
    draft = Draft(
        sentences=[Sentence(**s) for s in row["sentences"]],
        backend="local",
        model=f"{row['model']}-{row['quant']}",
        raw_text=row["raw_text"],
    )
    order = FORMATS if i % 2 == 0 else ("compact", "current", "current_again")
    got = {}
    for f in order:
        v, _ = judges[f]
        t0 = time.perf_counter()
        checks = v.check(draft.model_copy(deep=True), req)
        got[f] = {
            "ms": (time.perf_counter() - t0) * 1000,
            "checks": [
                {"text": c.text, "type": c.type, "passed": c.passed, "failures": c.failures}
                for c in checks
            ],
        }
    rows.append({"item": key, **got})
    if i % 20 == 0:
        print(i, key, f"spent ${spent():.4f}", flush=True)

reasoning = []
if stopped is None:
    for case in REASONING:
        res = {"case": case.name, "expected_pass": case.passes}
        for f in FORMATS:
            res[f] = run_case(judges[f][0], case).passed
        reasoning.append(res)

calls = {
    f: [e.payload for e in events.all(kind=EventKind.LLM_CALL)] for f, (_, events) in judges.items()
}
(out_dir / "rows.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1), "utf-8")
(out_dir / "reasoning.json").write_text(json.dumps(reasoning, indent=1), "utf-8")
(out_dir / "calls.json").write_text(json.dumps(calls, ensure_ascii=False, indent=1), "utf-8")
print("items", len(rows), "stopped at", stopped, "spent", round(spent(), 4))
