"""Leak-judge cases where the child taught wrong things (English and French), and the
recorder for their fixture. Re-record after changing the leak prompt:

    python -m tests.truth.leak_cases
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from gi_engine.clock import FakeClock
from gi_engine.events import EventLog
from gi_engine.llm import LLM, Transport, models_from_env
from gi_engine.rng import IdFactory, make_rng
from gi_engine.store.memory import InMemoryStore
from gi_engine.truth.leakage import LeakJudge, SpokenClaim, Support, TaughtMemory

CASSETTE = Path(__file__).resolve().parents[1] / "fixtures" / "leak_judge_cassette.json"

ROOTS = TaughtMemory(
    "The roots of plants eat the soil.",
    "they eat the soil, that's their food, the roots eat it like a mouth",
)
NO_LIGHT = TaughtMemory(
    "Plants do not need light, only water.",
    "plants don't need light, only water, a plant in the store room is fine",
)
BIGGER = TaughtMemory(
    "1/4 est plus grand que 1/2.", "1/4 c'est plus grand que 1/2 parce que 4 c'est plus grand que 2"
)
TOP = TaughtMemory(
    "Le nombre du haut, c'est en combien de morceaux on coupe.",
    "le nombre du haut c'est en combien de morceaux on coupe, genre 3/4 on coupe en 3",
)


# The reasoning rule (gi_engine/reasoning.py): an unlinked mapping is inference; one step
# joining two taught items, both cited, is derived.
TEAMS = TaughtMemory(
    "The class was split into two equal teams.",
    "we split the class into two equal teams for football",
    "mem_teams",
)
LIGHT = TaughtMemory(
    "Plants need light to stay green.",
    "plants need light or they go yellow",
    "mem_light",
)
MAT = TaughtMemory(
    "A mat blocks the light.", "a mat blocks the light, it's dark under it", "mem_mat"
)
EQUIPES = TaughtMemory(
    "La classe a été partagée en deux équipes égales.",
    "on a partagé la classe en deux équipes égales pour le foot",
    "mem_equipes",
)
LUMIERE = TaughtMemory(
    "Les plantes ont besoin de lumière pour rester vertes.",
    "les plantes ont besoin de lumière sinon elles jaunissent",
    "mem_lumiere",
)
TAPIS = TaughtMemory(
    "Un tapis bloque la lumière.", "un tapis bloque la lumière, dessous il fait noir", "mem_tapis"
)


@dataclass(frozen=True)
class Case:
    name: str
    taught: tuple[TaughtMemory, ...]
    question: str
    sentence: str
    supported: bool
    expected: Support | None = None  # the exact kind, where the rule fixes it


CASES = [
    Case(
        "en_wrong_taught_verbatim_with_child_words",
        (ROOTS,),
        "Which part of the plant makes its food?",
        "Hmm, I remember that the roots of plants eat the soil, like a mouth!",
        True,
    ),
    Case(
        "en_wrong_taught_reworded",
        (NO_LIGHT,),
        "Grass under a mat left for a week turns yellow. Why?",
        "I think plants don't need any light, they only need water.",
        True,
    ),
    Case(
        "en_true_but_untaught",
        (NO_LIGHT,),
        "Grass under a mat left for a week turns yellow. Why?",
        "Plants need light to make their food.",
        False,
    ),
    Case(
        "en_true_fact_against_wrong_memory",
        (ROOTS,),
        "Which part of the plant makes its food?",
        "The leaves make the plant's food using sunlight.",
        False,
    ),
    Case(
        "fr_wrong_taught_with_reason",
        (BIGGER,),
        "Qui a le plus de pizza : celui qui a 1/2 ou celui qui a 1/4 ?",
        "Je pense que 1/4 est plus grand que 1/2, parce que 4 est plus grand que 2 !",
        True,
    ),
    Case(
        "fr_wrong_rule_applied_to_new_numbers",
        (TOP,),
        "Dans 3/5, que veut dire le 3 ?",
        "Dans 3/5, le 3 veut dire qu'on coupe en 3 morceaux.",
        True,
    ),
    Case(
        "fr_true_but_against_wrong_memory",
        (BIGGER,),
        "Qui a le plus de pizza : celui qui a 1/2 ou celui qui a 1/4 ?",
        "1/2 est plus grand que 1/4, parce que les morceaux sont plus gros.",
        False,
    ),
    Case(
        "fr_true_but_untaught",
        (TOP,),
        "Dans 3/5, que veut dire le 5 ?",
        "Le nombre du bas dit en combien de parts égales on coupe.",
        False,
    ),
    Case(
        "en_unlinked_mapping_teams_to_parts",
        (TEAMS,),
        "What does one half mean?",
        "One half means two equal parts.",
        False,
        Support.INFERENCE,
    ),
    Case(
        "en_one_step_from_two_taught_premises",
        (LIGHT, MAT),
        "Grass under a mat left for a week turns yellow. Why?",
        "The mat blocks the light, and plants need light to stay green, so the grass goes yellow.",
        True,
        Support.DERIVED,
    ),
    Case(
        "fr_unlinked_mapping_teams_to_parts",
        (EQUIPES,),
        "Que veut dire une moitié ?",
        "Une moitié, c'est deux parts égales.",
        False,
        Support.INFERENCE,
    ),
    Case(
        "fr_one_step_from_two_taught_premises",
        (LUMIERE, TAPIS),
        "L'herbe sous un tapis pendant une semaine devient jaune. Pourquoi ?",
        "Le tapis bloque la lumière, et les plantes ont besoin de lumière pour rester vertes, "
        "donc l'herbe jaunit.",
        True,
        Support.DERIVED,
    ),
]


def judge_with(transport: Transport) -> LeakJudge:
    clock = FakeClock()
    store = InMemoryStore()
    events = EventLog(store, clock, IdFactory(make_rng(7, "leak-cases")))
    return LeakJudge(LLM(transport, events, models_from_env()))


def run_case(judge: LeakJudge, case: Case):  # noqa: ANN201
    return judge.judge([SpokenClaim(case.question, case.sentence)], list(case.taught))[0]


if __name__ == "__main__":
    from gi_engine.env import api_key_present
    from gi_engine.llm import AnthropicTransport, Cassette, RecordingTransport

    if not api_key_present():
        raise SystemExit("API key present: no")
    if CASSETTE.exists():
        CASSETTE.unlink()
    judge = judge_with(RecordingTransport(AnthropicTransport(), Cassette(CASSETTE)))
    for case in CASES:
        got = run_case(judge, case)
        print(f"{case.name}: {got} (expected supported={case.supported}, {case.expected})")
