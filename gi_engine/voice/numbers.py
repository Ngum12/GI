"""Numbers in what the voice says, and the one-step result of a rule the child taught.

Spoken numbers: digits, and number words ("seven", "vingt-quatre") read as digits, so "deux
tasses" and "2 tasses" are the same number. "one" / "un" / "une" are also articles and
pronouns ("this one", "une paire"), so they count only inside a compound ("vingt et un"). The
words, joiners and phrases that are not numbers ("tous les deux") are locale data
(content/locales/voice_guards.yaml, number_words).

Rule steps: a memory item that defines an operation ("Double means you add the same number
again", "A pair is three things", a wrong rule as much as a right one) gives one step from the
child's number to a result. The wordings are locale data (rule_steps), matched on folded text;
"{n}" in a pattern stands for a number (digits or a word, "one" / "un" included).
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass

from gi_engine.extraction.checks import numbers
from gi_engine.text import fold

ADD_SAME, ADD, SUB, MUL, DIV, UNIT = "add_same", "add", "sub", "mul", "div", "unit"
# A fraction from the child's two numbers: the bottom number is the whole's parts (the larger
# number), so the parts taken go on top; or, under a rule that the top number is the whole's
# parts ("le nombre du haut, c'est en combien de morceaux on coupe"), the other way round.
FRAC_BOTTOM, FRAC_TOP = "frac_bottom", "frac_top"
OPS = (ADD_SAME, ADD, SUB, MUL, DIV, UNIT, FRAC_BOTTOM, FRAC_TOP)
NO_OPERAND = (ADD_SAME, FRAC_BOTTOM, FRAC_TOP)  # rules that name no number
_TOKEN = re.compile(r"\d+(?:[.,/]\d+)?|[a-z]+")
# The same tokens over the original (unfolded) text, so a number's place can be found.
_SPAN_TOKEN = re.compile(r"\d+(?:[.,/]\d+)?|[^\W\d_]+")
_N = "{n}"


@dataclass(frozen=True)
class NumberWords:
    values: dict[str, int]  # folded word -> value; every language together
    articles: dict[str, int]  # "one", "un", "une": numbers only inside a compound
    joiners: frozenset[str]  # "and", "et"
    not_numbers: tuple[str, ...]  # folded phrases ("tous les deux")

    def _value(self, token: str, prev: int | None) -> int | None:
        if token in self.values:
            return self.values[token]
        if token in self.articles and prev is not None and prev >= 20 and prev % 10 == 0:
            return self.articles[token]
        return None

    def spoken(self, text: str) -> set[str]:
        """Every number in the text, digits and words, as digit strings."""
        found = numbers(text)
        folded = fold(text).replace("’", "'")
        for phrase in self.not_numbers:
            folded = re.sub(rf"\b{re.escape(phrase)}\b", " ", folded)
        group: list[int] = []
        pending_joiner = False
        for token in _TOKEN.findall(folded):
            prev = group[-1] if group else None
            v = self._value(token, prev)
            if v is not None and (not group or _joins(group, v)):
                group.append(v)
                pending_joiner = False
                continue
            if group and token in self.joiners and not pending_joiner:
                pending_joiner = True
                continue
            if group:
                found.add(str(_group_value(group)))
            group, pending_joiner = ([v], False) if v is not None else ([], False)
        if group:
            found.add(str(_group_value(group)))
        return found

    def spans(self, text: str) -> list[tuple[int, int, str]]:
        """(start, end, value) of each number in the original text, digits and words, read as
        spoken() reads them (a joiner inside a number belongs to it). Phrases that are not
        numbers ("tous les deux") are not skipped: callers compare with spoken()."""
        out: list[tuple[int, int, str]] = []
        group: list[int] = []
        start = end = 0
        pending_joiner = False

        def flush() -> None:
            if group:
                out.append((start, end, str(_group_value(group))))
            group.clear()

        for m in _SPAN_TOKEN.finditer(text):
            raw = m.group()
            if raw[0].isdigit():
                flush()
                pending_joiner = False
                out += [(m.start(), m.end(), v) for v in sorted(numbers(raw))]
                continue
            token = fold(raw)
            v = self._value(token, group[-1] if group else None)
            if v is not None and (not group or _joins(group, v)):
                if not group:
                    start = m.start()
                group.append(v)
                end = m.end()
                pending_joiner = False
                continue
            if group and token in self.joiners and not pending_joiner:
                pending_joiner = True
                continue
            flush()
            pending_joiner = False
            if v is not None:
                group.append(v)
                start, end = m.start(), m.end()
        flush()
        return out

    def operand(self, token: str) -> int | None:
        """A number in a rule: digits or any number word, "one" / "un" included."""
        if token.isdigit():
            return int(token)
        return self.values.get(token, self.articles.get(token))


def _joins(group: list[int], v: int) -> bool:
    """Whether v continues the number in group ("twenty" + "four", "quatre" + "vingt",
    "soixante" + "dix", "two" + "hundred"); otherwise it starts a new number."""
    prev = group[-1]
    if v in (100, 1000):
        return prev < v
    if prev in (100, 1000):
        return v < prev
    if prev == 4 and v == 20:  # quatre-vingt(s)
        return True
    if prev == 20 and len(group) > 1 and group[-2] == 4:
        prev = 80
    if prev >= 20 and prev % 10 == 0 and v < 10:
        return True
    if prev in (60, 80) and 10 <= v < 20:  # soixante-dix, quatre-vingt-douze
        return True
    return prev == 10 and 7 <= v <= 9  # dix-sept, soixante-dix-huit


def _group_value(group: list[int]) -> int:
    total, cur = 0, 0
    for i, v in enumerate(group):
        if v == 100:
            cur = (cur or 1) * 100
        elif v == 1000:
            total += (cur or 1) * 1000
            cur = 0
        elif v == 20 and i > 0 and group[i - 1] == 4:
            cur = cur - 4 + 80
        else:
            cur += v
    return total + cur


def number_words(data: dict) -> NumberWords:
    """From the locale's number_words section (every language merged)."""

    def ints(section: str) -> dict[str, int]:
        out: dict[str, int] = {}
        for lang in ("en", "fr"):
            for w, v in ((data.get(section) or {}).get(lang) or {}).items():
                out[fold(str(w))] = int(v)
        return out

    joiners = frozenset(fold(w) for ws in (data.get("joiners") or {}).values() for w in ws or [])
    phrases = tuple(fold(p) for ps in (data.get("not_numbers") or {}).values() for p in ps or [])
    return NumberWords(ints("words"), ints("articles"), joiners, phrases)


@dataclass(frozen=True)
class RuleStep:
    op: str
    n: int | None  # None for add_same ("add the same number again")

    def results(self, operands: Iterable[float]) -> set[str]:
        """What the rule gives for each of the child's numbers, as digit strings. A unit
        ("a dozen means twelve") with no number from the child counts one."""
        ops = list(operands)
        if self.op == UNIT:
            return {_fmt(k * self.n) for k in ops or [1]} if self.n is not None else set()
        if self.op in (FRAC_BOTTOM, FRAC_TOP):
            whole = [int(v) for v in ops if float(v).is_integer()]
            if len(whole) < 2:
                return set()
            big = max(whole)
            parts = [v for v in whole if v != big]
            if self.op == FRAC_BOTTOM:
                return {f"{v}/{big}" for v in parts}
            return {f"{big}/{v}" for v in parts}
        out = set()
        for a in ops:
            if self.op == ADD_SAME:
                out.add(_fmt(a + a))
            elif self.n is None:
                continue
            elif self.op == ADD:
                out.add(_fmt(a + self.n))
            elif self.op == SUB:
                out.add(_fmt(a - self.n))
            elif self.op == MUL:
                out.add(_fmt(a * self.n))
            elif self.op == DIV and self.n:
                out.add(_fmt(a / self.n))
        return out


def _fmt(x: float) -> str:
    return str(int(x)) if float(x).is_integer() else str(round(x, 4))


def as_values(found: Iterable[str]) -> set[float]:
    """Digit strings as numbers; fractions and anything else are left out."""
    out = set()
    for s in found:
        try:
            out.add(float(s))
        except ValueError:
            continue
    return out


class RuleSteps:
    def __init__(self, patterns: dict, words: NumberWords) -> None:
        """patterns: {lang: [[op, regex], ...]} from rule_steps, tried in order."""
        alt = "|".join(sorted({*words.values, *words.articles}, key=len, reverse=True))
        num = rf"(?P<n>\d+|{alt})" if alt else r"(?P<n>\d+)"
        self._words = words
        self._patterns: list[tuple[str, re.Pattern[str]]] = []
        for items in patterns.values():
            for op, regex in items or []:
                if op not in OPS:
                    raise ValueError(f"unknown rule step {op!r}")
                self._patterns.append((op, re.compile(str(regex).replace(_N, num))))

    def step(self, rule: str) -> RuleStep | None:
        folded = fold(rule).replace("’", "'")
        for op, pattern in self._patterns:
            m = pattern.search(folded)
            if not m:
                continue
            n = m.groupdict().get("n")
            value = self._words.operand(n) if n else None
            if op not in NO_OPERAND and value is None:
                continue
            return RuleStep(op, value)
        return None
