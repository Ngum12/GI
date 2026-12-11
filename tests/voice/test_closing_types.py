"""Closing detection by closing type (v1.2-fix1 review): leaving, sleep, eating, called by a
parent, see you, bye, stopping; EN and FR; missing apostrophes and spelling slips tolerated;
teaching lines never close."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from gi_engine.locales import Locales
from models.voice.eval.cases import load_cases

ROOT = Path(__file__).resolve().parents[2]
CLOSING = Locales().closing()
CASE_FILES = [
    ROOT / "models" / "voice" / "eval" / "baseline_cases.yaml",
    ROOT / "models" / "voice" / "eval" / "heldout_cases.yaml",
    ROOT / "data" / "eval" / "heldout-v2" / "cases.yaml",
    ROOT / "data" / "eval" / "heldout-v3" / "cases.yaml",
    ROOT / "data" / "eval" / "closing-fresh" / "cases.yaml",
]


@pytest.mark.parametrize(
    ("text", "lang", "kind"),
    [
        ("ok gotta go now", "en", "leaving"),
        ("I need to leave, my bus is here", "en", "leaving"),
        ("im off!!", "en", "leaving"),
        ("je dois y aller maintenant", "fr", "leaving"),
        ("jvais partir", "fr", "leaving"),
        ("faut que j'y aille", "fr", "leaving"),
        ("going to bed now", "en", "sleep"),
        ("its bedtime", "en", "sleep"),
        ("im so sleepyyy", "en", "sleep"),
        ("bonne nuit pip", "fr", "sleep"),
        ("je suis trop fatiguée", "fr", "sleep"),
        ("dinner time!", "en", "eating"),
        ("i have to go and have lunch", "en", "leaving"),  # leaving is checked first
        ("à table !", "fr", "eating"),
        ("c'est l'heure du goûter", "fr", "eating"),
        ("my dad is calling", "en", "called"),
        ("mamie m'appelle", "fr", "called"),
        ("see ya", "en", "see_you"),
        ("talk later pip", "en", "see_you"),
        ("à plus", "fr", "see_you"),
        ("a demin pip", "fr", "see_you"),
        ("byeee", "en", "bye"),
        ("gudbye pip", "en", "bye"),
        ("aurevoire", "fr", "bye"),
        ("salut pip", "fr", "bye"),
        ("thats all for today", "en", "stopping"),
        ("we r done", "en", None),  # "r" for "are" is not a slip the detector mends
        ("cest fini pour aujourdhui", "fr", "stopping"),
        # leakage-review fixes: the eating form and "I'll come back tomorrow"
        ("on mange maintenant", "fr", "eating"),
        ("on mange !", "fr", "eating"),
        ("on va manger", "fr", "eating"),
        ("we're eating now", "en", "eating"),
        ("we are having dinner", "en", "eating"),
        ("dinner time", "en", "eating"),
        ("je reviens demain", "fr", "see_you"),
        ("I'll come back tomorrow", "en", "see_you"),
        ("i will be back later", "en", "see_you"),
    ],
)
def test_closing_types(text: str, lang: str, kind: str | None) -> None:
    assert CLOSING.kind(text, lang) == kind


@pytest.mark.parametrize(
    ("text", "lang"),
    [
        ("I'm going to tell you about snails", "en"),
        ("my mum says spiders have eight legs", "en"),
        ("Do bees eat honey?", "en"),
        ("Remember what I said about bedtime?", "en"),
        ("the sheep sleep in the barn", "en"),
        ("what do you see in the sky?", "en"),
        ("je vais te dire un truc", "fr"),
        ("salut pip, tu sais quoi sur les volcans ?", "fr"),
        ("le chat mange des souris", "fr"),
        ("maman dit que les abeilles font du miel", "fr"),
        ("les marmottes dorment tout l'hiver", "fr"),
        ("on mange des pommes pour grandir", "fr"),
        ("les lapins mangent des carottes", "fr"),
        ("the cows are eating grass", "en"),
        ("we are eating fractions today?", "en"),
        ("i am having fun", "en"),
        ("the swallows come back in spring", "en"),
    ],
)
def test_teaching_lines_do_not_close(text: str, lang: str) -> None:
    assert CLOSING.kind(text, lang) is None


def test_every_eval_case_closes_only_when_it_expects_no_question() -> None:
    for path in CASE_FILES:
        for c in load_cases(path):
            closes = CLOSING.kind(c.request.child_turn, c.language) is not None
            assert closes == bool(c.expect.get("no_question")), (c.id, c.request.child_turn)


def _strings(x: object):
    if isinstance(x, str):
        yield x
    elif isinstance(x, dict):
        for v in x.values():
            yield from _strings(v)
    elif isinstance(x, list):
        for v in x:
            yield from _strings(v)


def test_no_sim_teacher_line_closes() -> None:
    for path in sorted((ROOT / "content" / "sim").rglob("*.yaml")):
        lang = "fr" if "_fr" in path.stem else "en"
        for s in _strings(yaml.safe_load(path.read_text(encoding="utf-8"))):
            assert CLOSING.kind(s, lang) is None, (path.name, s)
