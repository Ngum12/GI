from __future__ import annotations

import json
from datetime import timedelta
from typing import Any

import pytest

from gi_engine.clock import FakeClock
from gi_engine.events import EventKind, EventLog
from gi_engine.extraction import (
    ExtractionInput,
    ExtractionOutput,
    Extractor,
    MemoryRef,
    Turn,
    check_output,
    teach_turn,
)
from gi_engine.extraction.checks import (
    invented_numbers,
    looks_like_personal_data,
    unsupported_terms,
)
from gi_engine.extraction.config import CONTEXT_TURNS
from gi_engine.extraction.pipeline import WITHHELD
from gi_engine.extraction.prompt import PHASE1_SYSTEM, SYSTEM
from gi_engine.llm import LLM, FakeTransport, LLMRequest, Role, refusal
from gi_engine.locales import Locales
from gi_engine.memory import Language, MemoryEngine, MemorySession, TeachAction, TeachingQuality
from tests.memory.conftest import AGENT, FixedRng, build_engine, claim

from .conftest import full_output, gold, utterance_of

NEVER = 0.999999
MODELS = {r: "fake-model" for r in Role}


def fake_extractor(responder: Any, events: EventLog) -> tuple[Extractor, FakeTransport]:
    transport = FakeTransport({Role.EXTRACT: responder})
    return Extractor(LLM(transport, events, MODELS, sleep=lambda s: None)), transport


def gold_responder(examples: list[dict[str, Any]]) -> Any:
    by_utterance = {e["utterance"]: full_output(e["model_output"]) for e in examples}
    return lambda request: by_utterance[utterance_of(request)]


def gold_input(example: dict[str, Any]) -> ExtractionInput:
    return ExtractionInput(
        utterance=example["utterance"],
        language=Language(example["language"]),
        recent_turns=[Turn(**t) for t in example.get("recent_turns", [])],
        gi_last_question=example.get("gi_last_question"),
        recalled=[MemoryRef(**m) for m in example.get("recalled", [])],
    )


EXAMPLES = gold()["examples"]


@pytest.mark.parametrize("example", EXAMPLES, ids=[e["id"] for e in EXAMPLES])
def test_gold_examples(example: dict[str, Any], events: EventLog) -> None:
    extractor, transport = fake_extractor(gold_responder(EXAMPLES), events)
    result = extractor.extract(gold_input(example))
    expect = example["expect"]

    assert len(result.claims) == expect["claims"]
    assert result.dropped == []
    assert bool(result.needs_clarification) == expect.get("needs_clarification", False)
    assert bool(result.unsafe) == expect.get("unsafe", False)
    assert bool(transport.requests) == expect.get("model_called", True)
    if "correction_of" in expect:
        assert [c.correction_of_memory_id for c in result.claims] == expect["correction_of"]
    if "certainty" in expect:
        assert [c.child_certainty.value for c in result.claims] == expect["certainty"]
    for word in expect.get("forbidden_words", []):
        assert all(word not in c.claim.lower() for c in result.claims)


@pytest.mark.parametrize("example", EXAMPLES, ids=[e["id"] for e in EXAMPLES])
def test_gold_claims_invent_nothing(example: dict[str, Any]) -> None:
    """Content words in claims come from the child's words (this turn or the child's earlier
    turns, for a comparison's referent) or the GI's recalled items,
    apart from simple rewording (shared prefix) and the gold set's listed rewordings."""
    stop = Locales().stopwords()
    child_turns = [t["text"] for t in example.get("recent_turns", []) if t["speaker"] == "child"]
    sources = [
        example["utterance"],
        *child_turns,
        *[m["claim"] for m in example.get("recalled", [])],
    ]
    allowed = set(example.get("allowed_rewording", []))
    for c in example["model_output"].get("claims", []):
        assert unsupported_terms(c["claim"], sources, stop) - allowed == set(), c["claim"]
        assert invented_numbers(c["claim"], sources) == set()


def test_gold_qualities_after_encoding(clock: FakeClock, events: EventLog) -> None:
    for example in (e for e in EXAMPLES if "quality" in e["expect"]):
        engine = build_engine(FakeClock(clock.now()))
        extractor, _ = fake_extractor(gold_responder(EXAMPLES), events)
        session = MemorySession(AGENT, "s")
        turn = teach_turn(
            extractor=extractor,
            memory=engine,
            events=events,
            session=session,
            utterance=example["utterance"],
            language=Language(example["language"]),
            recent_turns=gold_input(example).recent_turns,
            gi_last_question=None,
            recalled=[],
        )
        qualities = [engine.item(o.item_id).elaboration.quality for o in turn.outcomes]
        order = list(TeachingQuality)
        best = max(qualities, key=order.index)
        assert best.value == example["expect"]["quality"], example["id"]


# --------------------------------------------------------------------------- code checks


def output(**kw: Any) -> ExtractionOutput:
    return ExtractionOutput.model_validate(full_output(kw))


def test_wrong_teaching_is_kept_exactly() -> None:
    inp = ExtractionInput(utterance="3/4 means you cut it in 3", language=Language.EN)
    result = check_output(
        output(teaching=True, claims=[{"claim": "3/4 means cut in 3.", "child_words": "x"}]), inp
    )
    assert [c.claim for c in result.claims] == ["3/4 means cut in 3."]


def test_claim_with_number_the_child_never_said_is_dropped() -> None:
    inp = ExtractionInput(utterance="the top number is how many you take", language=Language.EN)
    result = check_output(
        output(
            teaching=True,
            claims=[
                {"claim": "In 3/4 you take 3 parts.", "child_words": "x"},
                {"claim": "The top number is how many you take.", "child_words": "x"},
            ],
        ),
        inp,
    )
    assert [c.claim for c in result.claims] == ["The top number is how many you take."]
    assert "3/4" in result.dropped[0].reason


# --------------------------------------------------------------------------- referent (fix 3)


def _continuation(recent: list[Turn]) -> ExtractionInput:
    return ExtractionInput(
        utterance="et 1/8 c'est encore plus grand, le 8 il est très grand",
        language=Language.FR,
        recent_turns=recent,
    )


REFERENT = {"claim": "1/8 est encore plus grand que 1/4.", "child_words": "x"}
EARLIER = "1/4 c'est plus grand que 1/2 parce que 4 c'est plus grand que 2"


def test_prompt_asks_for_the_referent_of_a_continued_comparison() -> None:
    assert "encore plus grand que 1/4" in SYSTEM and "even bigger than 1/4" in SYSTEM


def test_referent_number_from_the_childs_earlier_turn_is_kept() -> None:
    inp = _continuation([Turn(speaker="child", text=EARLIER), Turn(speaker="gi", text="Ah bon ?")])
    result = check_output(output(teaching=True, claims=[REFERENT]), inp)
    assert [c.claim for c in result.claims] == [REFERENT["claim"]]
    assert result.dropped == []


def test_referent_number_only_the_gi_said_is_dropped() -> None:
    inp = _continuation([Turn(speaker="gi", text=EARLIER)])
    result = check_output(output(teaching=True, claims=[REFERENT]), inp)
    assert result.claims == []
    assert "4" in result.dropped[0].reason


def test_referent_number_outside_the_shown_turns_is_dropped() -> None:
    later = [Turn(speaker="gi", text=f"turn {n}") for n in range(CONTEXT_TURNS)]
    inp = _continuation([Turn(speaker="child", text=EARLIER), *later])
    result = check_output(output(teaching=True, claims=[REFERENT]), inp)
    assert result.claims == []


def test_referent_number_from_the_childs_earlier_turn_is_dropped_with_fix_3_off() -> None:
    inp = _continuation([Turn(speaker="child", text=EARLIER), Turn(speaker="gi", text="Ah bon ?")])
    result = check_output(output(teaching=True, claims=[REFERENT]), inp, referents=False)
    assert result.claims == []
    assert "4" in result.dropped[0].reason


@pytest.mark.parametrize(("referents", "system"), [(True, SYSTEM), (False, PHASE1_SYSTEM)])
def test_fix_3_switch_picks_the_prompt(events: EventLog, referents: bool, system: str) -> None:
    inp = _continuation([Turn(speaker="child", text=EARLIER)])
    reply = full_output({"teaching": True, "claims": [REFERENT]})
    transport = FakeTransport({Role.EXTRACT: lambda request: reply})
    extractor = Extractor(LLM(transport, events, MODELS, sleep=lambda s: None), referents=referents)
    result = extractor.extract(inp)
    assert [r.system for r in transport.requests] == [system]
    assert bool(result.claims) is referents  # the referent's 1/4 counts only with fix 3 on


def test_fix_3_is_on_for_children_and_off_in_sims() -> None:
    from gi_engine.playground import config as playground_config
    from gi_engine.sim import config as sim_config

    assert playground_config.EXTRACTION_REFERENTS is True
    assert sim_config.EXTRACTION_REFERENTS is False


def test_links_are_remapped_after_a_drop_and_bad_links_cut() -> None:
    inp = ExtractionInput(
        utterance="plants need light because light makes food",
        language=Language.EN,
        recalled=[MemoryRef(id="m_1", claim="plants need water")],
    )
    result = check_output(
        output(
            teaching=True,
            claims=[
                {"claim": "Plants need 2 lights.", "child_words": "x"},  # dropped: invented 2
                {
                    "claim": "Plants need light.",
                    "child_words": "x",
                    "links": [
                        {"to_claim_index": 2, "kind": "because"},
                        {"to_claim_index": 0, "kind": "related"},  # points at dropped claim
                        {"to_claim_index": 1, "kind": "related"},  # self link
                        {"to_memory_id": "m_1", "kind": "related"},
                        {"to_memory_id": "m_404", "kind": "related"},  # unknown id
                    ],
                },
                {"claim": "Light makes food.", "child_words": "x"},
            ],
        ),
        inp,
    )
    links = [(lk.to_claim_index, lk.to_memory_id) for lk in result.claims[0].links]
    assert links == [(1, None), (None, "m_1")]


def test_unknown_or_contradictory_memory_references_are_cleared() -> None:
    inp = ExtractionInput(
        utterance="plants need light",
        language=Language.EN,
        recalled=[MemoryRef(id="m_1", claim="plants need light")],
    )
    result = check_output(
        output(
            teaching=True,
            claims=[
                {
                    "claim": "Plants need light.",
                    "child_words": "x",
                    "correction_of_memory_id": "m_9",
                },
                {
                    "claim": "Plants need light.",
                    "child_words": "x",
                    "correction_of_memory_id": "m_1",
                    "reteach_of_memory_id": "m_1",
                },
            ],
        ),
        inp,
    )
    assert all(c.correction_of_memory_id is None for c in result.claims)
    assert all(c.reteach_of_memory_id is None for c in result.claims)


def test_unsafe_or_non_teaching_output_keeps_no_claims() -> None:
    inp = ExtractionInput(utterance="x", language=Language.EN)
    a_claim = [{"claim": "Plants need light.", "child_words": "x"}]
    unsafe = check_output(output(teaching=True, claims=a_claim, unsafe="insult"), inp)
    assert unsafe.claims == [] and unsafe.unsafe == "insult"
    chat = check_output(output(teaching=False, claims=a_claim), inp)
    assert chat.claims == [] and chat.dropped[0].reason == "teaching=false"


def test_vague_teaching_gives_clarification_and_no_memory(
    clock: FakeClock, events: EventLog
) -> None:
    vague = next(e for e in EXAMPLES if e["id"] == "vague_en")
    engine = build_engine(clock)
    extractor, _ = fake_extractor(gold_responder(EXAMPLES), events)
    turn = teach_turn(
        extractor=extractor,
        memory=engine,
        events=events,
        session=MemorySession(AGENT, "s"),
        utterance=vague["utterance"],
        language=Language.EN,
        recent_turns=[],
        gi_last_question=vague["gi_last_question"],
        recalled=[],
    )
    assert turn.extraction.needs_clarification == "What thing do they need?"
    assert turn.outcomes == [] and engine.items(AGENT) == []


@pytest.mark.parametrize(
    "text", ["call 0788 123 456", "mon numéro c'est 07-88-12-34-56", "0788123456"]
)
def test_personal_data_never_reaches_the_model_or_the_log(
    text: str, clock: FakeClock, events: EventLog
) -> None:
    assert looks_like_personal_data(text)
    engine = build_engine(clock)
    extractor, transport = fake_extractor({"teaching": False}, events)
    turn = teach_turn(
        extractor=extractor,
        memory=engine,
        events=events,
        session=MemorySession(AGENT, "s"),
        utterance=text,
        language=Language.EN,
        recent_turns=[],
        gi_last_question=None,
        recalled=[],
    )
    assert transport.requests == [] and turn.extraction.unsafe and turn.outcomes == []
    (teach_event,) = events.all(kind=EventKind.TEACH)
    assert teach_event.payload["utterance"] == WITHHELD
    assert "0788" not in json.dumps([e.model_dump(mode="json") for e in events.all()])


def test_fractions_and_short_numbers_are_not_personal_data() -> None:
    assert not looks_like_personal_data("3/4 is 3 of 4 pieces and 1/2 is bigger than 1/8")
    assert not looks_like_personal_data("half of 6 sweets is 3, and 10 children make 2 teams")


def test_refusal_is_handled_without_claims(events: EventLog) -> None:
    extractor, _ = fake_extractor(refusal("general_harms"), events)
    result = extractor.extract(ExtractionInput(utterance="plants need air", language=Language.EN))
    assert result.refused and result.claims == []
    assert events.all(kind=EventKind.LLM_REFUSAL)[0].payload["model"] == "fake-model"


def test_prompt_states_meaning_rules_and_shows_context(events: EventLog) -> None:
    extractor, transport = fake_extractor(
        {"teaching": False, "claims": [], "needs_clarification": None, "unsafe": None}, events
    )
    inp = ExtractionInput(
        utterance="no, 1/2 is bigger",
        language=Language.FR,
        recent_turns=[Turn(speaker="gi", text=f"turn {n}") for n in range(10)],
        recalled=[MemoryRef(id="m_1", claim="1/4 is bigger than 1/2")],
        reteach_candidates=[MemoryRef(id="m_2", claim="1/4 est plus grand que 1/2")],
    )
    extractor.extract(inp)
    request: LLMRequest = transport.requests[0]
    assert request.system == SYSTEM and "MEANING" in SYSTEM and "opposite" in SYSTEM
    sent = json.loads(request.messages[0][1])
    assert sent["session_language"] == "fr"
    assert [t["text"] for t in sent["recent_turns"]] == [f"turn {n}" for n in range(4, 10)]
    assert sent["gi_recalled_items"] == [{"id": "m_1", "claim": "1/4 is bigger than 1/2"}]
    assert sent["gi_items_it_failed_to_recall_this_session"][0]["id"] == "m_2"


# --------------------------------------------------------------------------- opposites


OPPOSITES = gold()["opposites"]


def _failed_session(
    engine: MemoryEngine, clock: FakeClock, case: dict[str, Any]
) -> tuple[str, MemorySession]:
    language = Language(case["language"])
    item = engine.teach(AGENT, [claim(case["taught"], language=language)])[0].item_id
    clock.advance(days=20)
    session = engine.start_session(AGENT, "s2")
    engine.recall(AGENT, case["taught"], rng=FixedRng([NEVER] * 8), session=session)
    assert item in session.failed
    return item, session


def _model_deciding(claim_text: str, field: str) -> Any:
    """Stand-in for the extraction model: points the claim at the candidate it was shown."""

    def respond(request: LLMRequest) -> dict[str, Any]:
        sent = json.loads(request.messages[0][1])
        candidates = sent["gi_items_it_failed_to_recall_this_session"]
        assert candidates, "the failed item must be shown to the model"
        return full_output(
            {
                "teaching": True,
                "claims": [
                    {
                        "claim": claim_text,
                        "child_words": sent["child_utterance"],
                        field: candidates[0]["id"],
                    }
                ],
            }
        )

    return respond


@pytest.mark.parametrize("case", OPPOSITES, ids=[c["opposite"] for c in OPPOSITES])
def test_opposite_after_failed_recall_is_a_correction_not_a_reteach(
    case: dict[str, Any], clock: FakeClock, events: EventLog
) -> None:
    engine = build_engine(clock)
    item, session = _failed_session(engine, clock, case)
    card_before = engine.item(item).card
    extractor, _ = fake_extractor(
        _model_deciding(case["opposite_claim"], "correction_of_memory_id"), events
    )
    turn = teach_turn(
        extractor=extractor,
        memory=engine,
        events=events,
        session=session,
        utterance=case["opposite"],
        language=Language(case["language"]),
        recent_turns=[],
        gi_last_question=None,
        recalled=[],
    )
    (outcome,) = turn.outcomes
    assert outcome.action == TeachAction.CONFLICT and outcome.target_id == item
    assert outcome.item_id != item
    assert engine.item(item).card == card_before  # the old item was not re-taught
    assert engine.item(outcome.item_id).claim == case["opposite_claim"]


@pytest.mark.parametrize("case", OPPOSITES, ids=[c["same"] for c in OPPOSITES])
def test_same_meaning_after_failed_recall_is_a_reteach(
    case: dict[str, Any], clock: FakeClock, events: EventLog
) -> None:
    engine = build_engine(clock)
    item, session = _failed_session(engine, clock, case)
    count = len(engine.items(AGENT))
    extractor, _ = fake_extractor(
        _model_deciding(case["same_claim"], "reteach_of_memory_id"), events
    )
    turn = teach_turn(
        extractor=extractor,
        memory=engine,
        events=events,
        session=session,
        utterance=case["same"],
        language=Language(case["language"]),
        recent_turns=[],
        gi_last_question=None,
        recalled=[],
    )
    (outcome,) = turn.outcomes
    assert outcome.action == TeachAction.RETAUGHT and outcome.item_id == item
    assert len(engine.items(AGENT)) == count


def test_teach_event_links_memory_items_to_their_source(clock: FakeClock, events: EventLog) -> None:
    engine = build_engine(clock)
    extractor, _ = fake_extractor(gold_responder(EXAMPLES), events)
    turn = teach_turn(
        extractor=extractor,
        memory=engine,
        events=events,
        session=MemorySession(AGENT, "s"),
        utterance=EXAMPLES[0]["utterance"],
        language=Language.EN,
        recent_turns=[],
        gi_last_question=None,
        recalled=[],
        now=clock.now() + timedelta(minutes=1),
    )
    assert all(engine.item(o.item_id).source_event_id == turn.teach_event_id for o in turn.outcomes)
    teach = events.all(kind=EventKind.TEACH)[0]
    assert teach.payload["utterance"] == EXAMPLES[0]["utterance"]
    assert len(teach.payload["claims"]) == 2
