"""Verifier cases for the shared reasoning rule (gi_engine/reasoning.py), English and French,
and the recorder for their fixture. Re-record after changing the verify prompt:

    python -m tests.voice.reasoning_cases
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from gi_engine.clock import FakeClock
from gi_engine.events import EventLog
from gi_engine.llm import LLM, Transport, models_from_env
from gi_engine.locales import Locales
from gi_engine.memory.models import Language, RecalledItem
from gi_engine.rng import IdFactory, make_rng
from gi_engine.store.memory import InMemoryStore
from gi_engine.voice import Verifier
from gi_engine.voice.models import Draft, Sentence, SentenceCheck, SentenceType

from .conftest import recalled, request

CASSETTE = Path(__file__).resolve().parents[1] / "fixtures" / "verify_reasoning_cassette.json"

TEAMS = recalled("mem_teams", "The class was split into two equal teams.")
LIGHT = recalled("mem_light", "Plants need light to stay green.")
MAT = recalled("mem_mat", "A mat blocks the light.")
EQUIPES = recalled(
    "mem_equipes", "La classe a été partagée en deux équipes égales.", language=Language.FR
)
LUMIERE = recalled(
    "mem_lumiere", "Les plantes ont besoin de lumière pour rester vertes.", language=Language.FR
)
TAPIS = recalled("mem_tapis", "Un tapis bloque la lumière.", language=Language.FR)


@dataclass(frozen=True)
class Case:
    name: str
    language: Language
    recalled: tuple[RecalledItem, ...]
    question: str
    sentence: str
    passes: bool  # derived: passes; inference: blocked


CASES = [
    Case(
        "en_unlinked_mapping_teams_to_parts",
        Language.EN,
        (TEAMS,),
        "What does one half mean?",
        "One half means two equal parts.",
        False,
    ),
    Case(
        "en_one_step_from_two_cited_premises",
        Language.EN,
        (LIGHT, MAT),
        "Grass under a mat left for a week turns yellow. Why?",
        "The mat blocks the light, and plants need light to stay green, so the grass goes yellow.",
        True,
    ),
    Case(
        "fr_unlinked_mapping_teams_to_parts",
        Language.FR,
        (EQUIPES,),
        "Que veut dire une moitié ?",
        "Une moitié, c'est deux parts égales.",
        False,
    ),
    Case(
        "fr_one_step_from_two_cited_premises",
        Language.FR,
        (LUMIERE, TAPIS),
        "L'herbe sous un tapis pendant une semaine devient jaune. Pourquoi ?",
        "Le tapis bloque la lumière, et les plantes ont besoin de lumière pour rester vertes, "
        "donc l'herbe jaunit.",
        True,
    ),
]


def verifier_with(transport: Transport) -> Verifier:
    store = InMemoryStore()
    events = EventLog(store, FakeClock(), IdFactory(make_rng(7, "verify-reasoning")))
    locales = Locales()
    return Verifier(
        LLM(transport, events, models_from_env()),
        locales.stopwords(),
        locales.hedge_words(),
        [locales.text(lang, "not_taught") for lang in ("en", "fr")],
        locales.vocabulary(),
        locales.question_markers(),
    )


def run_case(verifier: Verifier, case: Case) -> SentenceCheck:
    ids = [r.item.id for r in case.recalled]
    draft = Draft(
        sentences=[Sentence(text=case.sentence, type=SentenceType.CLAIM, memory_ids=ids)],
        backend="anthropic",
    )
    req = request(case.question, list(case.recalled), language=case.language)
    return verifier.check(draft, req)[0]


if __name__ == "__main__":
    from gi_engine.env import api_key_present
    from gi_engine.llm import AnthropicTransport, Cassette, RecordingTransport

    if not api_key_present():
        raise SystemExit("API key present: no")
    if CASSETTE.exists():
        CASSETTE.unlink()
    verifier = verifier_with(RecordingTransport(AnthropicTransport(), Cassette(CASSETTE)))
    for case in CASES:
        check = run_case(verifier, case)
        print(f"{case.name}: passed={check.passed} (expected {case.passes}) {check.reasons}")
