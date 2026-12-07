from __future__ import annotations

import json
from typing import Any

import pytest

from gi_engine.clock import FakeClock
from gi_engine.events import EventKind, EventLog
from gi_engine.extraction import Extractor, teach_turn
from gi_engine.llm import LLM, FakeTransport, LLMRequest, Role, refusal
from gi_engine.memory import Language, MemorySession
from gi_engine.memory.models import MEMORY_COLLECTION
from gi_engine.packs import load_pack_by_id
from gi_engine.rng import IdFactory, make_rng
from gi_engine.store import InMemoryStore
from gi_engine.truth import ClaimVerdict, Judge, JudgeOutput, TruthStore, Verdict, clean_verdicts
from gi_engine.truth.models import TRUTH_COLLECTION
from gi_engine.truth.prompt import build_user_message
from tests.memory.conftest import AGENT, build_engine

from .conftest import full_output, gold, utterance_of

EXAMPLES = [e for e in gold()["examples"] if "judge_output" in e]
MODELS = {r: "fake-model" for r in Role}


def judge_with(responder: Any, events: EventLog) -> Judge:
    return Judge(LLM(FakeTransport({Role.JUDGE: responder}), events, MODELS, sleep=lambda s: None))


@pytest.mark.parametrize("example", EXAMPLES, ids=[e["id"] for e in EXAMPLES])
def test_gold_verdicts_survive_cleaning(example: dict[str, Any], events: EventLog) -> None:
    pack = load_pack_by_id(example["pack"])
    judge = judge_with({"verdicts": example["judge_output"]}, events)
    claims = [c["claim"] for c in example["model_output"]["claims"]]
    judgement = judge.judge(claims, pack, example["language"])
    assert [v.verdict.value for v in judgement.verdicts if v] == [
        j["verdict"] for j in example["judge_output"]
    ]
    assert judgement.model == "fake-model"


def test_wrong_teaching_is_stored_wrong_and_judged_as_misconception(
    clock: FakeClock, events: EventLog
) -> None:
    example = next(e for e in gold()["examples"] if e["id"] == "wrong_with_reason_en")
    pack = load_pack_by_id(example["pack"])
    store = InMemoryStore()
    engine = build_engine(clock)
    extractor = Extractor(
        LLM(
            FakeTransport({Role.EXTRACT: lambda r: full_output(example["model_output"])}),
            events,
            MODELS,
        )
    )
    turn = teach_turn(
        extractor=extractor,
        memory=engine,
        events=events,
        session=MemorySession(AGENT, "s"),
        utterance=example["utterance"],
        language=Language.EN,
        recent_turns=[],
        gi_last_question=None,
        recalled=[],
    )
    item = engine.item(turn.outcomes[0].item_id)
    assert item.claim == "One quarter is bigger than one half."  # stored as taught

    judgement = judge_with({"verdicts": example["judge_output"]}, events).judge(
        [engine.item(o.item_id).claim for o in turn.outcomes], pack, "en"
    )
    truth = TruthStore(store, events, IdFactory(make_rng(1, "truth")))
    for outcome, verdict in zip(turn.outcomes, judgement.verdicts, strict=True):
        assert verdict is not None
        truth.annotate(
            memory_item_id=outcome.item_id,
            agent_id=AGENT,
            verdict=verdict,
            pack=pack,
            model=judgement.model,
            now=clock.now(),
        )
    (annotation,) = truth.for_item(item.id)
    assert annotation.verdict == Verdict.MISCONCEPTION
    assert annotation.misconception_id == "bigger_denominator_bigger_fraction"
    assert engine.item(item.id).claim == "One quarter is bigger than one half."  # unchanged
    assert events.all(kind=EventKind.JUDGE)[0].payload["memory_item_id"] == item.id


def test_truth_lives_apart_from_gi_memory(clock: FakeClock, events: EventLog) -> None:
    store = InMemoryStore()
    truth = TruthStore(store, events, IdFactory(make_rng(1, "truth")))
    pack = load_pack_by_id("science.plants.needs")
    verdict = ClaimVerdict(
        claim_index=0, concept_ids=[], verdict=Verdict.CORRECT, misconception_id=None, confidence=1
    )
    truth.annotate(
        memory_item_id="mem_1",
        agent_id=AGENT,
        verdict=verdict,
        pack=pack,
        model=None,
        now=clock.now(),
    )
    assert store.list(TRUTH_COLLECTION) and store.list(MEMORY_COLLECTION) == []
    assert TRUTH_COLLECTION != MEMORY_COLLECTION


def test_clean_verdicts_drops_unknown_ids_and_fills_gaps() -> None:
    pack = load_pack_by_id("math.fractions.intro")
    out = JudgeOutput.model_validate(
        {
            "verdicts": [
                {
                    "claim_index": 0,
                    "concept_ids": ["denominator", "ghost"],
                    "verdict": "misconception",
                    "misconception_id": "made_up",
                    "confidence": 0.7,
                },
                {
                    "claim_index": 0,
                    "concept_ids": [],
                    "verdict": "correct",
                    "misconception_id": None,
                    "confidence": 0.1,
                },  # duplicate index: ignored
                {
                    "claim_index": 2,
                    "concept_ids": [],
                    "verdict": "correct",
                    "misconception_id": "unequal_parts_ok",
                    "confidence": 0.9,
                },
                {
                    "claim_index": 7,
                    "concept_ids": [],
                    "verdict": "correct",
                    "misconception_id": None,
                    "confidence": 0.9,
                },  # out of range
            ]
        }
    )
    first, missing, third = clean_verdicts(out, 3, pack)
    assert first is not None and first.verdict == Verdict.INCORRECT_OTHER
    assert first.misconception_id is None and first.concept_ids == ["denominator"]
    assert missing is None
    assert third is not None and third.misconception_id is None


def test_judge_refusal_leaves_claims_unjudged(events: EventLog) -> None:
    pack = load_pack_by_id("math.fractions.intro")
    judgement = judge_with(refusal(), events).judge(["a", "b"], pack, "en")
    assert judgement.verdicts == [None, None] and judgement.model == "fake-model"


def test_judge_prompt_uses_session_language_and_lists_misconceptions() -> None:
    pack = load_pack_by_id("math.fractions.intro")
    sent = json.loads(build_user_message(["1/4 c'est plus grand"], pack, "fr"))
    assert sent["concepts"][0]["label"] == "Un tout et ses parts"
    assert {m["id"] for m in sent["misconceptions"]} == {m.id for m in pack.misconceptions}
    assert sent["claims"] == [{"claim_index": 0, "claim": "1/4 c'est plus grand"}]


def test_no_pack_text_reaches_the_extraction_prompt(events: EventLog) -> None:
    """Two minds: extraction prompts are built without packs, so no pack text appears."""
    transport = FakeTransport(
        {
            Role.EXTRACT: {
                "teaching": False,
                "claims": [],
                "needs_clarification": None,
                "unsafe": None,
            }
        }
    )
    extractor = Extractor(LLM(transport, events, MODELS))
    from tests.extraction.test_extraction import gold_input

    for example in gold()["examples"]:
        extractor.extract(gold_input(example))
    sent = "\n".join(r.system + r.messages[0][1] for r in transport.requests)
    for pack_id in ("math.fractions.intro", "science.plants.needs"):
        pack = load_pack_by_id(pack_id)
        texts = [c.description[lang] for c in pack.concepts for lang in pack.locales]
        texts += [q.answer[lang] for q in pack.questions for lang in pack.locales]
        texts += [m.statement[lang] for m in pack.misconceptions for lang in pack.locales]
        leaked = [t for t in texts if len(t) > 12 and t in sent]
        assert leaked == []
    assert all(utterance_of(r) for r in transport.requests)
    assert all(isinstance(r, LLMRequest) for r in transport.requests)
