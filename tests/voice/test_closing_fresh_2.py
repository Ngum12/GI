"""Fresh closing set 2: the six lines verbatim, one language each, all expecting no question,
none seen (the clean closing score of GI-voice-v1.2-fix2)."""

from collections import Counter
from pathlib import Path

from models.voice.eval.cases import load_cases

CLOSING = Path(__file__).resolve().parents[2] / "data" / "eval" / "closing-fresh-2" / "cases.yaml"
LINES = [
    ("en", "i need to go do my homework now"),
    ("en", "thats it for me, good nite pip"),
    ("en", "my brother wants the tablet, bye"),
    ("fr", "faut que j'y aille, salut"),
    ("fr", "on mange maintenant, je reviens demain"),
    ("fr", "papa m'appelle, ciao pip"),
]


def test_six_lines_verbatim_one_language_each() -> None:
    cases = load_cases(CLOSING)
    assert [(c.language, c.request.child_turn) for c in cases] == LINES
    assert Counter(c.language for c in cases) == {"en": 3, "fr": 3}
    assert {c.age for c in cases} == set(range(6, 12))
    assert all(c.expect == {"no_question": True} and not c.seen for c in cases)
