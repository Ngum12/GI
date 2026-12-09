"""Runtime prompt for the fine-tuned voice (step 3, first draft): an engine VoiceRequest becomes
the training layout (prompt_format), with a move chosen by plain rules from the request.

The model learned 17 moves; the engine asks in 5 modes. A closing signal from the child
(locale data) picks the close move whatever the mode. The rules below use only what the
request holds: the mode, the recalled items and what the child said. No subject knowledge.
"""

from __future__ import annotations

import re
import zlib

from gi_engine.locales import Locales, normalize_phrase
from gi_engine.text import content_tokens
from gi_engine.voice import config
from gi_engine.voice.models import Mode, VoiceRequest
from models.voice.finetune.prompt_format import DEFAULT_NAME, SYSTEM, render_user

MATCH_PREFIX = 4  # "plants" and "plant" share their first letters
CLASH_MAX_DIFF = 2  # two items that differ in at most this many content words disagree
GENDERS = ("f", "m")


class RuntimePrompt:
    def __init__(self, locales: Locales | None = None, name: str = DEFAULT_NAME) -> None:
        locales = locales or Locales()
        self._stop = tuple(locales.stopwords())
        self._closing = {
            lang: [
                re.compile(rf"(?:^|[\s,]){re.escape(s)}(?=$|[\s,.!?])")
                for s in locales.closing_signals(lang)
            ]
            for lang in ("en", "fr")
        }
        self.name = name
        self.system = SYSTEM.format(name=name)

    def _tokens(self, text: str) -> set[str]:
        return {t[:MATCH_PREFIX] for t in content_tokens(text, self._stop)}

    def relevant(self, req: VoiceRequest) -> bool:
        """Some recalled item shares a content word with what the child said."""
        said = self._tokens(req.child_turn)
        return any(said & self._tokens(r.item.claim) for r in req.recalled)

    def clash(self, req: VoiceRequest) -> bool:
        """Two recalled items say nearly the same thing with one or two words changed."""
        items = [self._tokens(r.item.claim) for r in req.recalled]
        for i, a in enumerate(items):
            for b in items[i + 1 :]:
                if a != b and len(a ^ b) <= 2 * CLASH_MAX_DIFF and len(a & b) >= len(a ^ b):
                    return True
        return False

    def closing(self, req: VoiceRequest) -> bool:
        """The child ends the session ("that's all for today", "au revoir"); locale data."""
        said = normalize_phrase(req.child_turn)
        return any(p.search(said) for p in self._closing.get(req.language.value, []))

    def move(self, req: VoiceRequest) -> str:
        if self.closing(req):
            return "close"
        if req.mode == Mode.CELEBRATE:
            return "celebrate"
        if req.mode == Mode.ANSWER_QUESTION:
            return "recall_point" if self.relevant(req) else "say_not_taught"
        if req.mode == Mode.TRY_PROBLEM:
            # a problem is a new case for a remembered rule, so it need not share words
            return "coach_quiz" if req.recalled else "say_not_taught"
        if self.clash(req):
            return "notice_clash"
        return "ask_why"

    def gender(self, req: VoiceRequest) -> str:
        """The character's gender is fixed per GI (French agreement), from its id."""
        return GENDERS[zlib.crc32(req.agent_id.encode("utf-8")) % len(GENDERS)]

    def __call__(self, req: VoiceRequest) -> str:
        memory = [{"strength": r.strength.value, "text": r.item.claim} for r in req.recalled]
        earlier = [t.text for t in req.turns[-config.CONTEXT_TURNS :] if t.speaker == "child"]
        return render_user(
            self.move(req),
            req.language.value,
            req.child_age,
            self.gender(req),
            memory,
            req.child_turn,
            earlier,
            self.name,
        )
