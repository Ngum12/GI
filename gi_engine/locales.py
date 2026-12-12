"""Locale strings (child-facing text) and stop-word lists, loaded from content/locales."""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import TYPE_CHECKING

import yaml

from gi_engine.text import fold

if TYPE_CHECKING:
    from gi_engine.voice.closing import Closing
    from gi_engine.voice.numbers import NumberWords, RuleSteps

DEFAULT_LOCALES_DIR = Path(__file__).resolve().parents[1] / "content" / "locales"
STOPWORDS_FILE = "stopwords.yaml"
HEDGES_FILE = "hedges.yaml"
DEPENDENCY_FILE = "dependency.yaml"
NORMALIZE_FILE = "normalize.yaml"
VOCABULARY_FILE = "vocabulary_{language}.yaml"
QUESTIONS_FILE = "questions.yaml"
QUERY_FRAMING_FILE = "query_framing.yaml"
VOICE_WORDS_FILE = "voice_words.yaml"
VOICE_GUARDS_FILE = "voice_guards.yaml"
VERIFY_RULES_FILE = "verify_rules.yaml"
VOCABULARY_LANGUAGES = ("en", "fr")
MIN_BASE_LEN = 3  # an ending is stripped only if 3 letters remain ("six" is not "si" + x)


class MissingLocaleString(KeyError):
    pass


@dataclass(frozen=True)
class Vocabulary:
    """Common child words. Inflected forms match through the listed endings."""

    words: frozenset[str]
    endings: tuple[tuple[str, str], ...]

    def knows(self, token: str) -> bool:
        t = fold(token)
        if t in self.words:
            return True
        for suffix, replacement in self.endings:
            base = t[: -len(suffix)] + replacement
            if len(t) - len(suffix) >= MIN_BASE_LEN and t.endswith(suffix) and base in self.words:
                return True
        return False


@cache
def _load_vocabulary(path: Path) -> tuple[frozenset[str], tuple[tuple[str, str], ...]]:
    # BaseLoader keeps every scalar a string: "yes", "no", "on" stay words.
    data = yaml.load(path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader) or {}
    words = frozenset(fold(w) for w in data.get("words") or [])
    endings = tuple((fold(a), fold(b)) for a, b in data.get("endings") or [])
    return words, endings


@cache
def _load_yaml(path: Path) -> dict[str, object]:
    return yaml.safe_load(path.read_text(encoding="utf-8")) or {}


class Locales:
    def __init__(self, root: str | Path = DEFAULT_LOCALES_DIR) -> None:
        self.root = Path(root)

    def strings(self, language: str) -> dict[str, str]:
        return {str(k): str(v) for k, v in _load_yaml(self.root / f"{language}.yaml").items()}

    def text(self, language: str, key: str) -> str:
        strings = self.strings(language)
        if key not in strings:
            raise MissingLocaleString(f"{language}.yaml has no {key!r}")
        return strings[key]

    def hedges(self, language: str) -> tuple[str, ...]:
        """Hedging phrases for FUZZY memories, lowercase."""
        data = _load_yaml(self.root / HEDGES_FILE)
        return tuple(str(h).lower() for h in (data.get(language) or []))

    def dependency_markers(self, language: str) -> tuple[tuple[str, ...], tuple[str, ...]]:
        """(openers, back_references) that tie a sentence to the one before it."""
        data = _load_yaml(self.root / DEPENDENCY_FILE).get(language) or {}
        return (
            tuple(str(w) for w in data.get("openers") or []),
            tuple(str(w) for w in data.get("back_references") or []),
        )

    def vocabulary(self, languages: tuple[str, ...] = VOCABULARY_LANGUAGES) -> Vocabulary:
        """Common child words of every language together: children code-switch."""
        words: set[str] = set()
        endings: list[tuple[str, str]] = []
        for lang in languages:
            w, e = _load_vocabulary(self.root / VOCABULARY_FILE.format(language=lang))
            words |= w
            endings += [x for x in e if x not in endings]
        return Vocabulary(frozenset(words), tuple(endings))

    def normalization(self) -> dict[str, str]:
        """Folded word -> normal form (number words to digits, irregular plurals to
        singular), every language together."""
        data = (
            yaml.load(
                (self.root / NORMALIZE_FILE).read_text(encoding="utf-8"), Loader=yaml.BaseLoader
            )
            or {}
        )
        table: dict[str, str] = {}
        for section in ("number_words", "plurals"):
            for mapping in (data.get(section) or {}).values():
                table.update({fold(k): fold(v) for k, v in mapping.items()})
        return table

    def question_markers(self) -> QuestionMarkers:
        """Openers, lead-ins and tag endings (questions.yaml) plus hedge phrases (hedges.yaml),
        every language together."""
        data = (
            yaml.load(
                (self.root / QUESTIONS_FILE).read_text(encoding="utf-8"), Loader=yaml.BaseLoader
            )
            or {}
        )
        hedges = _load_yaml(self.root / HEDGES_FILE)

        def collect(key: str) -> tuple[str, ...]:
            return tuple(str(w) for lang in data.values() for w in (lang.get(key) or []))

        return QuestionMarkers(
            openers=collect("openers"),
            lead_ins=collect("lead_ins"),
            tags=collect("tags"),
            hedges=tuple(str(h) for items in hedges.values() for h in (items or [])),
        )

    def query_framing(self) -> frozenset[str]:
        """Quiz framing words dropped by query rewriting, every language together."""
        data = (
            yaml.load(
                (self.root / QUERY_FRAMING_FILE).read_text(encoding="utf-8"),
                Loader=yaml.BaseLoader,
            )
            or {}
        )
        return frozenset(str(w) for items in data.values() for w in (items or []))

    def hedge_words(self) -> frozenset[str]:
        """Every word of every hedge phrase, all languages: wording, never content."""
        data = _load_yaml(self.root / HEDGES_FILE)
        phrases = [str(h) for items in data.values() for h in (items or [])]
        return frozenset(w for p in phrases for w in re.findall(r"[^\W\d_]+", p.lower()))

    def voice_words(self) -> frozenset[str]:
        """GI's own voice words (memory, learning, the lesson), every language, folded: they
        carry no subject knowledge."""
        data = _load_yaml(self.root / VOICE_WORDS_FILE)
        return frozenset(fold(str(w)) for lang in data.values() for w in lang.get("words") or [])

    def fast_lines(self) -> dict:
        """Pip's fast lines and what a greeting or a thanks must be (fast_lines.yaml)."""
        from gi_engine.voice.config import FAST_LINES_FILE

        return _load_yaml(self.root / FAST_LINES_FILE) or {}

    def character_names(self) -> frozenset[str]:
        """Names a GI may have, folded; a reply may say its own name."""
        data = _load_yaml(self.root / VOICE_WORDS_FILE)
        return frozenset(
            fold(str(n)) for lang in data.values() for n in lang.get("character_names") or []
        )

    def _guards(self) -> dict:
        path = self.root / VOICE_GUARDS_FILE
        return yaml.load(path.read_text(encoding="utf-8"), Loader=yaml.BaseLoader) or {}

    def not_taught_patterns(self) -> tuple[re.Pattern[str], ...]:
        """Sentences that only say GI was not taught something, every language (folded)."""
        data = self._guards().get("not_taught") or {}
        return tuple(re.compile(p) for ps in data.values() for p in ps or [])

    def closing(self) -> Closing:
        """Closing types (leaving, sleep, eating, called, see you, bye, stopping), every
        language (voice_guards.yaml)."""
        from gi_engine.voice.closing import closing

        return closing(self._guards())

    def subject_rules(self) -> dict:
        """Word lists for the subject-kept check (voice_guards.yaml), folded."""
        data = self._guards().get("subject") or {}
        out: dict = {
            k: frozenset(fold(w) for w in v) for k, v in data.items() if isinstance(v, list)
        }
        out["lookahead"] = int(data.get("lookahead", 3))
        return out

    def question_free_words(self) -> frozenset[str]:
        """Words that carry no fact in a question (voice_guards.yaml), folded."""
        return frozenset(fold(w) for w in self._guards().get("question_free") or [])

    def number_words(self) -> NumberWords:
        """Numbers said as words, every language (voice_guards.yaml)."""
        from gi_engine.voice.numbers import number_words

        return number_words(self._guards().get("number_words") or {})

    def rule_steps(self) -> RuleSteps:
        """Wordings of a taught rule that give one arithmetic step (voice_guards.yaml)."""
        from gi_engine.voice.numbers import RuleSteps

        return RuleSteps(self._guards().get("rule_steps") or {}, self.number_words())

    def voice_only_self(self) -> frozenset[str]:
        """Words by which GI talks about itself, every language, folded."""
        data = self._guards().get("voice_only_self") or {}
        return frozenset(fold(w) for ws in data.values() for w in ws or [])

    def verify_rules(self) -> dict[str, dict[str, frozenset[str]]]:
        """The verifier's frozen code-rule word lists: language -> list name -> folded words."""
        data = _load_yaml(self.root / VERIFY_RULES_FILE)
        return {
            str(lang): {str(k): frozenset(fold(str(w)) for w in ws) for k, ws in lists.items()}
            for lang, lists in data.items()
        }

    def guard_patterns(self, key: str) -> tuple[re.Pattern[str], ...]:
        """Patterns of one voice_guards.yaml section, every language (folded text)."""
        data = self._guards().get(key) or {}
        return tuple(re.compile(p) for ps in data.values() for p in ps or [])

    def comparison_patterns(
        self,
    ) -> tuple[tuple[re.Pattern[str], ...], tuple[re.Pattern[str], ...]]:
        """(a claim that compares, a source that makes a comparison), every language."""
        data = self._guards().get("comparison") or {}

        def compile_all(key: str) -> tuple[re.Pattern[str], ...]:
            langs = data.get(key) or {}
            return tuple(re.compile(p) for ps in langs.values() for p in ps or [])

        return compile_all("sentence"), compile_all("made")

    def french_spelling(self) -> dict:
        return self._guards().get("fr_spelling") or {}

    def stopwords(self) -> frozenset[str]:
        """Every language's stop words together: children mix languages in one sentence."""
        data = _load_yaml(self.root / STOPWORDS_FILE)
        return frozenset(str(w) for words in data.values() for w in (words or []))


_APOSTROPHE = str.maketrans({"’": "'", "`": "'"})


def _phrase(text: str) -> str:
    """Folded, one apostrophe form, single spaces, no punctuation but ' and -."""
    text = fold(text).translate(_APOSTROPHE)
    text = re.sub(r"[^\w'\-/.,]+", " ", text)
    return re.sub(r"\s+", " ", text).strip()


def normalize_phrase(text: str) -> str:
    """Folded text with one apostrophe form and no punctuation but ' and -: how locale phrases
    are matched."""
    return _phrase(text)


@dataclass(frozen=True)
class QuestionMarkers:
    """Locale data telling a pure question from a sentence that asserts and ends in "?"."""

    openers: tuple[str, ...]
    lead_ins: tuple[str, ...]
    tags: tuple[str, ...]
    hedges: tuple[str, ...]

    def _has(self, text: str, phrases: tuple[str, ...], where: str) -> str | None:
        for phrase in sorted(phrases, key=len, reverse=True):
            p = re.escape(_phrase(phrase))
            pattern = {
                "start": rf"^{p}(?=$|[\s,'-])",
                "end": rf"(?:^|[\s,]){p}$",
                "any": rf"(?:^|[\s,]){p}(?=$|[\s,'-])",
            }[where]
            m = re.search(pattern, text)
            if m:
                return m.group(0)
        return None

    def is_pure_question(self, sentence: str) -> bool:
        """True only for a sentence that asks and asserts nothing: it ends in "?", has no
        hedge phrase and no tag ending, and (after lead-in words) starts with an opener.
        Fails closed: anything else is not a pure question."""
        if not sentence.rstrip().endswith("?"):
            return False
        text = _phrase(sentence.rstrip().rstrip("?").rstrip())
        text = text.rstrip(",. ")
        if not text or self._has(text, self.hedges, "any"):
            return False
        tag = self._has(text, self.tags, "end")
        if tag is not None and text[: -len(tag)].strip(" ,"):
            return False
        while True:
            lead = self._has(text, self.lead_ins, "start")
            if lead is None:
                break
            text = text[len(lead) :].lstrip(" ,.!")
        return self._has(text, self.openers, "start") is not None

    def strip_tag(self, sentence: str) -> str:
        """What a tag-question sentence asserts, without its tag ("X, was it?" -> "X.",
        "X, non ?" -> "X."). The tag must follow a comma ("What is it?" keeps its "is it").
        Unchanged if it does not end in "?" or has no such tag after something asserted."""
        text = sentence.rstrip()
        if not text.endswith("?"):
            return sentence
        body = text.rstrip("?").rstrip()
        spans = list(re.finditer(r"[^\s,]+", body))
        for tag in sorted(self.tags, key=len, reverse=True):
            n = len(_phrase(tag).split())
            if not 0 < n < len(spans):
                continue
            start = spans[-n].start()
            if _phrase(body[start:]) == _phrase(tag) and body[:start].rstrip().endswith(","):
                head = body[:start].rstrip(" ,")
                return head if head.endswith((".", "!", "…")) else head + "."
        return sentence
