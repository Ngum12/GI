"""Fast paths: Pip's fixed lines, said with no model call (their audio is made at start).

On only when VoiceRequest.fast_paths is set (the child app). A greeting or a thanks (the whole
child turn, Pip's name and punctuation aside) gets a greeting or thanks line. A question with
no recalled item sharing a word with it gets a not-taught line; one whose sharing items are all
fuzzy gets a fuzzy line. A teaching whose extraction is still running (teaching_pending) gets
the turn's question from the question lines (questions.py), in the types' turn. The lines are
locale data and claim nothing, so they need no verification; each is picked in turn, never the
one Pip said last.
"""

from __future__ import annotations

import re

from gi_engine.locales import Locales
from gi_engine.memory.models import RecallStrength
from gi_engine.text import content_tokens, fold
from gi_engine.voice import config
from gi_engine.voice.models import Mode, Sentence, SentenceType, VoiceRequest
from gi_engine.voice.questions import TurnRules, question_kind

MATCH_PREFIX = 4  # "plants" and "plant" share their first letters
_PUNCT = re.compile(r"[^\w\s']")


class FastPaths:
    def __init__(self, locales: Locales | None = None) -> None:
        locales = locales or Locales()
        self._locales = locales
        data = locales.fast_lines()
        self._lines = {
            kind: {
                lang: tuple(str(x) for x in ls or []) for lang, ls in (v.get("lines") or {}).items()
            }
            for kind, v in data.items()
        }
        self._match = {
            kind: {
                lang: {self._norm(x) for x in ms or []}
                for lang, ms in (v.get("match") or {}).items()
            }
            for kind, v in data.items()
            if v.get("match")
        }
        self._names = locales.character_names()
        self._stop = tuple(locales.stopwords())
        self._rules = TurnRules(locales)
        self._closing = locales.closing()

    @staticmethod
    def _norm(text: str) -> str:
        return " ".join(_PUNCT.sub(" ", fold(text).replace("\u2019", "'")).split())

    def lines(self, kind: str, language: str) -> tuple[str, ...]:
        return self._lines.get(kind, {}).get(language, ())

    def all_lines(self) -> dict[str, list[str]]:
        """Per language: every fast line and sound, for the kept audio."""
        out: dict[str, list[str]] = {}
        for by_lang in self._lines.values():
            for lang, ls in by_lang.items():
                out.setdefault(lang, []).extend(ls)
        return out

    def said(self, req: VoiceRequest) -> str:
        """The child's turn, normalised, Pip's own name left out."""
        return " ".join(w for w in self._norm(req.child_turn).split() if w not in self._names)

    def kind_of_chat(self, req: VoiceRequest) -> str | None:
        said = self.said(req)
        for kind in (config.FAST_GREETING, config.FAST_THANKS):
            if said and said in self._match.get(kind, {}).get(req.language.value, set()):
                return kind
        return None

    def _tokens(self, text: str) -> set[str]:
        return {t[:MATCH_PREFIX] for t in content_tokens(text, self._stop)}

    def _sharing(self, req: VoiceRequest) -> list:  # noqa: ANN202
        said = self._tokens(req.child_turn)
        return [r for r in req.recalled if said & self._tokens(r.item.claim)]

    def pick(self, kind: str, req: VoiceRequest) -> str | None:
        """The line after the last one of this kind Pip said in the turns shown."""
        lines = self.lines(kind, req.language.value)
        if not lines:
            return None
        said = [t.text for t in req.turns if t.speaker == "gi"]
        last = next((i for t in reversed(said) for i, x in enumerate(lines) if x == t), None)
        return lines[0 if last is None else (last + 1) % len(lines)]

    def reply(self, req: VoiceRequest) -> tuple[str, Sentence] | None:
        if not req.fast_paths or req.mode not in (Mode.REACT, Mode.ANSWER_QUESTION):
            return None
        lang = req.language.value
        chat = self.kind_of_chat(req)
        if chat is not None:
            line = self.pick(chat, req)
            if line:
                return chat, Sentence(text=line, type=SentenceType.FEELING, memory_ids=[])
        if self._closing.kind(req.child_turn, lang) is not None:
            return None  # the voice's close move
        if req.mode == Mode.ANSWER_QUESTION:
            sharing = self._sharing(req)
            kind = None
            if not sharing:
                kind = config.FAST_NOT_TAUGHT
            elif all(r.strength != RecallStrength.CLEAR for r in sharing):
                kind = config.FAST_FUZZY
            line = self.pick(kind, req) if kind else None
            if line:
                return kind, Sentence(text=line, type=SentenceType.META, memory_ids=[])
            return None
        if req.teaching_pending and req.turn_rules:
            q = question_kind(req)
            line = self._rules.any_line(q, lang, req.asked) if q else None
            if line:
                return config.FAST_QUESTION, Sentence(
                    text=line, type=SentenceType.QUESTION, memory_ids=[]
                )
            thanks = self._locales.text(lang, config.REACT_THANKS_KEY)
            return config.FAST_THANKS, Sentence(
                text=thanks, type=SentenceType.FEELING, memory_ids=[]
            )
        return None
