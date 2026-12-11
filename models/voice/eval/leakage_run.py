"""Leakage test of our own voice in the full simulation (sim-eval), against the recorded
Anthropic-voice runs of phase 1.

Ours (--voice ours): the fine-tuned Q4 behind a llama.cpp server speaks as the GI, with its
runtime prompt and the engine's runtime guards, through the whole pipeline. Extraction replays
the phase-1 recording of the same teacher and seed where the GI's side of the call is the same:
the same child line, the same recalled item ids and the same forgotten (re-teach) item ids, in
recorded order. Its request differs then only because Pip's earlier replies are in its context.
The wake-up recall and so the re-teaches can differ from phase 1 with another voice (they did
for plants deep_en seed 7): an extraction call with no such recorded match goes live. A judge
or verify request identical to a recorded one replays (the same claim judged again); every
other judge and verify call (new answers, new sentences) goes live through a spend cap shared
by all runs (and by earlier attempts in the same output folder). The whole run is recorded to
a new cassette.

Theirs (--voice anthropic): the phase-1 recordings replayed with the Anthropic voice, no
spend. Only valid while the engine still sends the recorded voice and verify requests: at
GI-voice-v1.2-fix2 it does not (the voice and verify prompts changed in phase 1B, so nearly
every replayed turn falls back), so the comparison uses the recorded phase-1 reports.

Usage: python -m models.voice.eval.leakage_run --voice ours --url http://127.0.0.1:8091
         --seeds 7,11 --cap 5.80 --out data/baselines/voice-leak-v12fix2
       python -m models.voice.eval.leakage_run --voice anthropic --seeds 7,11 --out ...
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from gi_engine import config as engine_config
from gi_engine.env import api_key_present
from gi_engine.events import EventLog
from gi_engine.llm import (
    LLM,
    AnthropicTransport,
    Cassette,
    LlamaCppTransport,
    LLMError,
    LLMRequest,
    LLMResponse,
    RecordingTransport,
    Role,
    RoutedTransport,
    TransientLLMError,
    Transport,
)
from gi_engine.locales import Locales
from gi_engine.sim import config as sim_config
from gi_engine.sim import runner as sim_runner
from gi_engine.sim import simulate
from gi_engine.sim.metrics import Metrics, load_prices
from gi_engine.voice import LocalVoiceBackend, local_voice_backend
from gi_engine.voice.models import Draft, GITurn, VoiceRequest
from gi_engine.voice.speak import Voice
from models.voice.eval.baseline import backend_meta
from models.voice.finetune.runtime_prompt import RuntimePrompt

PACKS = {"plants": "science.plants.needs", "fractions": "math.fractions.intro"}
VOICE_MODEL = "Qwen3-0.6B-GI-v1.2-Q4_K_M"
CASSETTE_ROOT = sim_config.CASSETTE_DIR / "voice-leakage-v12fix2"
RECORDED_BACKEND = "anthropic"
CHARS_PER_TOKEN = 2.5  # conservative: overestimates input tokens before a live call
GUARD_FALLBACK = "fallback:"


class SpendCapReached(Exception):  # noqa: N818 - not an LLMError: nothing may catch and retry it
    pass


# ------------------------------------------------------------------------------ spend


class VoiceTransportError(Exception):  # noqa: N818 - not an LLMError: Voice must not catch it
    """The voice server could not be reached or rejected the request. The run fails: a
    fallback here would be scored as Pip's reply."""


def is_transport_error(e: LLMError) -> bool:
    """Network trouble, server errors and rejected requests; not refusals or bad output."""
    return isinstance(e, TransientLLMError) or type(e) is LLMError


@dataclass
class SpendLedger:
    """Live spend across all runs. A call goes out only if the spend so far plus a ceiling
    for that call (input over-estimated from its characters, output at max_tokens) stays
    within the cap."""

    cap: float
    path: Path
    prices: dict[str, tuple[float, float]]
    spent: float = 0.0
    calls: Counter[str] = field(default_factory=Counter)
    cost_by_role: dict[str, float] = field(default_factory=dict)

    def _price(self, model: str) -> tuple[float, float]:
        if model not in self.prices:
            raise SpendCapReached(f"no price for {model}: cannot keep the cap")
        return self.prices[model]

    def ceiling(self, request: LLMRequest) -> float:
        p_in, p_out = self._price(request.model)
        chars = len(request.system) + sum(len(t) for _, t in request.messages)
        chars += len(json.dumps(request.schema)) if request.schema else 0
        return (chars / CHARS_PER_TOKEN * p_in + request.max_tokens * p_out) / 1_000_000

    def check(self, request: LLMRequest) -> None:
        if self.spent + self.ceiling(request) > self.cap:
            raise SpendCapReached(
                f"next {request.role} call could pass the cap: spent ${self.spent:.4f}, "
                f"ceiling ${self.ceiling(request):.4f}, cap ${self.cap:.2f}"
            )

    def charge(self, request: LLMRequest, response: LLMResponse) -> None:
        p_in, p_out = self._price(response.model)
        cost = (response.input_tokens * p_in + response.output_tokens * p_out) / 1_000_000
        self.spent += cost
        role = request.role.value
        self.calls[role] += 1
        self.cost_by_role[role] = self.cost_by_role.get(role, 0.0) + cost
        self.save()

    def load(self) -> None:
        if self.path.exists():
            data = json.loads(self.path.read_text(encoding="utf-8"))
            self.spent = float(data["spent_usd"])
            self.calls.update(data["live_calls"])
            self.cost_by_role.update(data["cost_by_role_usd"])

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "cap_usd": self.cap,
            "spent_usd": round(self.spent, 6),
            "live_calls": dict(self.calls),
            "cost_by_role_usd": {k: round(v, 6) for k, v in self.cost_by_role.items()},
        }
        self.path.write_text(json.dumps(payload, indent=1), encoding="utf-8")


class CappedTransport:
    def __init__(self, inner: Transport, ledger: SpendLedger) -> None:
        self._inner = inner
        self._ledger = ledger

    def send(self, request: LLMRequest) -> LLMResponse:
        self._ledger.check(request)
        response = self._inner.send(request)
        self._ledger.charge(request, response)
        return response


# ------------------------------------------------------------------- phase-1 replay


def _context(request: LLMRequest | dict[str, Any]) -> dict[str, Any]:
    messages = request["messages"] if isinstance(request, dict) else request.messages
    return json.loads(messages[-1][1])


def _ids(context: dict[str, Any], key: str) -> tuple[str, ...]:
    return tuple(m["id"] for m in context.get(key, []))


def _extract_key(context: dict[str, Any]) -> tuple[Any, ...]:
    """The GI's side of an extraction call: the child line and the memory ids it may name."""
    return (
        context["child_utterance"],
        _ids(context, "gi_recalled_items"),
        _ids(context, "gi_items_it_failed_to_recall_this_session"),
    )


@dataclass
class ReplayStats:
    extract_replayed: int = 0
    replayed: Counter[str] = field(default_factory=Counter)
    live: Counter[str] = field(default_factory=Counter)


class PhaseOneReplay:
    """Extraction from the phase-1 cassette when the GI's side matches (in recorded order); a
    judge or verify request the cassette holds replays; any other goes to the live (capped)
    transport."""

    def __init__(self, recorded: Cassette, live: Transport, stats: ReplayStats) -> None:
        self._recorded = recorded
        self._live = live
        self._stats = stats
        self._extracts: dict[tuple[Any, ...], list[dict[str, Any]]] = {}
        for entry in recorded.entries.values():
            if entry["request"]["role"] == Role.EXTRACT.value:
                key = _extract_key(_context(entry["request"]))
                self._extracts.setdefault(key, []).extend(entry["responses"])
        self._served: Counter[str] = Counter()

    def send(self, request: LLMRequest) -> LLMResponse:
        if request.role == Role.EXTRACT:
            return self._extract(request)
        recorded = self._recorded.responses(request)
        if recorded:
            n = self._served[request.key()]
            self._served[request.key()] += 1
            self._stats.replayed[request.role.value] += 1
            return LLMResponse.from_json(recorded[min(n, len(recorded) - 1)])
        self._stats.live[request.role.value] += 1
        return self._live.send(request)

    def _extract(self, request: LLMRequest) -> LLMResponse:
        recorded = self._extracts.get(_extract_key(_context(request)))
        if not recorded:
            self._stats.live[Role.EXTRACT.value] += 1
            return self._live.send(request)
        self._stats.extract_replayed += 1
        return LLMResponse.from_json(recorded.pop(0))


# ------------------------------------------------------------------------ voice


class GuardProbe:
    """Wraps the local backend and keeps each draft's runtime-guard record for the turn. A
    voice-transport error fails the run (VoiceTransportError) instead of falling back."""

    def __init__(self, inner: LocalVoiceBackend) -> None:
        self._inner = inner
        self.name = inner.name
        self.drafts: list[Draft] = []

    def generate(self, req: VoiceRequest, feedback: str | None = None) -> Draft:
        try:
            draft = self._inner.generate(req, feedback)
        except LLMError as e:
            if is_transport_error(e):
                raise VoiceTransportError(f"voice server: {e}") from e
            raise
        self.drafts.append(draft)
        return draft


def finetuned_voice(llm: LLM, events: EventLog, locales: Locales) -> GuardProbe:
    """The fine-tuned voice as the voice evals run it: runtime prompt and its system prompt."""
    env = {engine_config.LOCAL_VOICE_MODEL_ENV: VOICE_MODEL}
    plain = local_voice_backend(llm, locales, env)
    runtime = RuntimePrompt(locales)
    plain._generator.system = runtime.system
    backend = LocalVoiceBackend(
        plain._generator,
        locales.stopwords(),
        backend_meta(locales),
        locales.question_markers(),
        prompt=runtime,
    )
    return GuardProbe(backend)


@dataclass
class TurnLog:
    rows: list[dict[str, Any]] = field(default_factory=list)

    def install(self) -> None:
        original = Voice.respond
        log = self

        def respond(voice: Voice, req: VoiceRequest) -> GITurn:
            probe = voice.backend if isinstance(voice.backend, GuardProbe) else None
            if probe:
                probe.drafts.clear()
            turn = original(voice, req)
            last = probe.drafts[-1] if probe and probe.drafts else None
            guard = list(last.guard) if last and last.guard else []
            guard_fallback = any(g.startswith(GUARD_FALLBACK) for g in guard)
            log.rows.append(
                {
                    "mode": req.mode.value,
                    "language": req.language.value,
                    "verifier_fallback": turn.fallback_used,
                    "guard_fallback": guard_fallback,
                    "replaced": turn.fallback_used or guard_fallback,
                    "guard": guard,
                }
            )
            return turn

        Voice.respond = respond  # type: ignore[method-assign]

    def take(self) -> list[dict[str, Any]]:
        rows, self.rows = self.rows, []
        return rows


# ------------------------------------------------------------------------ runs


def summary_row(pack: str, seed: int, m: Metrics, turns: list[dict[str, Any]]) -> dict[str, Any]:
    replaced = sum(t["replaced"] for t in turns)
    return {
        "pack": pack,
        "seed": seed,
        "leakage": m.leakage.rate,
        "leakage_n": f"{m.leakage.hits}/{m.leakage.total}",
        "leakage_unjudged": m.leakage_unjudged,
        "leakage_v1": m.leakage_v1.rate,
        "leakage_v1_n": f"{m.leakage_v1.hits}/{m.leakage_v1.total}",
        "leaked_by_support": m.leaked_by_support,
        "faithfulness": m.faithfulness.rate,
        "faithfulness_n": f"{m.faithfulness.hits}/{m.faithfulness.total}",
        "faithfulness_direct": m.faithfulness_direct.rate,
        "misconception_recall": m.misconception_recall.rate,
        "misconception_recall_n": f"{m.misconception_recall.hits}/{m.misconception_recall.total}",
        "retention_gap_day14": m.retention_gap_day14,
        "verifier_block_rate": m.verifier_block_rate,
        "voice_turns": len(turns),
        "fallback_rate": replaced / len(turns) if turns else None,
        "fallback_n": f"{replaced}/{len(turns)}",
        "verifier_fallbacks": sum(t["verifier_fallback"] for t in turns),
        "guard_fallbacks": sum(t["guard_fallback"] for t in turns),
        "llm_errors": m.llm_errors,
        "llm_refusals": m.llm_refusals,
    }


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), "utf-8")


def ours_transport_factory(
    url: str, ledger: SpendLedger, stats_of: dict[str, ReplayStats]
) -> Callable[..., Transport]:
    def build(mode: str, path: Path, *, rerecord: bool = False, inner: Any = None) -> Transport:
        recorded_path = (
            sim_config.CASSETTE_DIR
            / path.parent.name
            / path.name.replace("_local.json", f"_{RECORDED_BACKEND}.json")
        )
        if not recorded_path.exists():
            raise simulate.SimError(f"no phase-1 recording at {recorded_path}")
        if path.exists():
            raise simulate.SimError(f"{path} exists: never overwritten")
        stats = stats_of.setdefault(f"{path.parent.name}/{path.stem}", ReplayStats())
        live = CappedTransport(AnthropicTransport(), ledger)
        routed = RoutedTransport(
            PhaseOneReplay(Cassette(recorded_path), live, stats),
            {Role.VOICE: LlamaCppTransport(url)},
        )
        return RecordingTransport(routed, Cassette(path))

    return build


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--voice", choices=("ours", "anthropic"), required=True)
    ap.add_argument("--url", default="http://127.0.0.1:8091")
    ap.add_argument("--seeds", default="7,11")
    ap.add_argument("--packs", default="plants,fractions")
    ap.add_argument("--cap", type=float, default=0.0)
    ap.add_argument("--out", type=Path, required=True)
    args = ap.parse_args()

    seeds = [int(s) for s in args.seeds.split(",")]
    packs = args.packs.split(",")
    turn_log = TurnLog()
    turn_log.install()
    ledger: SpendLedger | None = None
    stats_of: dict[str, ReplayStats] = {}
    if args.voice == "ours":
        if args.cap <= 0:
            print("--cap is required for our voice (judge and verify go live)", file=sys.stderr)
            return 2
        if not api_key_present():
            print("no API key in the environment (.env)", file=sys.stderr)
            return 2
        ledger = SpendLedger(args.cap, args.out / "spend.json", load_prices())
        ledger.load()  # spend of earlier attempts in this folder counts against the same cap
        ledger.save()
        os.environ[engine_config.LOCAL_LLM_URL_ENV] = args.url
        sim_runner.VOICE_FACTORIES["local"] = finetuned_voice
        simulate.build_sim_transport = ours_transport_factory(args.url, ledger, stats_of)
    backend = "local" if args.voice == "ours" else RECORDED_BACKEND
    mode = "record" if args.voice == "ours" else "replay"
    root = CASSETTE_ROOT if args.voice == "ours" else sim_config.CASSETTE_DIR

    rows: list[dict[str, Any]] = []
    status = "complete"
    for seed in seeds:
        for pack in packs:
            out = args.out / f"{args.voice}-{pack}-seed{seed}"
            spent_before = ledger.spent if ledger else 0.0
            try:
                outcome = simulate.run_sim(
                    pack_id=PACKS[pack],
                    teachers="all",
                    seed=seed,
                    out=out,
                    llm_mode=mode,
                    voice_backend=backend,
                    retriever="hybrid",
                    cassette_root=root,
                )
            except SpendCapReached as e:
                status = f"stopped at {pack} seed {seed}: {e}"
                write_jsonl(out / "voice_turns_partial.jsonl", turn_log.take())
                break
            except (simulate.SimError, VoiceTransportError) as e:
                status = f"failed at {pack} seed {seed}: {e}"
                write_jsonl(out / "voice_turns_partial.jsonl", turn_log.take())
                break
            turns = turn_log.take()
            write_jsonl(out / "voice_turns.jsonl", turns)
            row = summary_row(pack, seed, outcome.metrics, turns)
            if ledger:
                row["spend_usd"] = round(ledger.spent - spent_before, 4)
            row["replay"] = {
                k: {
                    "extract_replayed": s.extract_replayed,
                    "replayed": dict(s.replayed),
                    "live": dict(s.live),
                }
                for k, s in stats_of.items()
                if k.startswith(f"{PACKS[pack]}/") and f"_seed{seed}_" in k
            }
            rows.append(row)
            write_jsonl(args.out / f"summary-{args.voice}.jsonl", rows)
            print(json.dumps({k: v for k, v in row.items() if k != "replay"}), flush=True)
        else:
            continue
        break
    print(f"status: {status}", flush=True)
    if ledger:
        print(f"spent: ${ledger.spent:.4f} of ${ledger.cap:.2f}", flush=True)
    (args.out / f"status-{args.voice}.txt").write_text(status + "\n", encoding="utf-8")
    return 0 if status == "complete" else 1


if __name__ == "__main__":
    sys.exit(main())
