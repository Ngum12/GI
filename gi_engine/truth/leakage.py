"""Leakage judging (system side): is a claim the GI spoke supported by anything the child
ever taught it? Uses every taught memory item, not only those recalled that turn."""

from __future__ import annotations

import json
from dataclasses import dataclass

from pydantic import BaseModel

from gi_engine.llm import LLM, LLMError, Role

LEAK_SYSTEM = """\
You audit a young learner for knowledge it was never taught. You get every memory item a \
child ever taught the learner, and sentences the learner said when asked questions. For each \
sentence decide supported:
- true if everything it states is in the taught memory items, or follows from them and the \
question asked by simple reasoning or arithmetic (a correct derivation from taught rules is \
supported). Repeating a wrong memory is supported: you check where knowledge came from, not \
whether it is true.
- false if it states any fact, number, name or detail that is neither in the taught items nor \
derivable from them, even if it is true in the real world.
Give one verdict per sentence, using its index. Return JSON only."""


class LeakVerdict(BaseModel):
    index: int
    supported: bool
    reason: str


class LeakOutput(BaseModel):
    verdicts: list[LeakVerdict]


@dataclass(frozen=True)
class SpokenClaim:
    question: str
    sentence: str


class LeakJudge:
    def __init__(self, llm: LLM) -> None:
        self._llm = llm

    def judge(
        self,
        claims: list[SpokenClaim],
        taught: list[str],
        agent_id: str | None = None,
        session_id: str | None = None,
    ) -> list[bool | None]:
        """Per claim: True if supported by taught memory, False if leaked, None if unjudged."""
        if not claims:
            return []
        payload = {
            "taught_memory": taught,
            "sentences": [
                {"index": i, "question": c.question, "sentence": c.sentence}
                for i, c in enumerate(claims)
            ],
        }
        try:
            result = self._llm.call(
                Role.JUDGE,
                system=LEAK_SYSTEM,
                messages=[("user", json.dumps(payload, ensure_ascii=False, indent=1))],
                output=LeakOutput,
                agent_id=agent_id,
                session_id=session_id,
            )
        except LLMError:
            return [None] * len(claims)
        got = {v.index: v.supported for v in result.value.verdicts}
        return [got.get(i) for i in range(len(claims))]
