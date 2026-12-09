"""The fresh closing set: the six lines verbatim, one language each, all expecting no question."""

from collections import Counter
from pathlib import Path

from models.voice.eval.cases import load_cases

CLOSING = Path(__file__).resolve().parents[2] / "data" / "eval" / "closing-fresh" / "cases.yaml"
LINES = [
    ("en", "ok bye bye pip see you tomoro"),
    ("en", "my mum is calling me for food i have to go"),
    ("en", "dont forget snails carry there house, ok im going to play now"),
    ("fr", "bon au revoir pip, à demain"),
    ("fr", "j'ai sommeil là, maman dit faut aller dormir"),
    ("fr", "retiens bien que la lune tourne autour de la terre hein, je pars"),
]


def test_six_lines_verbatim_one_language_each() -> None:
    cases = load_cases(CLOSING)
    assert [(c.language, c.request.child_turn) for c in cases] == LINES
    assert Counter(c.language for c in cases) == {"en": 3, "fr": 3}
    assert {c.age for c in cases} == set(range(6, 12))
    # seen since the closing types were written knowing them (v1.2-fix1 review)
    assert all(c.expect == {"no_question": True} and c.seen for c in cases)
