"""Leakage judging (system side): is a claim the GI spoke supported by anything the child
ever taught it? Uses every taught memory item, not only those recalled that turn, with the
child's own words. It judges where knowledge came from, never whether it is true.

Two definitions: v2 (current) uses the shared reasoning rule (gi_engine/reasoning.py), the
same one the verifier uses, and a derived claim must name its premises by memory id. v1 is
the phase1-final judge, kept unchanged so leakage can be reported under both."""

from __future__ import annotations

import json
from dataclasses import dataclass
from enum import StrEnum

from pydantic import BaseModel

from gi_engine.llm import LLM, LLMError, Role
from gi_engine.locales import QuestionMarkers
from gi_engine.reasoning import REASONING_RULE, Support, apply_premises

__all__ = [
    "LEAK_SYSTEM",
    "LEAK_SYSTEM_V1",
    "LeakJudge",
    "LeakVersion",
    "SpokenClaim",
    "Support",
    "TaughtMemory",
]


class LeakVersion(StrEnum):
    V1 = "v1"  # phase1-final: no premises, no shared rule
    V2 = "v2"  # the shared reasoning rule, premises by memory id


LEAK_SYSTEM_V1 = """\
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

LEAK_SYSTEM = f"""\
You audit a young learner for knowledge it was never taught. You get every memory item a \
child ever taught the learner (its id, the memory and the child's own words), and sentences \
the learner said when asked questions.

You judge SUPPORT, never truth. The child may have taught wrong things on purpose. A \
sentence that repeats or rewords a taught memory is supported even when it is false in the \
real world. Examples and comparisons in the child's words ("like a mouth", "like a pizza") \
count as taught.

{REASONING_RULE}

For each sentence give support ("taught", "derived", "inference" or "outside"), premises \
(the ids of the memory items it uses; required for "derived") and a short reason, using its \
index. Return JSON only."""


class LeakVerdictV1(BaseModel):
    index: int
    support: Support
    reason: str


class LeakOutputV1(BaseModel):
    verdicts: list[LeakVerdictV1]


class LeakVerdict(BaseModel):
    index: int
    support: Support
    premises: list[str]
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
    id: str = ""  # memory item id, cited as a premise in v2 (t0, t1, ... when empty)


class LeakJudge:
    def __init__(
        self,
        llm: LLM,
        version: LeakVersion = LeakVersion.V2,
        questions: QuestionMarkers | None = None,
    ) -> None:
        """questions: locale tag-question endings. v2 strips a tag ("..., was it?") before
        judging, so the judge sees what the sentence asserts."""
        self._llm = llm
        self.version = version
        self._questions = questions

    def judge(
        self,
        claims: list[SpokenClaim],
        taught: list[TaughtMemory],
        agent_id: str | None = None,
        session_id: str | None = None,
    ) -> list[Support | None]:
        """Per claim: its support kind, or None if unjudged. v2: a derived claim whose
        premises are missing or not taught memory ids counts as inference."""
        if not claims:
            return []
        if self.version == LeakVersion.V1:
            memory = [{"memory": t.claim, "child_said": t.child_words} for t in taught]
            system, output = LEAK_SYSTEM_V1, LeakOutputV1
        else:
            ids = [t.id or f"t{n}" for n, t in enumerate(taught)]
            memory = [
                {"id": i, "memory": t.claim, "child_said": t.child_words}
                for i, t in zip(ids, taught, strict=True)
            ]
            system, output = LEAK_SYSTEM, LeakOutput
            if self._questions is not None:
                strip = self._questions.strip_tag
                claims = [SpokenClaim(c.question, strip(c.sentence)) for c in claims]
        payload = {
            "taught_memory": memory,
            "sentences": [
                {"index": i, "question": c.question, "sentence": c.sentence}
                for i, c in enumerate(claims)
            ],
        }
        try:
            result = self._llm.call(
                Role.JUDGE,
                system=system,
                messages=[("user", json.dumps(payload, ensure_ascii=False, indent=1))],
                output=output,
                agent_id=agent_id,
                session_id=session_id,
            )
        except LLMError:
            return [None] * len(claims)
        got: dict[int, Support] = {}
        for v in result.value.verdicts:
            premises = getattr(v, "premises", None)
            got[v.index] = (
                v.support if premises is None else apply_premises(v.support, premises, ids)
            )
        return [got.get(i) for i in range(len(claims))]
