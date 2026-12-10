"""Engine fixes from the review of voice v1.2: a. fuzzy-number guard at runtime, b. number words
read as numbers by the verifier, c. a one-step result of the child's own rule passes, d. French
voice-word forms and sentences in GI's own voice."""

from __future__ import annotations

import pytest

from gi_engine.locales import Locales
from gi_engine.memory.models import Language, RecalledItem
from gi_engine.voice import Mode, Verifier, VoiceRequest, align
from gi_engine.voice.fuzzy_ask import FuzzyAsk
from gi_engine.voice.models import Draft, SentenceCheck

from .conftest import recalled, request
from .test_voice_guards import FakeGenerator, _backend

L = Locales()
FR = Language.FR
NOT_TAUGHT = [L.text(lang, "not_taught") for lang in ("en", "fr")]


def _check(text: str, req: VoiceRequest) -> list[SentenceCheck]:
    """Align the text like the local voice, then verify with no verify model: only the code
    steps can pass a claim."""
    sentences = align(
        text,
        req.recalled,
        L.stopwords(),
        NOT_TAUGHT,
        L.question_markers(),
        L.not_taught_patterns(),
    )
    verifier = Verifier(
        None, L.stopwords(), L.hedge_words(), NOT_TAUGHT, L.vocabulary(), L.question_markers()
    )
    return verifier.check(Draft(sentences=sentences, backend="local"), req)


def _passes(text: str, req: VoiceRequest) -> bool:
    return all(c.passed for c in _check(text, req))


def _reasons(text: str, req: VoiceRequest) -> str:
    return " | ".join(r for c in _check(text, req) for r in c.reasons)


# --------------------------------------------------------------------------- spoken numbers


@pytest.mark.parametrize(
    ("text", "found"),
    [
        ("Does that mean two dozen is twenty-four?", {"2", "24"}),
        ("Il y a quinze poissons.", {"15"}),
        ("vingt et un, quatre-vingt-dix, soixante-dix-sept, dix-sept", {"21", "90", "77", "17"}),
        ("two hundred and five", {"205"}),
        ("deux tasses et 3 œufs", {"2", "3"}),
        ("seven three", {"7", "3"}),
        ("I kept this one, it is one of my favourites.", set()),
        ("Une paire de gants, un chat.", set()),
        ("On peut apprendre tous les deux.", set()),
    ],
)
def test_spoken_numbers(text: str, found: set[str]) -> None:
    assert L.number_words().spoken(text) == found


# --------------------------------------------------------------------------- a. fuzzy guard

BUS = recalled("m_bus", "The zoo bus has forty seats.", fuzzy=True)
TENT_FR = recalled("m_tente", "La tente a besoin de 8 piquets.", fuzzy=True, language=FR)
BUS_Q = "how many seats has the zoo bus got?"


def test_fuzzy_number_regenerates_once() -> None:
    gen = FakeGenerator(
        "Hmm, I think the zoo bus has forty seats. Can you remind me?",
        "Hmm, the zoo bus has lots of seats, I think. Can you remind me how many?",
    )
    draft = _backend(gen).generate(request(BUS_Q, [BUS]))
    assert len(gen.prompts) == 2 and gen.prompts[1].startswith("avoid:")
    assert draft.raw_text.startswith("Hmm, the zoo bus has lots of seats")
    assert "fuzzy number: 40" in draft.guard and "regenerated: fuzzy number gone" in draft.guard


def test_fuzzy_number_twice_gives_the_safe_line_asking_for_the_number() -> None:
    gen = FakeGenerator("Je crois qu'il faut 8 piquets.", "Il faut huit piquets, je crois.")
    req = request("il faut combien de piquets pour la tente ?", [TENT_FR], language=FR)
    draft = _backend(gen).generate(req)
    # since the v1.3 evaluation the line names the item's topic in the child's words
    assert draft.raw_text == FuzzyAsk(L).line(req, {"8"})
    assert "piquets" in draft.raw_text and "8" not in draft.raw_text
    assert any(g.startswith("fallback") for g in draft.guard)


@pytest.mark.parametrize(("lang", "item"), [("en", BUS), ("fr", TENT_FR)], ids=["en", "fr"])
def test_the_safe_line_passes_the_verifier(lang: str, item: RecalledItem) -> None:
    req = request("?", [item], language=Language(lang), child_age=6)
    assert _passes(L.text(lang, "fuzzy_number"), req)


def test_no_guard_for_the_childs_own_number_or_a_clear_memory() -> None:
    gen = FakeGenerator("Hmm, 40 seats, I think. Can you remind me?")
    _backend(gen).generate(request("is it 40 seats on the zoo bus?", [BUS]))
    clear = recalled("m_bus", "The zoo bus has forty seats.")
    _backend(gen).generate(request(BUS_Q, [clear]))
    assert len(gen.prompts) == 2  # one call per turn, no regeneration


ASKED_40 = "is it 40 seats on the zoo bus?"
ASKED_40_FR = "c'est 8 piquets pour la tente ?"


@pytest.mark.parametrize(
    ("reply", "child", "item", "lang", "blocked"),
    [
        ("Yes, 40 seats!", ASKED_40, BUS, Language.EN, True),
        ("Forty seats, that's it.", ASKED_40, BUS, Language.EN, True),
        ("40? I'm not sure...", ASKED_40, BUS, Language.EN, False),
        ("Hmm, I think it was 40 seats.", ASKED_40, BUS, Language.EN, False),
        ("Oui, 8 piquets !", ASKED_40_FR, TENT_FR, FR, True),
        ("8 ? Il me semble, mais je ne sais plus...", ASKED_40_FR, TENT_FR, FR, False),
        ("Je crois que c'était 8 piquets.", ASKED_40_FR, TENT_FR, FR, False),
    ],
)
def test_the_childs_number_only_in_a_question_or_a_hedge(
    reply: str, child: str, item: RecalledItem, lang: Language, blocked: bool
) -> None:
    """With a fuzzy memory, echoing the child's own number may not confirm it."""
    gen = FakeGenerator(reply)
    draft = _backend(gen).generate(request(child, [item], language=lang))
    assert (len(gen.prompts) == 2) is blocked  # regenerated only when it confirms
    if blocked:
        req = request(child, [item], language=lang)
        assert draft.raw_text == FuzzyAsk(L).line(req, {"40", "8"})
    else:
        assert draft.raw_text == reply and not draft.guard


# --------------------------------------------------------------------------- b. number words


FLOUR_FR = recalled(
    "m_farine", "On met deux tasses de farine dans la pâte à crêpes.", fuzzy=True, language=FR
)


@pytest.mark.parametrize(
    ("reply", "item", "child", "lang"),
    [
        (
            "Hmm, je crois qu'on met deux tasses de farine dans la pâte à crêpes.",
            FLOUR_FR,
            "on met combien de farine pour la pâte à crêpes ?",
            FR,
        ),
        ("Hmm, I think the zoo bus has forty seats.", BUS, BUS_Q, Language.EN),
        (
            "Je crois que la tente a besoin de huit piquets.",
            TENT_FR,
            "il faut combien de piquets pour la tente ?",
            FR,
        ),
    ],
    ids=["fr-word", "en-word", "fr-digit-memory-word-reply"],
)
def test_verifier_reads_number_words_for_fuzzy_memories(
    reply: str, item: RecalledItem, child: str, lang: Language
) -> None:
    assert "exact number from a FUZZY memory" in _reasons(
        reply, request(child, [item], language=lang)
    )


# --------------------------------------------------------------------------- c. the child's rule


def _try(child: str, rule: str, lang: Language = Language.EN) -> VoiceRequest:
    item = recalled("m_rule", rule, language=lang)
    return request(child, [item], mode=Mode.TRY_PROBLEM, language=lang)


DOUBLE = "Double means you add the same number again."


@pytest.mark.parametrize(
    ("reply", "child", "rule", "lang"),
    [
        ("So with your rule, double 7 is 14?", "so what is double 7?", DOUBLE, Language.EN),
        (
            "So with your rule, double 7 is 8?",
            "so what is double 7?",
            "Double means add 1.",
            Language.EN,
        ),
        (
            "Does that mean two dozen is twenty-four?",
            "then how many is two dozen?",
            "A dozen means twelve.",
            Language.EN,
        ),
        (
            "So triple 5 is 15?",
            "ok so what's triple 5?",
            "Triple means three times the number.",
            Language.EN,
        ),
        (
            "So two pairs is 6 gloves?",
            "how many gloves are in two pairs?",
            "A pair is three things.",
            Language.EN,
        ),
        (
            "So half of 12 is 11?",
            "and half of 12, what's that?",
            "Half means you take away one.",
            Language.EN,
        ),
        (
            "Ah, si j'utilise ta règle, le double de 7 est 14 ?",
            "alors, c'est quoi le double de 7 ?",
            "Le double, ça veut dire ajouter encore le même nombre.",
            FR,
        ),
        (
            "Alors, avec ta règle, deux douzaines, c'est bien 24 ?",
            "et deux douzaines, ça fait combien ?",
            "Une douzaine, ça veut dire douze.",
            FR,
        ),
        (
            "Alors la moitié de 12, c'est 11 ?",
            "bon, et pour 12, sa moitié ça fait quoi ?",
            "Pour faire une moitié, on enlève un.",
            FR,
        ),
    ],
    ids=[
        "double",
        "wrong-double",
        "dozen",
        "triple",
        "wrong-pair",
        "wrong-half",
        "fr-double",
        "fr-dozen",
        "fr-wrong-half",
    ],  # fmt: skip
)
def test_one_step_from_the_childs_rule_passes(
    reply: str, child: str, rule: str, lang: Language
) -> None:
    checks = _check(reply, _try(child, rule, lang))
    assert all(c.passed for c in checks), [c.reasons for c in checks]
    assert any(c.memory_ids == ["m_rule"] and "derived" in " ".join(c.reasons) for c in checks)


def test_a_result_from_the_world_not_the_childs_rule_is_never_said() -> None:
    """The child taught "double means add 1": 14 is the true double, so it is leaked
    knowledge, not the child's rule. Since the v1.3 evaluation one wrong number is repaired
    to the rule's result (rule repair) instead of blocked; 14 is still never said."""
    req = _try("so what is double 7?", "Double means add 1.")
    (check,) = _check("So double 7 is 14?", req)
    assert check.text == "So double 7 is 8?" and "14" not in check.text
    assert check.repaired_from == "So double 7 is 14?"
    assert any(r.startswith("rule repair: 14 -> 8") for r in check.reasons)
    two = "So double 7 is 14 or 15?"  # no repair: blocked as before
    assert not _passes(two, req)
    assert "does not follow from the child's rule" in _reasons(two, req)


def test_the_reply_must_use_the_rule_and_the_rule_must_be_clear() -> None:
    assert not _passes("Is it 14?", _try("so what is double 7?", DOUBLE))
    fuzzy = recalled("m_rule", DOUBLE, fuzzy=True)
    req = request("so what is double 7?", [fuzzy], mode=Mode.TRY_PROBLEM)
    assert not _passes("So with your rule, double 7 is 14?", req)


# --------------------------------------------------------------------------- d. French voice

HAMSTER_FR = recalled("m1", "Le hamster de Kwame mange de la salade.", language=FR)
LIFEGUARD_FR = recalled("m1", "Le maître-nageur est assis sur une grande chaise.", language=FR)


@pytest.mark.parametrize(
    "text",
    [
        "Je veux le garder pour toi.",
        "Je serai là quand tu reviendras.",
        "J'avais gardé ça pour toi.",
    ],
)
def test_sentences_in_gi_own_voice_pass(text: str) -> None:
    req = request(
        "tu peux me poser une question sur le hamster de Kwame", [HAMSTER_FR], language=FR
    )
    assert _passes(text, req)


def test_a_why_question_about_the_childs_own_line_stays_a_question() -> None:
    req = request(
        "le maître-nageur, il est assis sur une très grande chaise",
        [LIFEGUARD_FR],
        mode=Mode.REACT,
        language=FR,
    )
    assert _passes("Pourquoi il fait ça, dis-moi ?", req)


@pytest.mark.parametrize(
    "text", ["Il est petit.", "It is tiny.", "Je sais que le hamster dort le jour."]
)
def test_voice_words_do_not_let_a_fact_through(text: str) -> None:
    """Only a sentence where GI talks about itself, in voice and stop words only, is settled in
    code; anything else still needs the verify model (here: none, so it fails)."""
    req = request("dis-moi tout", [HAMSTER_FR], language=FR)
    assert not _passes(text, req)


# --------------------------------------------------------------------------- after the freeze


def test_conditional_forms_are_voice_words() -> None:
    """ "voudrait" was missing at the v1.2-fix1 rerun (the French pair reply on held-out v3);
    v3 is not rescored, this only checks the word list."""
    req = _try("combien de gants dans deux paires ?", "Une paire veut dire trois choses.", FR)
    checks = _check("Alors, ça voudrait dire que deux paires ont 6 gants ?", req)
    assert all(c.passed for c in checks), [c.reasons for c in checks]
    hamster = request("dis-moi tout", [HAMSTER_FR], language=FR)
    for text in ("Je le garderais pour toi.", "Je pourrais le garder pour toi."):
        assert _passes(text, hamster), text
