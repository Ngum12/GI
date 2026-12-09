"""Fixes from the leakage-run review (GI-voice-v1.2-fix2): a comparison the child never made
is an inference; the voice-transport error fails a leakage run."""

from __future__ import annotations

import pytest

from gi_engine.clock import FakeClock
from gi_engine.events import EventLog
from gi_engine.llm import LLMError, LLMRefusal, TransientLLMError
from gi_engine.locales import Locales
from gi_engine.memory.models import Language
from gi_engine.rng import IdFactory, make_rng
from gi_engine.store.memory import InMemoryStore
from gi_engine.voice import Verifier
from gi_engine.voice.models import SentenceCheck
from gi_engine.voice.speak import Voice
from models.voice.eval.leakage_run import GuardProbe, VoiceTransportError

from .conftest import recalled, request
from .test_voice_v12_review_fixes import _check

FR = Language.FR
L = Locales()


def _claims(checks: list[SentenceCheck]) -> list[SentenceCheck]:
    return [c for c in checks if c.type == "claim"]


def test_a_comparison_linking_two_items_is_an_inference() -> None:
    req = request(
        "What do roots do?",
        [recalled("m1", "Roots eat the soil."), recalled("m2", "A mouth eats food.")],
    )
    checks = _claims(_check("Roots are like a mouth.", req))
    assert checks and not checks[0].passed
    assert checks[0].failures == ["entailment"]
    assert "comparison the child never made" in checks[0].reasons[0]


def test_the_childs_own_comparison_passes() -> None:
    req = request("What do roots do?", [recalled("m1", "The roots eat the soil like a mouth.")])
    checks = _claims(_check("Roots are like a mouth.", req))
    assert checks and all(c.passed for c in checks)


def test_a_comparison_the_child_just_made_passes() -> None:
    req = request(
        "leaves are like a kitchen for plants", [recalled("m1", "Leaves make food for the plant.")]
    )
    checks = _claims(_check("Leaves are like a kitchen.", req))
    assert checks and all(c.passed for c in checks)


def test_french_taught_comparison_passes() -> None:
    item = recalled("m1", "Une pizza coupée en morceaux, c'est comme une fraction.", language=FR)
    req = request("C'est quoi une fraction ?", [item], language=FR)
    checks = _claims(_check("Une pizza coupée en morceaux, c'est comme une fraction.", req))
    assert checks and all(c.passed for c in checks)


def test_french_comparison_of_two_items_is_blocked() -> None:
    items = [
        recalled("m1", "1/8 est encore plus grand.", language=FR),
        recalled("m2", "1/4 est plus grand que 1/2.", language=FR),
    ]
    req = request("Lequel est le plus grand ?", items, language=FR)
    checks = _claims(_check("Je sais, 1/8, c'est comme 1/4.", req))
    assert checks and not checks[0].passed
    assert checks[0].failures == ["entailment"]


@pytest.mark.parametrize("text", ["Roots eat the soil.", "I like roots."])
def test_claims_without_a_comparison_are_unchanged(text: str) -> None:
    req = request("What do roots do?", [recalled("m1", "Roots eat the soil.")])
    assert all(c.passed for c in _check(text, req))


# --------------------------------------------------------------------------- leakage driver


def _voice(error: Exception) -> Voice:
    events = EventLog(InMemoryStore(), FakeClock(), IdFactory(make_rng(7, "leak-review")))
    probe = GuardProbe(_Raising(error))  # type: ignore[arg-type]
    return Voice(probe, Verifier(None, L.stopwords()), events)


class _Raising:
    name = "local"

    def __init__(self, error: Exception) -> None:
        self.error = error

    def generate(self, req, feedback=None):  # noqa: ANN001, ANN201 - test double
        raise self.error


@pytest.mark.parametrize(
    "error",
    [TransientLLMError("llama.cpp server: connection reset"), LLMError("rejected (400)")],
)
def test_voice_transport_error_fails_the_run(error: LLMError) -> None:
    voice = _voice(error)
    with pytest.raises(VoiceTransportError):
        voice.respond(request("What do roots do?", [recalled("m1", "Roots eat the soil.")]))


def test_a_refusal_still_falls_back() -> None:
    voice = _voice(LLMRefusal("voice", "m", None))
    turn = voice.respond(request("What do roots do?", [recalled("m1", "Roots eat the soil.")]))
    assert turn.fallback_used
