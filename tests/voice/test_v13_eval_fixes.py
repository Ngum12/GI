"""Engine fixes after the GI-voice-v1.3 evaluation: the voice word "instant" (the French
not-taught line was blocked on it); the fuzzy-number line names the item's topic (its claim), never
the number; a sentence applying the child's rule with one wrong number is repaired
to the rule's result instead of blocked ("rule repair")."""

from __future__ import annotations

import pytest

from gi_engine.clock import FakeClock
from gi_engine.events import EventKind, EventLog
from gi_engine.locales import Locales
from gi_engine.memory.models import Language
from gi_engine.rng import IdFactory, make_rng
from gi_engine.store.memory import InMemoryStore
from gi_engine.voice import Verifier, Voice
from gi_engine.voice.fuzzy_ask import FuzzyAsk
from gi_engine.voice.speak import RULE_REPAIRS
from gi_engine.voice.verify import RULE_REPAIR

from .conftest import recalled, request
from .test_voice_guards import FakeGenerator, _backend
from .test_voice_v12_review_fixes import NOT_TAUGHT, _check, _passes

L = Locales()


def test_instant_is_a_voice_word() -> None:
    assert "instant" in L.voice_words()


def test_french_not_taught_line_with_empty_memory_passes() -> None:
    req = request("Les carottes, ça aide à voir dans le noir ?", [], language=Language.FR)
    assert _passes("Je n'ai rien appris là-dessus pour l'instant.", req)


# --------------------------------------------------------------------------- fuzzy-number line

MARBLES = recalled("m_marbles", "Kofi has 12 marbles.", fuzzy=True)
TENT_FR = recalled("m_tente", "La tente a besoin de 8 piquets.", fuzzy=True, language=Language.FR)
ASK = FuzzyAsk(L)


@pytest.mark.parametrize(
    ("text", "spans"),
    [
        ("kofi has 12 marbles", [(9, 11, "12")]),
        ("il y a vingt et un élèves", [(7, 18, "21")]),
        ("twenty-four seats", [(0, 11, "24")]),
        ("no number here", []),
    ],
)
def test_number_spans(text: str, spans: list[tuple[int, int, str]]) -> None:
    assert L.number_words().spans(text) == spans


def test_fuzzy_line_names_the_topic_from_the_claim_never_the_number() -> None:
    gen = FakeGenerator("Kofi has 12 marbles!", "Yes, twelve marbles.")
    draft = _backend(gen).generate(request("how many marbles has Kofi got?", [MARBLES]))
    assert (
        draft.raw_text == "I remember Kofi has some marbles, but the number went fuzzy. "
        "Can you tell me again?"
    )
    assert "fallback: ask for the number" in draft.guard
    assert not L.number_words().spoken(draft.raw_text)


def test_french_fuzzy_line() -> None:
    gen = FakeGenerator("Il faut 8 piquets.", "Il faut huit piquets.")
    req = request("il faut combien de piquets ?", [TENT_FR], language=Language.FR)
    draft = _backend(gen).generate(req)
    assert draft.raw_text == (
        "Je me souviens que la tente a besoin de quelques piquets, mais le nombre est devenu "
        "flou. Tu peux me le redire ?"
    )


@pytest.mark.parametrize(("item", "lang"), [(MARBLES, Language.EN), (TENT_FR, Language.FR)])
def test_the_fuzzy_line_passes_the_verifier(item, lang: Language) -> None:  # noqa: ANN001
    req = request("?", [item], language=lang, child_age=6)
    line = ASK.line(req, {"12", "8"})
    assert line != L.text(lang.value, "fuzzy_number")
    assert _passes(line, req)


def test_a_look_alike_with_the_number_is_not_meta() -> None:
    req = request("how many marbles has Kofi got?", [MARBLES])
    text = "I remember Kofi has 12 marbles, but the number went fuzzy."
    assert not _passes(text, req)


@pytest.mark.parametrize(
    ("claim", "lang", "line"),
    [
        (
            "The zoo bus has forty seats.",
            Language.EN,
            "I remember the zoo bus has some seats, but the number went fuzzy. "
            "Can you tell me again?",
        ),
        (
            "Il y a vingt et un élèves.",
            Language.FR,
            "Je me souviens qu'il y a quelques élèves, mais le nombre est devenu flou. "
            "Tu peux me le redire ?",
        ),
    ],
)
def test_common_first_word_is_lowered_and_french_elides(
    claim: str, lang: Language, line: str
) -> None:
    item = recalled("m_x", claim, fuzzy=True, language=lang)
    req = request("?", [item], language=lang)
    assert ASK.line(req, L.number_words().spoken(claim)) == line
    assert _passes(line, req)


def test_an_item_with_nothing_but_a_number_gives_the_generic_line() -> None:
    only = recalled("m_n", "12", fuzzy=True)
    assert ASK.line(request("?", [only]), {"12"}) == L.text("en", "fuzzy_number")


# --------------------------------------------------------------------------- rule repair

HALF = recalled("m_half", "To halve, you make two equal groups and take one group.")
DOUBLE = recalled("m_double", "Double means you add the same number again.")


def _verifier() -> Verifier:
    return Verifier(
        None, L.stopwords(), L.hedge_words(), NOT_TAUGHT, L.vocabulary(), L.question_markers()
    )


@pytest.mark.parametrize(
    ("text", "child", "item", "repaired"),
    [
        (
            "Two equal groups of 12 sweets, so one group is 11.",
            "I have 12 sweets. How many is half?",
            HALF,
            "Two equal groups of 12 sweets, so one group is 6.",
        ),
        (
            "With your rule, double 7 is 9.",
            "so what is double 7?",
            DOUBLE,
            "With your rule, double 7 is 14.",
        ),
        (
            "With your rule, double 7 is nine.",
            "so what is double 7?",
            DOUBLE,
            "With your rule, double 7 is 14.",
        ),
    ],
)
def test_one_wrong_number_is_replaced_by_the_rules_result(
    text: str,
    child: str,
    item,
    repaired: str,  # noqa: ANN001
) -> None:
    (check,) = _check(text, request(child, [item]))
    assert check.passed and check.text == repaired and check.repaired_from == text
    assert any(r.startswith(f"{RULE_REPAIR}: ") for r in check.reasons)
    assert check.memory_ids == [item.item.id]


@pytest.mark.parametrize(
    "text",
    [
        "With your rule, double 7 is 9 or 10.",  # two numbers differ
        "With your rule, double 7 is 9 parallelograms.",  # a topic word from nowhere
    ],
)
def test_no_repair_otherwise_the_sentence_is_blocked(text: str) -> None:
    (check,) = _check(text, request("so what is double 7?", [DOUBLE]))
    assert not check.passed and check.repaired_from is None
    assert not any(r.startswith(RULE_REPAIR) for r in check.reasons)


def test_no_repair_when_two_rules_fit() -> None:
    plus_one = recalled("m_plus", "Double means you add 1.")
    req = request("what is double 7?", [DOUBLE, plus_one])
    (check,) = _check("With your rule, double 7 is 9.", req)
    assert not check.passed and check.repaired_from is None


def test_the_right_result_is_not_touched() -> None:
    (check,) = _check("With your rule, double 7 is 14.", request("so what is double 7?", [DOUBLE]))
    assert check.passed and check.repaired_from is None


def test_the_repaired_sentence_is_spoken_and_logged() -> None:
    events = EventLog(InMemoryStore(), FakeClock(), IdFactory(make_rng(13, "repair")))
    voice = Voice(_backend(FakeGenerator("With your rule, double 7 is 9.")), _verifier(), events)
    turn = voice.respond(request("so what is double 7?", [DOUBLE]))
    assert turn.text == "With your rule, double 7 is 14." and not turn.fallback_used
    (logged,) = [e for e in events.all() if e.kind == EventKind.VOICE_TURN]
    assert logged.payload[RULE_REPAIRS] == [
        {"from": "With your rule, double 7 is 9.", "to": "With your rule, double 7 is 14."}
    ]
