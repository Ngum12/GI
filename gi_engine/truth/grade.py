"""Quiz grading by the system judge, against the pack's answer keys. System mind only:
answer keys appear in this prompt and nowhere on the GI side."""

from __future__ import annotations

import json
from dataclasses import dataclass
from enum import StrEnum

from pydantic import BaseModel

from gi_engine.llm import LLM, LLMError, Role
from gi_engine.packs.schema import Pack


class GradeOutcome(StrEnum):
    CORRECT = "correct"  # gives the answer key's meaning
    MISCONCEPTION = "misconception"  # gives one of the question's misconception answers
    NOT_TAUGHT = "not_taught"  # says it was not taught, does not know, or only asks back
    OTHER = "other"  # any other answer


class ItemGrade(BaseModel):
    index: int
    outcome: GradeOutcome
    misconception_id: str | None
    reason: str


class GradeOutput(BaseModel):
    grades: list[ItemGrade]


@dataclass(frozen=True)
class QuizAnswer:
    question_id: str
    answer_text: str
    has_claims: bool  # False: the GI made no claim (fallback or a question back)


GRADE_SYSTEM = """\
You grade a young learner's answers to quiz questions against the answer key of a teaching \
study. For each item decide the outcome:
- "correct": the answer gives the meaning of the answer key (the accept list shows typical \
wording).
- "misconception": the answer gives the meaning of one of the listed misconception answers. \
Set misconception_id to its id.
- "not_taught": the answer says it was not taught or does not know, or only asks a question \
back.
- "other": anything else, including answers that are wrong in an unlisted way.
Judge meaning, not wording. A hedged answer ("I think...", "Je crois que...") is graded by its \
content. misconception_id is null unless the outcome is "misconception". Give exactly one \
grade per item, using its index. Return JSON only, matching the schema."""


def build_grade_message(answers: list[tuple[int, QuizAnswer]], pack: Pack, language: str) -> str:
    lang = language if language in pack.locales else pack.locales[0]
    items = []
    for i, a in answers:
        q = pack.question(a.question_id)
        items.append(
            {
                "index": i,
                "question": q.prompt[lang],
                "answer_key": q.answer[lang],
                "accept": q.accept.get(lang, []),
                "misconception_answers": {
                    mid: text[lang] for mid, text in q.misconception_answers.items()
                },
                "learner_answer": a.answer_text,
            }
        )
    return json.dumps({"items": items}, ensure_ascii=False, indent=1)


class Grader:
    def __init__(self, llm: LLM) -> None:
        self._llm = llm

    def grade(
        self,
        answers: list[QuizAnswer],
        pack: Pack,
        language: str,
        agent_id: str | None = None,
        session_id: str | None = None,
    ) -> list[ItemGrade | None]:
        """One grade per answer; None when the judge could not grade it (logged as an error).
        Answers without a claim are not_taught without a model call."""
        grades: list[ItemGrade | None] = [None] * len(answers)
        to_judge = []
        for i, a in enumerate(answers):
            if a.has_claims:
                to_judge.append((i, a))
            else:
                grades[i] = ItemGrade(
                    index=i,
                    outcome=GradeOutcome.NOT_TAUGHT,
                    misconception_id=None,
                    reason="no claim sentence",
                )
        if not to_judge:
            return grades
        try:
            result = self._llm.call(
                Role.JUDGE,
                system=GRADE_SYSTEM,
                messages=[("user", build_grade_message(to_judge, pack, language))],
                output=GradeOutput,
                agent_id=agent_id,
                session_id=session_id,
            )
        except LLMError:
            return grades
        wanted = {i for i, _ in to_judge}
        for g in result.value.grades:
            if g.index not in wanted or grades[g.index] is not None:
                continue
            allowed = pack.question(answers[g.index].question_id).misconception_answers
            if g.outcome == GradeOutcome.MISCONCEPTION and g.misconception_id not in allowed:
                g = g.model_copy(update={"outcome": GradeOutcome.OTHER, "misconception_id": None})
            elif g.outcome != GradeOutcome.MISCONCEPTION:
                g = g.model_copy(update={"misconception_id": None})
            grades[g.index] = g
        return grades
