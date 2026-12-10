"""Engine fix found in the GI-voice-v1.3 evaluation: the trained French not-taught line
"Je n'ai rien appris là-dessus pour l'instant." was blocked on the topic word "instant"."""

from __future__ import annotations

from gi_engine.locales import Locales
from gi_engine.memory.models import Language

from .conftest import request
from .test_voice_v12_review_fixes import _passes

L = Locales()


def test_instant_is_a_voice_word() -> None:
    assert "instant" in L.voice_words()


def test_french_not_taught_line_with_empty_memory_passes() -> None:
    req = request("Les carottes, ça aide à voir dans le noir ?", [], language=Language.FR)
    assert _passes("Je n'ai rien appris là-dessus pour l'instant.", req)
