"""Pip's notebook: a page drawn from what the child taught, in the child's own words and numbers.

Built from Pip's memory only (the child's words, recall strength, corrections) and, for a
try-it-out, from the question on screen and Pip's verified answer. Nothing from a pack's answer
key or truth annotations reaches it. A drawing never shows a number the child did not give, never
works out an answer and never marks anything right or wrong: "2 + 3 = 7" is two things, three
things and a box with seven places, as the child said it.

The words that name numbers, operations and comparisons are locale data (notebook.yaml).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from fractions import Fraction
from pathlib import Path
from typing import Any

import yaml

from gi_engine.childapp import config
from gi_engine.text import fold

Number = int | float | Fraction
# Groups of objects are drawn up to this many; a bigger number (or one that is not whole) is
# drawn as the child's number on a tile.
_TOKEN = re.compile(r"\d+/\d+|\d+(?:[.,]\d+)?|[a-z]+(?:-[a-z]+)*|[+\-=<>]")


@dataclass(frozen=True)
class Num:
    value: Number
    text: str  # as the child wrote it ("3", "three", "a quarter", "2 and a half")
    parts: tuple[int, int] | None = None  # a fraction as said: 2/4 stays two of four parts


@dataclass(frozen=True)
class Tok:
    kind: str  # num, plus, minus, double, half_of, eq, bigger, smaller, word
    text: str
    num: Num | None = None


@dataclass(frozen=True)
class LangWords:
    numbers: dict[str, int]
    fractions: dict[str, tuple[int, int]]
    phrases: list[tuple[tuple[str, ...], str]]  # longest first
    not_things: frozenset[str]


@dataclass(frozen=True)
class NotebookWords:
    langs: dict[str, LangWords]
    pictures: dict[str, str]  # folded word -> picture id

    @classmethod
    def load(cls, path: Path = config.NOTEBOOK_FILE) -> NotebookWords:
        raw = yaml.safe_load(path.read_text(encoding="utf-8"))
        langs = {}
        for lang in ("en", "fr"):
            d = raw[lang]
            phrases = [
                (tuple(fold(p).split()), kind)
                for kind in ("plus", "minus", "double", "half_of", "equals", "bigger", "smaller")
                for p in d[kind]
            ]
            phrases.sort(key=lambda x: -len(x[0]))
            langs[lang] = LangWords(
                numbers={fold(k): int(v) for k, v in d["numbers"].items()},
                fractions={fold(k): (int(v[0]), int(v[1])) for k, v in d["fractions"].items()},
                phrases=[(p, "eq" if k == "equals" else k) for p, k in phrases],
                not_things=frozenset(fold(w) for w in d["not_things"]),
            )
        pictures = {fold(w): pic for pic, ws in raw["pictures"].items() for w in ws}
        return cls(langs, pictures)


def _number(raw: str) -> Num:
    if "/" in raw:
        top, bottom = (int(x) for x in raw.split("/"))
        if bottom == 0:
            return Num(float("nan"), raw)
        return Num(Fraction(top, bottom), raw, (top, bottom))
    if "." in raw or "," in raw:
        return Num(float(raw.replace(",", ".")), raw)
    return Num(int(raw), raw)


def tokens(text: str, w: LangWords) -> list[Tok]:
    raw = _TOKEN.findall(fold(text).replace("'", " "))
    out: list[Tok] = []
    i = 0
    while i < len(raw):
        r = raw[i]
        hit = next(
            ((p, k) for p, k in w.phrases if tuple(raw[i : i + len(p)]) == p and k != "eq"),
            None,
        )
        # A fraction word after a number or "a": "three quarters", "a half".
        if r in w.fractions:
            n, d = w.fractions[r]
            before = out[-1] if out else None
            if before is not None and before.kind == "num" and isinstance(before.num.value, int):
                said = f"{before.text} {r}"
                top = before.num.value
                out[-1] = Tok("num", said, Num(Fraction(top, d), said, (top, d)))
            elif (
                before is not None
                and before.kind == "word"
                and before.text in ("a", "an", "une", "un")
            ):
                said = f"{before.text} {r}"
                out[-1] = Tok("num", said, Num(Fraction(n, d), said, (n, d)))
            elif (
                hit is not None
                and hit[1] == "half_of"
                and i + len(hit[0]) < len(raw)
                and _is_num(raw[i + len(hit[0])], w)
            ):
                out.append(Tok("half_of", " ".join(hit[0])))
                i += len(hit[0])
                continue
            else:
                out.append(Tok("num", r, Num(Fraction(n, d), r, (n, d))))
            i += 1
            # "2 and a half": a whole number and a fraction said together.
            if len(out) >= 3 and out[-2].text in ("and", "et") and out[-3].kind == "num":
                whole, frac = out[-3].num, out[-1].num
                if isinstance(whole.value, int) and isinstance(frac.value, Fraction):
                    text = f"{whole.text} {out[-2].text} {frac.text}"
                    out[-3:] = [Tok("num", text, Num(whole.value + frac.value, text))]
            continue
        if hit is not None:
            out.append(Tok(hit[1], " ".join(hit[0])))
            i += len(hit[0])
            continue
        eq = next((p for p, k in w.phrases if k == "eq" and tuple(raw[i : i + len(p)]) == p), None)
        if eq is not None:
            out.append(Tok("eq", " ".join(eq)))
            i += len(eq)
            continue
        if r[0].isdigit():
            out.append(Tok("num", r, _number(r)))
        elif r in w.numbers:
            out.append(Tok("num", r, Num(w.numbers[r], r)))
        else:
            out.append(Tok("word", r))
        i += 1
    return out


def _is_num(raw: str, w: LangWords) -> bool:
    return raw[0].isdigit() or raw in w.numbers


def numbers_in(text: str, w: LangWords) -> set[Number]:
    """Every number the text gives (digits, number words, fraction words)."""
    return {t.num.value for t in tokens(text, w) if t.num is not None}


def _thing(toks: list[Tok], after: int, w: LangWords) -> str | None:
    """The counted thing: the word right after a number ("3 mangoes")."""
    for t in toks[after + 1 : after + 3]:
        if t.kind != "word":
            return None
        if t.text not in w.not_things:
            return t.text
    return None


def _value(n: Num) -> dict[str, Any]:
    v = n.value
    if n.parts is not None:
        return {"text": n.text, "fraction": list(n.parts)}
    if isinstance(v, Fraction):
        v = int(v) if v.denominator == 1 else float(v)
    whole = isinstance(v, int) or (v == v and float(v).is_integer())
    count = int(v) if whole and 0 <= v <= config.NOTEBOOK_MAX_OBJECTS else None
    return {"text": n.text, "count": count}


def drawing(text: str, w: LangWords) -> dict[str, Any] | None:
    """The child's maths, as said: None when the text is not one of the shapes drawn."""
    toks = tokens(text, w)
    nums = [i for i, t in enumerate(toks) if t.kind == "num"]
    if not nums:
        return None
    kinds = [t.kind for t in toks]

    def result_after(i: int) -> Num | None:
        seen_eq = False
        for t in toks[i + 1 :]:
            seen_eq = seen_eq or t.kind == "eq"
            if t.kind == "num" and seen_eq:
                return t.num
        return None

    # a + b = c, a - b = c ("10 mangoes take away 2, you have 8 left")
    for op in ("plus", "minus"):
        if op in kinds:
            k = kinds.index(op)
            before = [i for i in nums if i < k]
            after = [i for i in nums if i > k]
            if before and after:
                a, b = before[-1], after[0]
                c = result_after(b)
                return {
                    "shape": op,
                    "a": _value(toks[a].num),
                    "b": _value(toks[b].num),
                    "result": _value(c) if c else None,
                    "thing": _thing(toks, a, w) or _thing(toks, b, w),
                }
    # double of a is c, half of a is c
    for op in ("double", "half_of"):
        if op in kinds:
            k = kinds.index(op)
            after = [i for i in nums if i > k]
            if after:
                a = after[0]
                c = result_after(a)
                return {
                    "shape": "double" if op == "double" else "half",
                    "a": _value(toks[a].num),
                    "result": _value(c) if c else None,
                    "thing": _thing(toks, a, w),
                    "words": toks[k].text,
                }
    # a is bigger / smaller than b
    for cmp in ("bigger", "smaller"):
        if cmp in kinds:
            k = kinds.index(cmp)
            before = [i for i in nums if i < k]
            after = [i for i in nums if i > k]
            if before and after:
                return {
                    "shape": "compare",
                    "a": _value(toks[before[-1]].num),
                    "b": _value(toks[after[0]].num),
                    "relation": cmp,
                    "words": toks[k].text,
                }
    first = toks[nums[0]].num
    if "fraction" in _value(first):
        return {"shape": "fraction", "a": _value(first)}
    thing = _thing(toks, nums[0], w)
    if thing is not None and len(nums) == 1:
        return {"shape": "count", "a": _value(first), "thing": thing}
    return None


def _shown_numbers(d: dict[str, Any]) -> set[str]:
    return {d[k]["text"] for k in ("a", "b", "result") if d.get(k)}


def picture(text: str, words: NotebookWords) -> str | None:
    for word in re.findall(r"[a-z]+", fold(text)):
        if word in words.pictures:
            return words.pictures[word]
    return None


def entry(item: dict[str, Any], lang: str, words: NotebookWords) -> dict[str, Any]:
    text = item["child_words"] or item["claim"]
    d = drawing(text, words.langs[lang])
    if d is not None:
        given = {t.text for t in tokens(text, words.langs[lang]) if t.num is not None}
        if not _shown_numbers(d) <= given:  # defensive: only the child's own numbers
            d = None
    if d is not None and d.get("thing"):
        d["picture"] = words.pictures.get(d["thing"])
    return {
        "id": item["id"],
        "words": text,
        "drawing": d,
        "picture": None if d else picture(text, words),
        "fuzzy": item["r_eff"] < config.NOTEBOOK_FUZZY_BELOW,
        "status": item["status"],
        "replaced_by": item.get("superseded_by"),
        "with": item.get("conflicts_with"),
    }


def tryout(
    question: str, answer: str, taught: list[str], lang: str, words: NotebookWords
) -> dict[str, Any] | None:
    """Pip trying the child's rule on the child's own question, drawn with numbers from that
    question or from what the child taught only. A result Pip worked out itself is left out:
    the case is drawn, not Pip's number."""
    w = words.langs[lang]
    d = drawing(answer, w) or drawing(question, w)
    if d is None:
        return None
    allowed = numbers_in(question, w) | {n for t in taught for n in numbers_in(t, w)}
    said = {t.text: t.num.value for t in tokens(answer, w) + tokens(question, w) if t.num}
    for key in ("a", "b", "result"):
        if d.get(key) and said.get(d[key]["text"]) not in allowed:
            if key != "result":
                return None
            d["result"] = None
    if d.get("thing"):
        d["picture"] = words.pictures.get(d["thing"])
    return {"words": question, "drawing": d}


def _fragment(e: dict[str, Any], item: dict[str, Any]) -> bool:
    """Only says how, for the idea it is linked to ("by adding them")."""
    return (
        e["drawing"] is None
        and e["picture"] is None
        and e["status"] != "superseded"
        and bool(item.get("links"))
        and len(e["words"].split()) <= config.NOTEBOOK_FRAGMENT_MAX_WORDS
    )


def page(
    brain: list[dict[str, Any]],
    lang: str,
    words: NotebookWords,
    tried: tuple[str, str, list[str]] | None = None,
    origins: dict[str, dict[str, Any]] | None = None,
) -> dict[str, Any]:
    """brain: PlaygroundGI.brain(). tried: the child's question, Pip's verified claim sentences
    and the child's words of the items they cite. origins: per item, the topic it was taught in
    and the snapshot of the mat the child showed (the app's notes on the turn).

    Every entry is an item in Pip's memory. An item that only says how ("by adding them") is
    shown under the idea it is linked to, not on a card of its own."""
    origins = origins or {}
    entries = []
    for item in brain:
        e = entry(item, lang, words)
        o = origins.get(item["id"], {})
        e.update(
            topic=o.get("topic"),
            snapshot=o.get("snapshot"),
            day=str(item.get("created_at", ""))[:10] or None,
            how=[],
        )
        entries.append((e, item))
    ids = {e["id"]: e for e, _ in entries}
    shown = []
    for e, item in entries:
        linked = [ids[k["target_id"]] for k in item.get("links") or [] if k["target_id"] in ids]
        target = linked[0] if linked else None
        if target is not None and target is not e and _fragment(e, item):
            target["how"].append(e["words"])
            continue
        shown.append(e)
    return {
        "entries": shown,
        "tryout": tryout(*tried, lang, words) if tried else None,
    }
