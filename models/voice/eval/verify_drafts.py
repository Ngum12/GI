"""Phase 1B CPU baseline, verify stage: the existing Verifier, with the Haiku verify model, on
every recorded local draft. Calls are recorded to a cassette and replayed on reruns, so the
API is paid once. Usage: python -m models.voice.eval.verify_drafts --results r.jsonl --out v.jsonl
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from gi_engine.clock import FakeClock
from gi_engine.events import EventKind, EventLog
from gi_engine.llm import LLM, AnthropicTransport, Cassette, ExtendTransport, Role
from gi_engine.locales import Locales
from gi_engine.rng import IdFactory, make_rng
from gi_engine.sim.metrics import load_prices
from gi_engine.store.memory import InMemoryStore
from gi_engine.voice import Draft, Sentence, SentenceType, Verifier
from models.voice.eval.cases import CASES_FILE, T0, load_cases

VERIFY_MODEL = "claude-haiku-5-5"  # decided: Haiku only for this baseline
CASSETTE = Path("data/cassettes/voice_baseline/verify_haiku.json")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--cases", type=Path, default=CASES_FILE)
    args = ap.parse_args()

    events = EventLog(InMemoryStore(), FakeClock(T0), IdFactory(make_rng(11, "ids")))
    transport = ExtendTransport(AnthropicTransport(), Cassette(CASSETTE), frozenset({Role.VERIFY}))
    llm = LLM(transport, events, {r: VERIFY_MODEL for r in Role})
    locales = Locales()
    verifier = Verifier(
        llm,
        locales.stopwords(),
        locales.hedge_words(),
        [locales.text(lang, "not_taught") for lang in ("en", "fr")],
        locales.vocabulary(),
        locales.question_markers(),
    )
    cases = {c.id: c for c in load_cases(args.cases)}
    rows = [json.loads(line) for line in args.results.read_text(encoding="utf-8").splitlines()]
    with args.out.open("w", encoding="utf-8") as out:
        for row in rows:
            if row["kind"] != "reply":
                continue
            draft = Draft(
                sentences=[Sentence(**s) for s in row["sentences"]],
                backend="local",
                model=f"{row['model']}-{row['quant']}",
                raw_text=row["raw_text"],
            )
            checks = verifier.check(draft, cases[row["case"]].request)
            claims = [c for c in checks if c.type == SentenceType.CLAIM]
            out.write(
                json.dumps(
                    {
                        "model": row["model"],
                        "quant": row["quant"],
                        "case": row["case"],
                        "claims": len(claims),
                        "claims_blocked": sum(not c.passed for c in claims),
                        "sentences_blocked": sum(not c.passed for c in checks),
                        "checks": [c.model_dump(mode="json") for c in checks],
                    },
                    ensure_ascii=False,
                )
                + "\n"
            )
    calls = [e.payload for e in events.all(kind=EventKind.LLM_CALL)]
    price = load_prices().get(VERIFY_MODEL)
    tin = sum(c["input_tokens"] for c in calls)
    tout = sum(c["output_tokens"] for c in calls)
    cost = (tin * price[0] + tout * price[1]) / 1e6 if price else None
    print(
        json.dumps(
            {
                "verify_calls": len(calls),
                "live_calls": transport.live_calls,
                "input_tokens": tin,
                "output_tokens": tout,
                "usd_if_all_live": round(cost, 4) if cost is not None else "price unknown",
            }
        )
    )


if __name__ == "__main__":
    main()
