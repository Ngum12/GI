"""Phase 1B CPU baseline, generation stage (runs on the VPS next to llama-server).

Each case goes through the real local voice path: LLM wrapper -> llama.cpp -> alignment. It
records the raw reply, the aligned draft and latency. A second pass forces exactly 20 output
tokens per reply to measure comparable latency. No API calls: only the voice role is routed.

Usage: python -m models.voice.eval.baseline --url http://127.0.0.1:8090 --model qwen3-0.6b
       --quant Q4_K_M --out results.jsonl
The fine-tuned voice: add --prompt finetuned (its short system prompt and training layout).
"""

from __future__ import annotations

import argparse
import json
import statistics
import time
from pathlib import Path

from gi_engine import config as engine_config
from gi_engine.clock import FakeClock
from gi_engine.events import EventKind, EventLog
from gi_engine.llm import (
    LLM,
    LlamaCppTransport,
    LLMError,
    LLMRequest,
    LLMResponse,
    Role,
    RoutedTransport,
)
from gi_engine.locales import Locales
from gi_engine.rng import IdFactory, make_rng
from gi_engine.store.memory import InMemoryStore
from gi_engine.voice import LocalVoiceBackend, local_voice_backend
from gi_engine.voice import config as voice_config
from gi_engine.voice.prompt import local_prompt
from models.voice.eval.cases import CASES_FILE, T0, load_cases
from models.voice.finetune.runtime_prompt import RuntimePrompt

FORCED_TOKENS = 20
LATENCY_REPEATS = 2  # forced-length passes over the cases


class NoApi:
    """Default route: this stage must never reach an API model."""

    def send(self, request: LLMRequest) -> LLMResponse:
        raise LLMError(f"no API in the baseline generation stage (role {request.role})")


def _llm(url: str, events: EventLog, sampling: dict | None = None) -> LLM:
    transport = RoutedTransport(NoApi(), {Role.VOICE: LlamaCppTransport(url, sampling=sampling)})
    return LLM(transport, events, {r: "none" for r in Role})


def backend_meta(locales: Locales) -> list[str]:
    """The not-taught lines, which alignment reads as meta sentences (as local_voice_backend)."""
    return [locales.text(lang, voice_config.NOT_TAUGHT_KEY) for lang in ("en", "fr")]


def pct(values: list[float], q: float) -> float:
    s = sorted(values)
    return s[min(len(s) - 1, round(q * (len(s) - 1)))]


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--url", required=True)
    ap.add_argument("--model", required=True)
    ap.add_argument("--quant", required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument(
        "--char-map",
        default="",
        help="for a tokenizer that cannot encode a character: 'a:b,...' replaced in the system "
        "prompt (CroissantLLMChat cannot encode the ŋ of Keyoŋe)",
    )
    ap.add_argument("--prompt", choices=("persona", "finetuned"), default="persona")
    ap.add_argument("--cases", type=Path, default=CASES_FILE)
    args = ap.parse_args()

    locales = Locales()
    events = EventLog(InMemoryStore(), FakeClock(T0), IdFactory(make_rng(11, "ids")))
    env = {engine_config.LOCAL_VOICE_MODEL_ENV: f"{args.model}-{args.quant}"}
    backend = local_voice_backend(_llm(args.url, events), locales, env)
    prompt_of = local_prompt
    if args.prompt == "finetuned":
        runtime = RuntimePrompt(locales)
        backend._generator.system = runtime.system
        backend = LocalVoiceBackend(
            backend._generator,
            locales.stopwords(),
            backend_meta(locales),
            locales.question_markers(),
            prompt=runtime,
        )
        prompt_of = runtime
    for pair in filter(None, args.char_map.split(",")):
        src, dst = pair.split(":")
        backend._generator.system = backend._generator.system.replace(src, dst)
    cases = load_cases(args.cases)
    rows = []

    # warm-up: loads the model pages and caches the fixed system prompt
    backend.generate(cases[0].request)

    for case in cases:
        start = time.perf_counter()
        draft = backend.generate(case.request)
        wall_ms = (time.perf_counter() - start) * 1000
        call = events.all(kind=EventKind.LLM_CALL)[-1].payload
        rows.append(
            {
                "kind": "reply",
                "model": args.model,
                "quant": args.quant,
                "case": case.id,
                "scenario": case.scenario,
                "language": case.language,
                "age": case.age,
                "mode": case.request.mode.value,
                "prompt": prompt_of(case.request),
                "raw_text": draft.raw_text,
                "guard": draft.guard,
                "sentences": [s.model_dump(mode="json") for s in draft.sentences],
                "wall_ms": round(wall_ms, 1),
                "input_tokens": call["input_tokens"],
                "output_tokens": call["output_tokens"],
            }
        )

    sampling = {**engine_config.LOCAL_LLM_SAMPLING, "ignore_eos": True}
    forced = _llm(args.url, events, sampling)
    system = backend._generator.system  # the same fixed persona as the replies above
    lat = []
    for _ in range(LATENCY_REPEATS):
        for case in cases:
            start = time.perf_counter()
            res = forced.text(
                Role.VOICE,
                system=system,
                messages=[("user", prompt_of(case.request))],
                max_tokens=FORCED_TOKENS,
                model=f"{args.model}-{args.quant}",
            )
            lat.append((time.perf_counter() - start) * 1000)
            assert res.response.output_tokens == FORCED_TOKENS, res.response.output_tokens
    rows.append(
        {
            "kind": "latency20",
            "model": args.model,
            "quant": args.quant,
            "n": len(lat),
            "p50_ms": round(statistics.median(lat), 1),
            "p95_ms": round(pct(lat, 0.95), 1),
            "max_ms": round(max(lat), 1),
        }
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("a", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(json.dumps(rows[-1]))


if __name__ == "__main__":
    main()
