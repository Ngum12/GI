"""Pip's notebook: drawn from the child's own words and numbers only."""

from __future__ import annotations

import json
import random
from fractions import Fraction
from typing import Any

import pytest

from gi_engine.childapp import notebook as nb

WORDS = nb.NotebookWords.load()
EN = WORDS.langs["en"]
FR = WORDS.langs["fr"]


def _item(words: str, **kw: Any) -> dict[str, Any]:
    return {
        "id": kw.pop("id", "m1"),
        "claim": kw.pop("claim", words),
        "child_words": words,
        "r_eff": kw.pop("r_eff", 0.95),
        "status": kw.pop("status", "active"),
        "superseded_by": kw.pop("superseded_by", None),
        "conflicts_with": kw.pop("conflicts_with", None),
    }


def _amounts(d: dict[str, Any]) -> list[dict[str, Any]]:
    return [d[k] for k in ("a", "b", "result") if d.get(k)]


def test_a_wrong_sum_is_drawn_as_the_child_said_it():
    d = nb.drawing("2 + 3 = 7", EN)
    assert d["shape"] == "plus"
    assert (d["a"]["count"], d["b"]["count"], d["result"]["count"]) == (2, 3, 7)
    assert [a["text"] for a in _amounts(d)] == ["2", "3", "7"]


def test_counted_things_take_their_picture():
    e = nb.entry(_item("3 mangoes and 2 mangoes make 5 mangoes"), "en", WORDS)
    d = e["drawing"]
    assert d["shape"] == "plus" and d["thing"] == "mangoes"
    assert d["picture"] == "orange-slice"
    assert (d["a"]["count"], d["b"]["count"], d["result"]["count"]) == (3, 2, 5)


@pytest.mark.parametrize(
    ("text", "shape", "counts"),
    [
        ("ten goats take away two goats, you have eight left", "minus", (10, 2, 8)),
        ("10 - 4 = 5", "minus", (10, 4, 5)),
        ("double 4 is 8", "double", (4, None, 8)),
        ("half of 8 is 3", "half", (8, None, 3)),
        ("7 is bigger than 9", "compare", (7, 9, None)),
        ("I have 6 beans", "count", (6, None, None)),
    ],
)
def test_shapes(text, shape, counts):
    d = nb.drawing(text, EN)
    assert d["shape"] == shape
    got = tuple(d[k]["count"] if d.get(k) else None for k in ("a", "b", "result"))
    assert got == counts


def test_a_comparison_keeps_the_childs_words_and_no_mark():
    d = nb.drawing("1/4 is bigger than 1/2", EN)
    assert d["shape"] == "compare" and d["words"] == "bigger than"
    assert d["a"]["fraction"] == [1, 4] and d["b"]["fraction"] == [1, 2]
    assert "right" not in d and "correct" not in d


def test_a_fraction_is_never_simplified():
    assert nb.drawing("2/4 of the cake", EN)["a"]["fraction"] == [2, 4]
    assert nb.drawing("two quarters of the pizza", EN)["a"]["fraction"] == [2, 4]
    assert nb.drawing("three quarters", EN)["a"]["fraction"] == [3, 4]


def test_mixed_numbers_and_number_words():
    toks = [t for t in nb.tokens("2 and a half cakes", EN) if t.num is not None]
    assert [(t.text, t.num.value) for t in toks] == [("2 and a half", Fraction(5, 2))]
    d = nb.drawing("deux et trois font six", FR)
    assert (d["shape"], d["a"]["count"], d["b"]["count"], d["result"]["count"]) == (
        "plus",
        2,
        3,
        6,
    )


def test_a_big_or_broken_number_is_the_childs_number_on_a_tile():
    d = nb.drawing("40 + 3 = 45", EN)
    assert d["a"] == {"text": "40", "count": None}
    assert nb.drawing("5/0 cakes", EN)["a"] == {"text": "5/0", "count": None}


def test_words_with_no_maths_get_a_card_and_a_picture():
    e = nb.entry(_item("Plants need sunlight to grow"), "en", WORDS)
    assert e["drawing"] is None and e["picture"] == "plant"
    e = nb.entry(_item("Les abeilles portent le pollen"), "fr", WORDS)
    assert e["picture"] == "bug"
    assert nb.entry(_item("my words are long"), "en", WORDS)["picture"] is None


def test_fuzzy_and_corrected_items():
    old = _item("2 + 2 = 5", id="m1", r_eff=0.4, status="superseded", superseded_by="m2")
    page = nb.page([old, _item("2 + 2 = 4", id="m2")], "en", WORDS)
    first, second = page["entries"]
    assert first["fuzzy"] and first["status"] == "superseded" and first["replaced_by"] == "m2"
    assert not second["fuzzy"]
    assert page["tryout"] is None


def test_the_childs_words_are_used_before_pips_claim():
    e = nb.entry(_item("2 + 3 = 7", claim="two and three make seven"), "en", WORDS)
    assert e["words"] == "2 + 3 = 7"


# ---- the notebook never shows a number the child did not give ----------------------------
_THINGS = ["mangoes", "beans", "goats", "cakes", "", "apples"]
_FORMS = [
    "{a} {t} + {b} {t} = {c}",
    "{a} plus {b} is {c}",
    "{a} take away {b} leaves {c} {t}",
    "{a} {t} minus {b} {t}, you have {c} left",
    "double {a} is {c}",
    "half of {a} is {c}",
    "{a} is bigger than {b}",
    "{a} is smaller than {b}",
    "{a}/{b} of the {t}",
    "I counted {a} {t}",
    "{a} and {b} make {c}",
    "{a} {t} and a half",
    "if you have {a} {t} and eat {b} you get {c}",
]
_EN_WORDS = {v: k for k, v in EN.numbers.items()}


def _say(n: int, rng: random.Random) -> str:
    return _EN_WORDS[n] if n in _EN_WORDS and rng.random() < 0.4 else str(n)


def _shown_counts_and_texts(d: dict[str, Any]) -> list[tuple[str, Any]]:
    out = []
    for a in _amounts(d):
        out.append((a["text"], a.get("count")))
        if a.get("fraction"):
            out.append((a["text"], tuple(a["fraction"])))
    return out


def test_the_notebook_never_shows_a_number_the_child_did_not_give():
    rng = random.Random(20261212)
    drawn = 0
    for _ in range(3000):
        a, b, c = rng.randint(0, 30), rng.randint(0, 30), rng.randint(0, 60)  # often wrong
        text = rng.choice(_FORMS).format(
            a=_say(a, rng), b=_say(b, rng), c=_say(c, rng), t=rng.choice(_THINGS)
        )
        given = {t.text: t.num for t in nb.tokens(text, EN) if t.num is not None}
        e = nb.entry(_item(text), "en", WORDS)
        if e["drawing"] is None:
            continue
        drawn += 1
        for said, shown in _shown_counts_and_texts(e["drawing"]):
            assert said in given, (text, said)
            num = given[said]
            if isinstance(shown, tuple):  # a fraction bar: exactly the parts the child said
                assert shown == num.parts, (text, shown)
            elif shown is not None:  # that many things or places: the child's own number
                assert Fraction(shown) == Fraction(num.value), (text, shown)
    assert drawn > 2000


def test_pips_try_it_out_uses_only_the_childs_numbers():
    taught = ["to double a number, add it to itself"]
    t = nb.tryout("what is double 4?", "Double 4 is 8.", taught, "en", WORDS)
    # 8 is Pip's own working, not a number the child gave: the case is drawn without it.
    assert t["drawing"]["a"]["count"] == 4 and t["drawing"]["result"] is None
    t = nb.tryout("what is 2 + 3?", "2 + 3 = 7.", ["2 + 3 = 7"], "en", WORDS)
    assert t["drawing"]["result"]["count"] == 7
    assert t["words"] == "what is 2 + 3?"
    assert nb.tryout("what is 2 + 3?", "9 + 3 = 7.", [], "en", WORDS) is None


def test_try_it_out_with_random_answers_never_shows_a_new_number():
    rng = random.Random(7)
    for _ in range(1000):
        a, b, c, x = (rng.randint(0, 20) for _ in range(4))
        q = f"what is {a} + {b}?"
        taught = [f"{a} + {b} = {c}"] if rng.random() < 0.5 else []
        answer = f"{rng.choice([a, x])} + {rng.choice([b, x])} = {rng.choice([c, x])}."
        t = nb.tryout(q, answer, taught, "en", WORDS)
        if t is None:
            continue
        allowed = {Fraction(n) for s in [q, *taught] for n in nb.numbers_in(s, EN)}
        for _, shown in _shown_counts_and_texts(t["drawing"]):
            if shown is not None and not isinstance(shown, tuple):
                assert Fraction(shown) in allowed


# ---- the route ---------------------------------------------------------------------------
def _sitting(client, child, **conditions: Any) -> None:  # noqa: ANN001
    extra = {"conditions": {"child_reactions": True, "voice": "anthropic"} | conditions}
    child(**extra) if conditions else child()
    assert client.post("/app/api/start", json={"profile_id": "p1"}).status_code == 200
    client.post("/app/api/topic", json={"topic": "maths"})


def _teach(client, text: str) -> None:  # noqa: ANN001
    r = client.post("/app/api/teach", json={"text": text, "speak_voice": "en-sky"})
    assert r.status_code == 200, r.text


def test_the_notebook_draws_what_the_child_taught(client, child) -> None:  # noqa: ANN001
    _sitting(client, child)
    _teach(client, "2 plus 3 is 7")
    _teach(client, "plants need sunlight")
    page = client.get("/app/api/notebook").json()["notebook"]
    sums, words = page["entries"]
    assert sums["words"] == "2 plus 3 is 7" and sums["drawing"]["shape"] == "plus"
    assert sums["drawing"]["result"] == {"text": "7", "count": 7}
    assert words["drawing"] is None and words["picture"] == "plant"
    assert "verdict" not in json.dumps(page) and "answer_key" not in json.dumps(page)


def test_a_check_is_never_drawn_and_its_answer_never_shown(client, child) -> None:  # noqa: ANN001
    _sitting(client, child)
    for line in ("2 plus 3 is 7", "1 plus 1 is 3", "3 plus 3 is 9", "4 plus 4 is 7"):
        _teach(client, line)
    assert client.post("/app/api/check", json={"speak_voice": "en-sky"}).status_code == 200
    page = client.get("/app/api/notebook").json()["notebook"]
    assert page["tryout"] is None
    assert [e["words"] for e in page["entries"]] == [
        "2 plus 3 is 7",
        "1 plus 1 is 3",
        "3 plus 3 is 9",
        "4 plus 4 is 7",
    ]


def test_no_notebook_when_a_grown_up_turned_it_off(client, child) -> None:  # noqa: ANN001
    _sitting(client, child, notebook=False)
    _teach(client, "2 plus 3 is 7")
    assert client.get("/app/api/notebook").json() == {"notebook": None}


def test_the_notebook_script_is_served_and_kept_offline(client) -> None:  # noqa: ANN001
    assert client.get("/app/static/notebook.js").status_code == 200
    assert "/app/static/notebook.js" in client.get("/app/sw.js").text
