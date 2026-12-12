"""Turn rules the verifier does not make: what GI asks after a teaching, and "I don't know"
when its memory holds the answer.

After the child teaches something (VoiceRequest.taught_ids), GI's question is about that,
the newest thing taught, never one it already asked this session (VoiceRequest.asked), and
its type takes turns: why, how, what else, example (config.QUESTION_KINDS). A question that
breaks a rule fails like a blocked sentence: the voice regenerates once, then drops it, and a
locale line of the turn's type takes its place (content/locales/pip_questions.yaml).

A reply that only says GI was not taught something fails the same way after a teaching, and
when a clear recalled item shares a word with the child's question: GI then says that item
back ("You said ..."), checked by the verifier like any claim.

A recalled item said back takes the frames in turn (config.RECALL_FRAMES: "You said ...",
"You taught me that ...", ...), so the same frame never comes twice in a row; the model's own
"You said ..." is put in the turn's frame before the verifier checks it.
"""

from __future__ import annotations

import re
from collections.abc import Sequence

import yaml

from gi_engine.locales import Locales
from gi_engine.memory.models import RecalledItem, RecallStrength
from gi_engine.text import content_tokens, fold
from gi_engine.voice import config
from gi_engine.voice.align import _covered, says_not_taught, split_sentences
from gi_engine.voice.models import (
    Draft,
    Mode,
    Sentence,
    SentenceCheck,
    SentenceType,
    VoiceRequest,
)
from gi_engine.voice.restate import framed

REPEATED = "already asked this session"
OLDER = "not about what the child just taught"
MEMORY_HAS_IT = "memory has this: answer from it"
MATCH_PREFIX = 4  # "plants" and "plant" share their first letters
SAME_MIN_WORDS = 2  # content words two questions must share all of to be the same question
_PUNCT = re.compile(r"[^\w\s]")


def is_question(text: str) -> bool:
    return text.rstrip().endswith("?")


def question_kind(req: VoiceRequest) -> str | None:
    """The question type of a turn right after a teaching, in turn; None for any other turn."""
    if not req.turn_rules or req.mode != Mode.REACT:
        return None
    if not (req.taught_ids or req.teaching_pending):
        return None
    return config.QUESTION_KINDS[len(req.asked) % len(config.QUESTION_KINDS)]


class TurnRules:
    def __init__(self, locales: Locales | None = None) -> None:
        self._locales = locales = locales or Locales()
        self._stop = tuple(locales.stopwords())
        self._free = locales.question_free_words()  # "ça", "else", "more": no fact in a question
        path = locales.root / config.QUESTION_LINES_FILE
        data = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
        self._lines = {
            kind: {lang: tuple(str(x) for x in lines or []) for lang, lines in by_lang.items()}
            for kind, by_lang in data.items()
        }
        self._not_taught = locales.not_taught_patterns()
        self._frames = {
            lang: [
                [_frame_pattern(locales.text(lang, k)) for k in keys]
                for keys in config.RECALL_FRAMES
            ]
            for lang in ("en", "fr")
        }
        self._not_taught_lines = tuple(
            fold(p)
            for lang in ("en", "fr")
            for p in split_sentences(locales.text(lang, config.NOT_TAUGHT_KEY))
        )

    # ------------------------------------------------------------------ questions

    def lines(self, kind: str, language: str) -> tuple[str, ...]:
        return self._lines.get(kind, {}).get(language, ())

    def _tokens(self, text: str) -> frozenset[str]:
        return frozenset(content_tokens(text, self._stop))

    def same(self, a: str, b: str) -> bool:
        """The same question: the same words, or the same content words when there are a few
        ("Ooh, why do plants need water?"); one content word alone is not enough ("Comment ça
        se passe ?" and "Pourquoi ça se passe comme ça ?" ask different things)."""
        if " ".join(_PUNCT.sub(" ", fold(a)).split()) == " ".join(_PUNCT.sub(" ", fold(b)).split()):
            return True
        ta, tb = self._tokens(a) - self._free, self._tokens(b) - self._free
        return len(ta) >= SAME_MIN_WORDS and ta == tb

    def asked_before(self, text: str, asked: Sequence[str]) -> bool:
        return any(self.same(text, q) for q in asked)

    def pick(self, kind: str, language: str, asked: Sequence[str]) -> str | None:
        """The first line of this type not yet asked this session."""
        fresh = (q for q in self.lines(kind, language) if not self.asked_before(q, asked))
        return next(fresh, None)

    def any_line(self, kind: str, language: str, asked: Sequence[str]) -> str | None:
        """A line of this type, else of the next types in turn."""
        kinds = config.QUESTION_KINDS
        start = kinds.index(kind) if kind in kinds else 0
        for k in kinds[start:] + kinds[:start]:
            line = self.pick(k, language, asked)
            if line:
                return line
        return None

    def about_older(self, text: str, req: VoiceRequest) -> bool:
        """A question with a word from an older recalled item that the newest items lack."""
        taught = set(req.taught_ids)
        new = [t for r in req.recalled if r.item.id in taught for t in self._item_text(r)]
        old = [t for r in req.recalled if r.item.id not in taught for t in self._item_text(r)]
        tokens = set(self._tokens(text))
        return bool(_covered(tokens, old, self._stop) - _covered(tokens, new, self._stop))

    @staticmethod
    def _item_text(r: RecalledItem) -> tuple[str, str]:
        return r.item.claim, r.item.child_words

    # ------------------------------------------------------------------ not taught

    def says_not_taught(self, checks: Sequence[SentenceCheck]) -> bool:
        """No claim, and some sentence says GI was not taught this ("I don't know anything
        about that yet. Would you teach it to me?")."""
        if any(c.type == SentenceType.CLAIM for c in checks):
            return False
        return any(
            says_not_taught(c.text, self._not_taught) or fold(c.text) in self._not_taught_lines
            for c in checks
        )

    def answer_item(self, req: VoiceRequest) -> RecalledItem | None:
        """For a question: the first clear recalled item sharing a word with it."""
        if not req.turn_rules or req.mode != Mode.ANSWER_QUESTION:
            return None
        said = {t[:MATCH_PREFIX] for t in self._tokens(req.child_turn)}
        for r in req.recalled:
            words = {t[:MATCH_PREFIX] for t in self._tokens(r.item.claim)}
            if r.strength == RecallStrength.CLEAR and said & words:
                return r
        return None

    def recall_line(self, req: VoiceRequest, names: frozenset[str] = frozenset()) -> Sentence:
        r = self.answer_item(req)
        assert r is not None
        key, vowel = config.RECALL_FRAMES[next_frame(req.last_frame)]
        text = framed(self._locales, req.language.value, key, vowel, r.item.claim, names)
        return Sentence(text=text, type=SentenceType.CLAIM, memory_ids=[r.item.id])

    # ------------------------------------------------------------------ recall frames

    def frame_of(self, text: str, language: str) -> tuple[int, str] | None:
        """Which recall frame a sentence is in, and the claim it frames."""
        for index, patterns in enumerate(self._frames.get(language, [])):
            for p in patterns:
                m = p.match(text.strip())
                if m:
                    return index, m.group("claim")
        return None

    def framed_turn(self, sentences: Sequence[Sentence], language: str) -> int | None:
        for s in sentences:
            found = self.frame_of(s.text, language)
            if found:
                return found[0]
        return None

    def vary(self, draft: Draft, req: VoiceRequest) -> Draft:
        """The first sentence saying a recalled item back, put in the next frame: never the
        frame of the last one said this session."""
        if not req.turn_rules or req.last_frame is None:
            return draft
        lang = req.language.value
        want = next_frame(req.last_frame)
        sentences = list(draft.sentences)
        for i, s in enumerate(sentences):
            found = self.frame_of(s.text, lang)
            if not found:
                continue
            index, claim = found
            if index != want:
                key, vowel = config.RECALL_FRAMES[want]
                vowel_first = fold(claim[:1]) in config.VOWEL_LETTERS
                text = self._locales.text(lang, vowel if vowel_first else key).format(claim=claim)
                sentences[i] = s.model_copy(update={"text": text})
            break
        return draft.model_copy(update={"sentences": sentences})

    # ------------------------------------------------------------------ the rules

    def apply(self, checks: list[SentenceCheck], req: VoiceRequest) -> bool:
        """Fails, in place, the sentences that break a turn rule. True when the draft said
        GI was not taught what its memory holds."""
        if not req.turn_rules:
            return False
        for c in checks:
            if not c.passed or c.type == SentenceType.META or not is_question(c.text):
                continue
            if self.asked_before(c.text, req.asked):
                _fail(c, REPEATED)
            elif req.taught_ids and self.about_older(c.text, req):
                _fail(c, OLDER)
        taught = req.mode == Mode.REACT and req.taught_ids
        if (taught or self.answer_item(req)) and self.says_not_taught(checks):
            for c in checks:
                _fail(c, MEMORY_HAS_IT)
            return True
        return False

    def finish(self, sentences: list[Sentence], req: VoiceRequest) -> list[Sentence]:
        """After a teaching: a question of the turn's type when none is left (in the age's
        sentence limit), else thanks. Never the not-taught line."""
        kind = question_kind(req)
        if kind is None or any(is_question(s.text) for s in sentences):
            return sentences
        line = self.any_line(kind, req.language.value, req.asked)
        if line is None:
            if sentences:
                return sentences
            thanks = self._locales.text(req.language.value, config.REACT_THANKS_KEY)
            return [Sentence(text=thanks, type=SentenceType.FEELING, memory_ids=[])]
        limit = config.sentence_limit(req.child_age)
        question = Sentence(text=line, type=SentenceType.QUESTION, memory_ids=[])
        return [*sentences[: limit - 1], question]


def next_frame(last: int | None) -> int:
    return 0 if last is None else (last + 1) % len(config.RECALL_FRAMES)


def _frame_pattern(template: str) -> re.Pattern[str]:
    head, _, tail = template.partition("{claim}")
    tail = tail.rstrip(" .!?")
    return re.compile(rf"^{re.escape(head)}(?P<claim>.+?){re.escape(tail)}\s*[.!?]?$", re.I)


def _fail(check: SentenceCheck, reason: str) -> None:
    check.passed = False
    if config.TURN_RULE not in check.failures:
        check.failures.append(config.TURN_RULE)
    check.reasons.append(reason)
