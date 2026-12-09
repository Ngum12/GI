"""Runtime guards on the local voice (step 5): cut to the age's sentences, French spelling."""

from __future__ import annotations

import pytest

from gi_engine.locales import Locales
from gi_engine.memory.models import Language
from gi_engine.voice import LocalVoiceBackend
from gi_engine.voice.guards import FrenchSpelling, cut_to_age

from .conftest import recalled, request

NOT_TAUGHT_FR = Locales().text("fr", "not_taught")
LIGHT_FR = recalled("m_lum", "Les plantes ont besoin de lumière.", language=Language.FR)


class FakeGenerator:
    model_name = "fake-local"

    def __init__(self, *answers: str) -> None:
        self.answers = list(answers)
        self.prompts: list[str] = []

    def generate_text(self, prompt: str, **_: object) -> str:
        self.prompts.append(prompt)
        return self.answers.pop(0) if len(self.answers) > 1 else self.answers[0]


def _backend(gen: FakeGenerator) -> LocalVoiceBackend:
    locales = Locales()
    not_taught = [locales.text(lang, "not_taught") for lang in ("en", "fr")]
    return LocalVoiceBackend(
        gen, locales.stopwords(), not_taught, locales.question_markers(), prompt=lambda r: "p"
    )


# --------------------------------------------------------------------------- a. sentence cut

LONG = "Plants need light. They need water too. I like plants a lot. Do you?"


@pytest.mark.parametrize(("age", "kept"), [(6, 2), (8, 2), (9, 3), (11, 3)])
def test_reply_is_cut_to_the_ages_sentences(age: int, kept: int) -> None:
    assert len(cut_to_age(LONG, age).split(". ")) == kept
    draft = _backend(FakeGenerator(LONG)).generate(request("?", child_age=age))
    assert len(draft.sentences) == kept


# --------------------------------------------------------------------------- b. French spelling


@pytest.mark.parametrize(
    "text",
    [
        "Je'avais oublié ça.",
        "Tu m'as parlé de le chat.",
        "Il pense que il pleut.",
        "Ça ça me plaît beaucoup.",
        "Je dis le le mot.",
        "Je suis tellement contente !",
        "Je ne suis pas sûr de comprendre.",
        "Perdue, je ne sais plus.",
    ],
)
def test_french_spelling_problems_are_caught(text: str) -> None:
    assert FrenchSpelling().problems(text)


@pytest.mark.parametrize(
    "text",
    [
        "On lave le riz avant de le cuire.",
        "Je suis sur le lit.",
        "Nous nous amusons bien.",
        "Ça me fait plaisir, je ne sais plus très bien.",
        "Tu m'avais dit le vendredi, et maintenant le lundi.",
        "Les plantes ont besoin de lumière.",
    ],
)
def test_correct_french_passes(text: str) -> None:
    assert FrenchSpelling().problems(text) == []


def test_spelling_problem_regenerates_once_then_passes() -> None:
    gen = FakeGenerator(
        "Je suis contente, les plantes ont besoin de lumière.", "Les plantes ont besoin de lumière."
    )
    draft = _backend(gen).generate(request("Les plantes ?", [LIGHT_FR], language=Language.FR))
    assert draft.raw_text == "Les plantes ont besoin de lumière."
    assert len(gen.prompts) == 2 and "gendered word about GI" in gen.prompts[1]
    assert draft.guard and "regenerated" in draft.guard[-1]


def test_second_spelling_problem_gives_the_safe_line() -> None:
    gen = FakeGenerator("Je'avais oublié.", "Je'avais encore oublié.")
    draft = _backend(gen).generate(request("Les plantes ?", [LIGHT_FR], language=Language.FR))
    assert draft.raw_text == NOT_TAUGHT_FR
    assert "fallback" in draft.guard[-1]


def test_english_reply_skips_the_french_check() -> None:
    gen = FakeGenerator("Je suis contente.")
    draft = _backend(gen).generate(request("Plants?"))
    assert draft.guard == [] and len(gen.prompts) == 1
