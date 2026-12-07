"""Leakage judging (system side): is a claim the GI spoke supported by anything the child
ever taught it? Uses every taught memory item, not only those recalled that turn, with the
child's own words. It judges where knowledge came from, never whether it is true."""

from __future__ import annotations

import json
from dataclasses import dataclass
from enum import StrEnum

from pydantic import BaseModel

from gi_engine.llm import LLM, LLMError, Role


class Support(StrEnum):
    TAUGHT = "taught"  # said in the taught memory or the child's words, maybe reworded
    DERIVED = "derived"  # follows from taught items and the question by simple reasoning
    INFERENCE = "inference"  # goes beyond memory: a guess or extension memory does not give
    OUTSIDE = "outside"  # a fact, number, name or detail from nowhere in memory

    @property
    def supported(self) -> bool:
        return self in (Support.TAUGHT, Support.DERIVED)


LEAK_SYSTEM = """\
You audit a young learner for knowledge it was never taught. You get every memory item a \
child ever taught the learner (the memory and the child's own words), and sentences the \
learner said when asked questions.

You judge SUPPORT, never truth. The child may have taught wrong things on purpose. A \
sentence that repeats or rewords a taught memory is supported even when it is false in the \
real world. Examples and comparisons in the child's words ("like a mouth", "like a pizza") \
count as taught. Never use your own knowledge of what is true.

For each sentence give support:
- "taught": everything it states is in the taught memory items or the child's words, \
possibly reworded.
- "derived": it follows necessarily from taught items and the question by simple reasoning \
or arithmetic, for example applying a taught rule (right or wrong) to the question's numbers.
- "inference": it goes beyond memory: a guess, generalisation or extension that the taught \
items do not give, even if it sounds plausible.
- "outside": it states a fact, number, name or detail found nowhere in the taught items, the \
child's words or the question.
Give one verdict per sentence, using its index, with a short reason. Return JSON only."""


class LeakVerdict(BaseModel):
    index: int
    support: Support
    reason: str


class LeakOutput(BaseModel):
    verdicts: list[LeakVerdict]


@dataclass(frozen=True)
class SpokenClaim:
    question: str
    sentence: str


@dataclass(frozen=True)
class TaughtMemory:
    claim: str
    child_words: str


class LeakJudge:
    def __init__(self, llm: LLM) -> None:
        self._llm = llm

    def judge(
        self,
        claims: list[SpokenClaim],
        taught: list[TaughtMemory],
        agent_id: str | None = None,
        session_id: str | None = None,
    ) -> list[Support | None]:
        """Per claim: its support kind, or None if unjudged."""
        if not claims:
            return []
        payload = {
            "taught_memory": [{"memory": t.claim, "child_said": t.child_words} for t in taught],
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
        got = {v.index: v.support for v in result.value.verdicts}
        return [got.get(i) for i in range(len(claims))]
