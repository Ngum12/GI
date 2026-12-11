"""The compact verify format (an experiment, off): the same instructions with no explanation
asked for, and the same decisions in code. Fake verify model: no network."""

from __future__ import annotations

import json
from typing import Any

from gi_engine.clock import FakeClock
from gi_engine.events import EventLog
from gi_engine.llm import LLM, FakeTransport, LLMRequest, Role
from gi_engine.locales import Locales
from gi_engine.rng import IdFactory, make_rng
from gi_engine.store.memory import InMemoryStore
from gi_engine.voice import Verifier
from gi_engine.voice import config as voice_config
from gi_engine.voice.models import Draft, Sentence, SentenceType
from gi_engine.voice.verify import COMPACT_SYSTEM, ENTAILMENT_SYSTEM

from .conftest import MODELS, recalled, request

LIGHT = recalled("mem_light", "Plants need light to stay green.")
MAT = recalled("mem_mat", "A mat blocks the light.")
TAUGHT = "Plants need light to stay green."
LEAK = "Plants make sugar from light."


def verdicts(req: LLMRequest, with_reason: bool) -> dict[str, Any]:
    """Taught for the taught sentence; inference for the leak; derived from mem_zzz (not a
    cited id) for anything else."""
    out = []
    for s in json.loads(req.messages[0][1])["sentences"]:
        support, premises = {
            TAUGHT: ("taught", []),
            LEAK: ("inference", []),
        }.get(s["sentence"], ("derived", ["mem_zzz"]))
        v = {"index": s["index"], "kind": "statement", "support": support, "premises": premises}
        out.append({**v, "reason": "explained"} if with_reason else v)
    return {"verdicts": out}


def run(compact: bool | None, texts: list[str]) -> tuple[list[bool], FakeTransport]:
    transport = FakeTransport({Role.VERIFY: lambda r: verdicts(r, with_reason=not compact)})
    events = EventLog(InMemoryStore(), FakeClock(), IdFactory(make_rng(7, "compact")))
    locales = Locales()
    kwargs = {} if compact is None else {"compact": compact}
    verifier = Verifier(
        LLM(transport, events, MODELS),
        locales.stopwords(),
        locales.hedge_words(),
        [locales.text(lang, "not_taught") for lang in ("en", "fr")],
        locales.vocabulary(),
        **kwargs,
    )
    ids = ["mem_light", "mem_mat"]
    draft = Draft(
        sentences=[Sentence(text=t, type=SentenceType.CLAIM, memory_ids=ids) for t in texts],
        backend="anthropic",
    )
    checks = verifier.check(draft, request("Why is the grass yellow?", [LIGHT, MAT]))
    return [c.passed for c in checks], transport


def test_compact_is_off_by_default_and_the_current_prompt_is_unchanged() -> None:
    assert voice_config.VERIFY_COMPACT is False
    _, transport = run(None, [TAUGHT])
    assert transport.requests[0].system == ENTAILMENT_SYSTEM
    assert "reason" in json.dumps(transport.requests[0].schema)
    assert ENTAILMENT_SYSTEM.endswith(
        "Give one verdict per sentence, using its index. Return JSON only."
    )


def test_compact_asks_for_no_explanation_and_only_the_last_line_differs() -> None:
    _, transport = run(True, [TAUGHT])
    req = transport.requests[0]
    assert req.system == COMPACT_SYSTEM != ENTAILMENT_SYSTEM
    head = ENTAILMENT_SYSTEM.rsplit("\n", 1)[0]
    assert COMPACT_SYSTEM.rsplit("\n", 1)[0] == head
    assert "no explanation" in COMPACT_SYSTEM.rsplit("\n", 1)[1]
    assert "reason" not in json.dumps(req.schema)


def test_compact_makes_the_same_decisions() -> None:
    texts = [TAUGHT, LEAK, "The mat makes the grass go yellow."]
    current, _ = run(False, texts)
    compact, _ = run(True, texts)
    # taught passes; inference is blocked; derived from a premise it did not cite is blocked.
    assert current == compact == [True, False, False]
