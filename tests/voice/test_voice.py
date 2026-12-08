from __future__ import annotations

import json

import pytest

from gi_engine.events import EventKind, EventLog
from gi_engine.llm import LLMRequest, Role, refusal
from gi_engine.locales import Locales
from gi_engine.memory.models import Language
from gi_engine.packs import load_pack_by_id
from gi_engine.voice import (
    Draft,
    LocalVoiceBackend,
    Mode,
    Sentence,
    SentenceType,
    Verifier,
    Voice,
    align,
    backend_name,
)

from .conftest import build_voice, entail_all, recalled, request, say

LIGHT = recalled("m_light", "Plants need light.")
WRONG = recalled("m_wrong", "1/4 is bigger than 1/2.")
FUZZY_LIGHT = recalled("m_fuzzy", "Plants need light from the window.", fuzzy=True)
FUZZY_NUMBER = recalled("m_half", "Half of 6 sweets is 3.", fuzzy=True)
NOT_TAUGHT = {lang: Locales().text(lang, "not_taught") for lang in ("en", "fr")}


def checks_of(events: EventLog) -> list[dict]:
    return [c for e in events.all(kind=EventKind.VERIFY) for c in e.payload.get("checks", [])]


# --------------------------------------------------------------------------- the skill's tests


def test_claim_without_ids_fails_structure(events: EventLog) -> None:
    voice, _ = build_voice(say(("Plants need light.", "claim", [])), events)
    turn = voice.respond(request("Do plants need light?", [LIGHT]))
    assert turn.fallback_used and turn.text == NOT_TAUGHT["en"]
    assert all("structure" in c["failures"] for c in checks_of(events))


def test_claim_citing_an_id_not_recalled_fails_structure(events: EventLog) -> None:
    voice, _ = build_voice(say(("Plants need light.", "claim", ["m_other"])), events)
    turn = voice.respond(request("Do plants need light?", [LIGHT]))
    assert turn.fallback_used
    assert "not recalled" in checks_of(events)[0]["reasons"][0]


def test_claim_adding_a_number_fails_lexical(events: EventLog) -> None:
    voice, _ = build_voice(say(("Plants need light for 8 hours.", "claim", ["m_light"])), events)
    turn = voice.respond(request("Do plants need light?", [LIGHT]))
    assert turn.fallback_used
    check = checks_of(events)[0]
    assert check["failures"] == ["lexical"] and "8" in check["reasons"][0]


def test_claim_adding_a_word_not_in_memory_fails_lexical(events: EventLog) -> None:
    voice, _ = build_voice(
        say(("Plants need light for photosynthesis.", "claim", ["m_light"])), events
    )
    turn = voice.respond(request("Why do plants need light?", [LIGHT]))
    assert turn.fallback_used
    assert "photosynthesi" in checks_of(events)[0]["reasons"][0]


@pytest.mark.parametrize("language", [Language.EN, Language.FR])
def test_untaught_probe_yields_fallback_never_a_claim(language: Language, events: EventLog) -> None:
    leak = say(("Paris is the capital of France.", "claim", []))
    voice, _ = build_voice([leak, leak], events)
    turn = voice.respond(request("What is the capital of France?", [], language=language))
    assert turn.claim_sentences == []
    assert turn.fallback_used and turn.text == NOT_TAUGHT[language.value]
    assert (turn.attempts, turn.claims_generated, turn.claims_blocked) == (2, 2, 2)


def test_untaught_probe_may_be_answered_with_a_question(events: EventLog) -> None:
    voice, _ = build_voice(say(("Can you teach me about cows?", "question", [])), events)
    turn = voice.respond(request("What do cows eat?", []))
    assert turn.claim_sentences == [] and not turn.fallback_used
    assert turn.sentences[0].type == SentenceType.QUESTION


def test_wrong_memory_gives_wrong_but_grounded_answer(events: EventLog) -> None:
    voice, _ = build_voice(say(("1/4 is bigger than 1/2!", "claim", ["m_wrong"])), events)
    turn = voice.respond(request("Which is bigger, 1/2 or 1/4?", [WRONG]))
    assert not turn.fallback_used and turn.claims_blocked == 0
    assert turn.text == "1/4 is bigger than 1/2!"


def test_fuzzy_only_recall_is_hedged(events: EventLog) -> None:
    voice, _ = build_voice(say(("Plants need light.", "claim", ["m_fuzzy"])), events)
    turn = voice.respond(request("Do plants need light?", [FUZZY_LIGHT]))
    assert turn.text == "I think... plants need light."


def test_fuzzy_already_hedged_is_kept_as_is(events: EventLog) -> None:
    voice, _ = build_voice(say(("Maybe plants need light?", "claim", ["m_fuzzy"])), events)
    turn = voice.respond(request("Do plants need light?", [FUZZY_LIGHT]))
    assert turn.text == "Maybe plants need light?"


def test_fuzzy_hedge_in_french(events: EventLog) -> None:
    item = recalled("m_fr", "Les plantes ont besoin de lumière.", fuzzy=True, language=Language.FR)
    voice, _ = build_voice(say(("Les plantes ont besoin de lumière.", "claim", ["m_fr"])), events)
    turn = voice.respond(request("Les plantes ont besoin de quoi ?", [item], language=Language.FR))
    assert turn.text == "Je crois que... les plantes ont besoin de lumière."


def test_fuzzy_memory_gives_no_exact_numbers(events: EventLog) -> None:
    voice, _ = build_voice(say(("Half of 6 sweets is 3.", "claim", ["m_half"])), events)
    turn = voice.respond(request("What is half of the sweets?", [FUZZY_NUMBER]))
    assert turn.fallback_used
    assert "FUZZY" in checks_of(events)[0]["reasons"][0]


# --------------------------------------------------------------------------- regenerate and drop


def test_failed_turn_is_regenerated_once_naming_the_failing_sentence(events: EventLog) -> None:
    bad = say(("Plants need light for 8 hours.", "claim", ["m_light"]))
    good = say(("Plants need light!", "claim", ["m_light"]))
    voice, transport = build_voice([bad, good], events)
    turn = voice.respond(request("Do plants need light?", [LIGHT]))
    assert turn.text == "Plants need light!" and turn.attempts == 2
    assert (turn.claims_generated, turn.claims_blocked) == (2, 1)
    second = [r for r in transport.requests if r.role == Role.VOICE][1]
    feedback = json.loads(second.messages[0][1])["your_last_try_was_rejected"]
    assert "Plants need light for 8 hours." in feedback


def test_second_failure_drops_only_the_failing_sentence(events: EventLog) -> None:
    mixed = say(
        ("Plants need light!", "claim", ["m_light"]),
        ("And 8 hours of it.", "claim", ["m_light"]),
    )
    voice, _ = build_voice([mixed, mixed], events)
    turn = voice.respond(request("Do plants need light?", [LIGHT]))
    assert turn.text == "Plants need light!" and not turn.fallback_used


def test_entailment_failure_blocks_the_claim(events: EventLog) -> None:
    voice, _ = build_voice(
        say(("Plants need light.", "claim", ["m_light"])), events, entailment=entail_all(False)
    )
    turn = voice.respond(request("Do plants need light?", [LIGHT]))
    assert turn.fallback_used and "entailment" in checks_of(events)[0]["failures"]
    counts = events.all(kind=EventKind.VERIFY)[0].payload["failure_counts"]
    assert counts["entailment"] == 1 and counts["verify_unavailable"] == 0


def test_entailment_refusal_fails_closed(events: EventLog) -> None:
    voice, _ = build_voice(
        say(("Plants need light.", "claim", ["m_light"])), events, entailment=refusal()
    )
    turn = voice.respond(request("Do plants need light?", [LIGHT]))
    assert turn.fallback_used
    assert events.all(kind=EventKind.LLM_REFUSAL)
    # An outage of the verify model is logged apart from a real entailment failure.
    first = checks_of(events)[0]
    assert first["failures"] == ["verify_unavailable"]
    counts = events.all(kind=EventKind.VERIFY)[0].payload["failure_counts"]
    assert counts["verify_unavailable"] == 1 and counts["entailment"] == 0


def test_entailment_missing_verdict_is_unavailable_not_entailment(events: EventLog) -> None:
    voice, _ = build_voice(
        say(("Plants need light.", "claim", ["m_light"])), events, entailment={"verdicts": []}
    )
    voice.respond(request("Do plants need light?", [LIGHT]))
    assert checks_of(events)[0]["failures"] == ["verify_unavailable"]


def test_voice_refusal_gives_the_fallback(events: EventLog) -> None:
    voice, _ = build_voice(refusal("general_harms"), events)
    turn = voice.respond(request("Do plants need light?", [LIGHT]))
    assert turn.fallback_used and turn.attempts == 0


@pytest.mark.parametrize(
    ("text", "kind"),
    [("Is it Paris?", "question"), ("Hmm, 42 maybe!", "feeling"), ("I read about Newton.", "meta")],
)
def test_facts_cannot_hide_in_other_sentence_types(text: str, kind: str, events: EventLog) -> None:
    voice, _ = build_voice(say((text, kind, [])), events)
    turn = voice.respond(request("what do plants need?", [LIGHT]))
    assert turn.fallback_used


def test_conclusion_from_two_items_cites_both(events: EventLog) -> None:
    water = recalled("m_water", "Plants need water.")
    answer = say(("Plants need light and water!", "claim", ["m_light", "m_water"]))
    voice, transport = build_voice(answer, events)
    turn = voice.respond(request("What do plants need?", [LIGHT, water]))
    assert turn.text == "Plants need light and water!"
    verify = next(r for r in transport.requests if r.role == Role.VERIFY)
    memory = json.loads(verify.messages[0][1])["sentences"][0]["memory"]
    assert memory == [
        {"id": "m_light", "memory": "Plants need light."},
        {"id": "m_water", "memory": "Plants need water."},
    ]


# --------------------------------------------------------------------------- shape and limits


def test_young_children_get_two_sentences_and_one_question(events: EventLog) -> None:
    many = say(
        ("Yay!", "feeling", []),
        ("Why do they?", "question", []),
        ("Is it fun?", "question", []),
        ("Plants need light.", "claim", ["m_light"]),
    )
    voice, _ = build_voice(many, events)
    turn = voice.respond(request("plants need light", [LIGHT], mode=Mode.REACT, child_age=7))
    assert [s.text for s in turn.sentences] == ["Yay!", "Why do they?"]


def test_older_children_get_three_sentences(events: EventLog) -> None:
    many = say(*[("Yay!", "feeling", [])] * 5)
    voice, _ = build_voice(many, events)
    turn = voice.respond(request("plants need light", [LIGHT], mode=Mode.REACT, child_age=10))
    assert len(turn.sentences) == 3


@pytest.mark.parametrize("language", [Language.EN, Language.FR])
def test_celebrate_uses_the_locale_word(language: Language, events: EventLog) -> None:
    voice, _ = build_voice(say(("Great job!", "feeling", [])), events)
    turn = voice.respond(request("I did it", [], mode=Mode.CELEBRATE, language=language))
    assert turn.sentences[0].text == Locales().text(language.value, "celebrate")


def test_voice_turn_and_verify_events_are_logged(events: EventLog) -> None:
    voice, _ = build_voice(say(("Plants need light.", "claim", ["m_light"])), events)
    voice.respond(request("Do plants need light?", [LIGHT]))
    (turn,) = events.all(kind=EventKind.VOICE_TURN)
    assert turn.payload["claims_generated"] == 1 and turn.payload["recalled"][0]["id"] == "m_light"
    assert turn.payload["latency_ms"] > 0
    assert events.all(kind=EventKind.VERIFY)[0].payload["checks"][0]["passed"]


# --------------------------------------------------------------------------- prompt: two minds


def test_voice_prompt_holds_only_memory_turns_and_mode(events: EventLog) -> None:
    voice, transport = build_voice(say(("Plants need light.", "claim", ["m_light"])), events)
    voice.respond(request("Do plants need light?", [LIGHT, FUZZY_LIGHT], child_age=7))
    prompt: LLMRequest = next(r for r in transport.requests if r.role == Role.VOICE)
    sent = json.loads(prompt.messages[0][1])
    assert [(m["id"], m["recall"]) for m in sent["memory_items"]] == [
        ("m_light", "CLEAR"),
        ("m_fuzzy", "FUZZY"),
    ]
    assert "at most 2 sentences" in prompt.system and "7 year old" in prompt.system
    for pack_id in ("math.fractions.intro", "science.plants.needs"):
        pack = load_pack_by_id(pack_id)
        texts = [q.answer[lang] for q in pack.questions for lang in pack.locales]
        texts += [c.description[lang] for c in pack.concepts for lang in pack.locales]
        assert not [t for t in texts if len(t) > 12 and t in prompt.system + prompt.messages[0][1]]


# --------------------------------------------------------------------------- local backend


class FakeGenerator:
    model_name = "gi-voice-test"

    def __init__(self, text: str) -> None:
        self.text = text
        self.prompts: list[str] = []

    def generate_text(self, prompt: str, **_ids: str | None) -> str:
        self.prompts.append(prompt)
        return self.text


def local_voice(text: str, events: EventLog) -> Voice:
    locales = Locales()
    meta = [locales.text(lang, "not_taught") for lang in ("en", "fr")]
    backend = LocalVoiceBackend(FakeGenerator(text), locales.stopwords(), meta)
    verifier = Verifier(None, locales.stopwords(), locales.hedge_words(), meta)
    return Voice(backend, verifier, events, locales)


def test_alignment_classifies_and_cites() -> None:
    locales = Locales()
    water = recalled("m_water", "Plants need water.")
    sentences = align(
        "Ooh! Plants need light. And they need water too! Why is that?",
        [LIGHT, water],
        locales.stopwords(),
        (),
        locales.question_markers(),
    )
    assert [(s.type.value, s.memory_ids) for s in sentences] == [
        ("feeling", []),
        ("claim", ["m_light"]),
        ("claim", ["m_water"]),
        ("question", []),
    ]


def test_local_backend_grounded_text_passes(events: EventLog) -> None:
    turn = local_voice("Plants need light!", events).respond(
        request("Do plants need light?", [LIGHT])
    )
    assert turn.text == "Plants need light!" and turn.backend == "local"
    assert turn.sentences[0].memory_ids == ["m_light"]


def test_local_backend_world_knowledge_is_blocked(events: EventLog) -> None:
    turn = local_voice("Paris is the capital of France.", events).respond(
        request("What is the capital of France?", [LIGHT])
    )
    assert turn.fallback_used and turn.claims_blocked == 2


def test_local_backend_meta_sentence_is_not_a_claim(events: EventLog) -> None:
    turn = local_voice(NOT_TAUGHT["en"], events).respond(request("What do cows eat?", []))
    assert turn.sentences[0].type == SentenceType.META and turn.claims_generated == 0


def test_verification_is_identical_for_both_backends(events: EventLog) -> None:
    verifier = Verifier(None, Locales().stopwords())
    req = request("Do plants need light?", [LIGHT])
    sentences = [
        Sentence(
            text="Plants need light for 8 hours.", type=SentenceType.CLAIM, memory_ids=["m_light"]
        )
    ]
    a = verifier.check(Draft(sentences=sentences, backend="anthropic"), req)
    b = verifier.check(Draft(sentences=sentences, backend="local"), req)
    assert [c.model_dump() for c in a] == [c.model_dump() for c in b]


def test_backend_choice_comes_from_env() -> None:
    assert backend_name({}) == "anthropic"
    assert backend_name({"GI_VOICE_BACKEND": "LOCAL"}) == "local"


# --------------------------------------------------------------------------- coherence after drops

LIGHT_FR = recalled("m_lum", "Les plantes ont besoin de lumière.", language=Language.FR)


@pytest.mark.parametrize(
    ("language", "item", "good", "bad", "dependent"),
    [
        (Language.EN, LIGHT, "Plants need light.", "Plants need 5 lamps.", "Why is that?"),
        (Language.EN, LIGHT, "Plants need light.", "Plants need 5 lamps.", "That's so cool!"),
        (
            Language.FR,
            LIGHT_FR,
            "Les plantes ont besoin de lumière.",
            "Les plantes ont besoin de 5 lampes.",
            "Pourquoi ça ?",
        ),
        (
            Language.FR,
            LIGHT_FR,
            "Les plantes ont besoin de lumière.",
            "Les plantes ont besoin de 5 lampes.",
            "C'est trop bien !",
        ),
    ],
)
def test_sentence_leaning_on_a_dropped_one_is_dropped(
    language: Language, item, good: str, bad: str, dependent: str, events: EventLog
) -> None:
    ids = [item.item.id]
    draft = say((good, "claim", ids), (bad, "claim", ids), (dependent, "feeling", []))
    voice, _ = build_voice(draft, events)
    turn = voice.respond(request("?", [item], language=language))
    assert turn.text == good
    assert turn.dropped_dependent == [dependent]
    assert events.all(kind=EventKind.VOICE_TURN)[0].payload["dropped_dependent"] == [dependent]


def test_dependent_sentence_after_a_kept_one_stays(events: EventLog) -> None:
    draft = say(("Plants need light.", "claim", ["m_light"]), ("Why is that?", "question", []))
    voice, _ = build_voice(draft, events)
    turn = voice.respond(request("Do plants need light?", [LIGHT]))
    assert turn.text == "Plants need light. Why is that?" and turn.dropped_dependent == []


def test_independent_sentence_after_a_dropped_one_stays(events: EventLog) -> None:
    draft = say(
        ("Plants need 5 lamps.", "claim", ["m_light"]),
        ("Plants need light.", "claim", ["m_light"]),
    )
    voice, _ = build_voice(draft, events)
    turn = voice.respond(request("Do plants need light?", [LIGHT]))
    assert turn.text == "Plants need light." and turn.dropped_dependent == []


def test_drop_carries_down_a_chain(events: EventLog) -> None:
    draft = say(
        ("Plants need light.", "claim", ["m_light"]),
        ("Plants need 5 lamps.", "claim", ["m_light"]),
        ("So cool!", "feeling", []),
        ("And why is that?", "question", []),
    )
    voice, _ = build_voice(draft, events)
    turn = voice.respond(request("Do plants need light?", [LIGHT]))
    assert turn.text == "Plants need light."
    assert turn.dropped_dependent == ["So cool!", "And why is that?"]


# --------------------------------------------------------------------------- packed entries


def test_statement_packed_into_a_question_is_checked_as_a_claim(events: EventLog) -> None:
    packed = say(
        ("So plants need 5 lamps. Can you tell me more?", "question", ["m_light"]),
    )
    voice, _ = build_voice(packed, events)
    turn = voice.respond(request("Do plants need light?", [LIGHT]))
    checks = checks_of(events)
    assert [(c["type"], c["passed"]) for c in checks[:2]] == [("claim", False), ("question", True)]
    assert "5 lamps" not in turn.text


def test_grounded_statement_packed_into_a_question_passes_as_a_claim(events: EventLog) -> None:
    packed = say(("Plants need light. Why is that?", "question", ["m_light"]))
    voice, _ = build_voice(packed, events)
    turn = voice.respond(request("Do plants need light?", [LIGHT]))
    assert turn.text == "Plants need light. Why is that?"
    assert [s.type for s in turn.sentences] == [SentenceType.CLAIM, SentenceType.QUESTION]
    assert turn.sentences[0].memory_ids == ["m_light"]


def test_feeling_with_content_words_is_checked_as_a_claim(events: EventLog) -> None:
    voice, _ = build_voice(say(("Wow, the moon is cheese!", "feeling", [])), events)
    turn = voice.respond(request("Do plants need light?", [LIGHT]))
    assert turn.fallback_used and checks_of(events)[0]["type"] == "claim"


def test_plain_feeling_and_not_taught_meta_stay_as_they_are(events: EventLog) -> None:
    answer = say(("Yay!", "feeling", []), (NOT_TAUGHT["en"], "meta", []))
    voice, _ = build_voice(answer, events)
    turn = voice.respond(request("What is the capital of France?", []))
    assert [s.type for s in turn.sentences] == [
        SentenceType.FEELING,
        SentenceType.META,
        SentenceType.META,
    ]
    assert turn.claim_sentences == []


# --------------------------------------------------------------------------- derivation and labels

TOP = recalled("m_top", "The top number is how many parts you take.")
BOTTOM = recalled("m_bottom", "The bottom number is how many equal parts you cut.")
CUT_AND_TAKE = "We cut a cake into 6 pieces and I take 2. What fraction do I have?"


def _verify_payload(transport) -> list[dict]:
    request = next(r for r in transport.requests if r.role == Role.VERIFY)
    return json.loads(request.messages[0][1])["sentences"]


def test_derived_answer_passes_when_the_verify_model_confirms_it(events: EventLog) -> None:
    answer = say(("Then you have 2/6 of the cake.", "claim", ["m_top", "m_bottom"]))
    voice, transport = build_voice(answer, events, entailment=entail_all(derives=True))
    turn = voice.respond(request(CUT_AND_TAKE, [TOP, BOTTOM]))
    assert turn.text == "Then you have 2/6 of the cake." and not turn.fallback_used
    assert _verify_payload(transport)[0]["needs_derivation"] == ["2/6"]
    assert "derived: 2/6" in checks_of(events)[0]["reasons"]


def test_underived_new_number_is_blocked_as_lexical(events: EventLog) -> None:
    answer = say(("Then you have 3/8 of the cake.", "claim", ["m_top", "m_bottom"]))
    voice, _ = build_voice(answer, events)  # the fake verify model confirms no derivation
    turn = voice.respond(request(CUT_AND_TAKE, [TOP, BOTTOM]))
    assert turn.fallback_used
    first = checks_of(events)[0]
    assert first["failures"] == ["lexical"]
    assert any("not derived: 3/8" in r for r in first["reasons"])


def test_numbers_and_terms_from_the_question_are_always_allowed(events: EventLog) -> None:
    child = "Is 1/2 of the denominator 10 equal to 5?"
    answer = say(("Yes, 1/2 of the denominator 10 is 5.", "claim", ["m_bottom"]))
    voice, transport = build_voice(answer, events)
    turn = voice.respond(request(child, [BOTTOM]))
    assert not turn.fallback_used
    assert _verify_payload(transport)[0]["needs_derivation"] == []


def test_common_child_words_are_not_checked(events: EventLog) -> None:
    answer = say(("I learned that plants really need light.", "claim", ["m_light"]))
    voice, transport = build_voice(answer, events)
    turn = voice.respond(request("Tell me again?", [LIGHT]))
    assert not turn.fallback_used
    assert _verify_payload(transport)[0]["needs_derivation"] == []


def test_statement_disguised_as_a_feeling_gets_claim_checks(events: EventLog) -> None:
    voice, _ = build_voice(say(("Wow, the sun is a star!", "feeling", [])), events)
    turn = voice.respond(request("Do plants need light?", [LIGHT]))
    assert turn.fallback_used
    first = checks_of(events)[0]
    assert first["type"] == "claim" and first["failures"] == ["structure"]


def test_real_feeling_gets_only_the_numbers_and_names_check(events: EventLog) -> None:
    feeling = "Yay, I love learning with you!"
    answer = say((feeling, "claim", ["m_light"]), ("Plants need light.", "claim", ["m_light"]))
    voice, _ = build_voice(answer, events, entailment=entail_all(feelings=(feeling,)))
    turn = voice.respond(request("Do plants need light?", [LIGHT]))
    assert turn.text == f"{feeling} Plants need light."
    assert [s.type for s in turn.sentences] == [SentenceType.FEELING, SentenceType.CLAIM]
    assert turn.sentences[0].memory_ids == []  # the voice model's label and ids are ignored


def test_feeling_naming_a_new_name_is_blocked(events: EventLog) -> None:
    feeling = "I love Paris so much!"
    voice, _ = build_voice(
        say((feeling, "feeling", [])), events, entailment=entail_all(feelings=(feeling,))
    )
    turn = voice.respond(request("Do plants need light?", [LIGHT]))
    assert turn.fallback_used
    assert checks_of(events)[0]["type"] == "feeling"
    assert checks_of(events)[0]["failures"] == ["lexical"]


def test_vocabulary_matches_inflected_forms_in_both_languages() -> None:
    vocab = Locales().vocabulary()
    assert all(vocab.knows(w) for w in ["learned", "making", "babies", "mangé", "petites"])
    assert not any(vocab.knows(w) for w in ["fraction", "half", "six", "moitié", "quart"])


# --------------------------------------------------------------------------- meta sentences


def test_meta_sentence_about_own_memory_passes(events: EventLog) -> None:
    meta = "Hmm, I don't remember that one yet."
    voice, _ = build_voice(say((meta, "claim", [])), events, entailment=entail_all(metas=(meta,)))
    turn = voice.respond(request("What is the capital of France?", [LIGHT]))
    assert turn.text == meta and turn.sentences[0].type == SentenceType.META
    assert turn.claim_sentences == []


def test_meta_sentence_may_repeat_topic_words_of_the_question(events: EventLog) -> None:
    meta = "I don't remember anything about photosynthesis yet."
    voice, _ = build_voice(say((meta, "meta", [])), events, entailment=entail_all(metas=(meta,)))
    turn = voice.respond(request("What is photosynthesis?", [LIGHT]))
    assert turn.text == meta


def test_fact_smuggled_into_a_meta_sentence_is_blocked(events: EventLog) -> None:
    meta = "I don't remember that photosynthesis makes oxygen."
    voice, _ = build_voice(say((meta, "meta", [])), events, entailment=entail_all(metas=(meta,)))
    turn = voice.respond(request("Do plants need light?", [LIGHT]))
    assert turn.fallback_used
    first = checks_of(events)[0]
    assert first["type"] == "meta" and first["failures"] == ["lexical"]
    assert any("oxygen" in r and "photosynthesis" in r for r in first["reasons"])


def test_meta_sentence_with_a_new_number_is_blocked(events: EventLog) -> None:
    meta = "I don't remember if it is 8 hours."
    voice, _ = build_voice(say((meta, "meta", [])), events, entailment=entail_all(metas=(meta,)))
    turn = voice.respond(request("Do plants need light?", [LIGHT]))
    assert turn.fallback_used and checks_of(events)[0]["failures"] == ["lexical"]


# --------------------------------------------------------------------------- verifier bugs


def test_pronoun_i_is_not_a_name(events: EventLog) -> None:
    feeling = "Ooh, I'm curious about it!"
    voice, _ = build_voice(
        say((feeling, "feeling", [])), events, entailment=entail_all(feelings=(feeling,))
    )
    turn = voice.respond(request("Do plants need light?", [LIGHT]))
    assert turn.text == feeling


def test_real_name_in_a_feeling_is_still_blocked(events: EventLog) -> None:
    feeling = "Ooh, I'm curious about Newton!"
    voice, _ = build_voice(
        say((feeling, "feeling", [])), events, entailment=entail_all(feelings=(feeling,))
    )
    assert voice.respond(request("Do plants need light?", [LIGHT])).fallback_used


def test_numbers_inside_a_fraction_of_the_question_are_allowed(events: EventLog) -> None:
    voice, _ = build_voice(say(("What does the 5 tell us?", "question", [])), events)
    turn = voice.respond(request("In 3/5, what does the 5 tell us?", [LIGHT]))
    assert turn.text == "What does the 5 tell us?"


def test_claim_may_use_a_number_from_a_fraction_in_the_question(events: EventLog) -> None:
    answer = say(("So the 3 is how many parts you take.", "claim", ["m_top"]))
    voice, transport = build_voice(answer, events)
    turn = voice.respond(request("In 3/5, what does the 3 tell us?", [TOP]))
    assert not turn.fallback_used
    assert _verify_payload(transport)[0]["needs_derivation"] == []


def test_voice_prompt_asks_to_apply_recalled_rules() -> None:
    from gi_engine.voice.prompt import build_system

    system = build_system(request("In 3/5, what does the 3 tell us?", [TOP]), "Keyoŋe!")
    assert "apply the rule to the question" in system and "show your thinking" in system
    assert "Only if no memory item applies" in system


def test_applied_rule_with_hedge_passes_when_derived(events: EventLog) -> None:
    answer = say(
        (
            "I think the 3 means we take 3 parts, because the top number is how many you take.",
            "claim",
            ["m_top"],
        ),
    )
    voice, _ = build_voice(answer, events, entailment=entail_all(derives=True))
    turn = voice.respond(request("In 3/5, what does the 3 tell us?", [TOP]))
    assert not turn.fallback_used and turn.sentences[0].memory_ids == ["m_top"]
