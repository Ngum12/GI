"""Verification run on every GI turn before it is spoken. Identical for both backends.

Our code splits the draft into sentences and settles questions, meta lines and contentless
exclamations; the voice model's own labels are never trusted. Every other sentence goes to
the verify model, which says whether it is a statement or a feeling.

Statements get every claim check: (1) structure: they cite ids from this turn's recalled
set; (2) lexical: numbers and words outside the common child vocabulary must come from the
cited items or the child's current turn, and FUZZY items give no exact numbers; a number or
term from neither is allowed only if the verify model confirms it is derived from them;
(3) entailment: the verify model confirms the statement follows from the cited items.
Feelings and questions get only the numbers-and-names check, against the context.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from dataclasses import dataclass
from enum import StrEnum

from pydantic import BaseModel

from gi_engine.extraction.checks import numbers
from gi_engine.llm import LLM, LLMError, Role
from gi_engine.locales import Vocabulary
from gi_engine.memory.models import RecalledItem
from gi_engine.text import content_tokens, fold, stem, words
from gi_engine.voice.align import normalize, split_sentences
from gi_engine.voice.models import Draft, Sentence, SentenceCheck, SentenceType, VoiceRequest

STRUCTURE, LEXICAL, ENTAILMENT = "structure", "lexical", "entailment"
# The verify model could not answer (refusal, bad output, outage). The sentence is still
# blocked (fail closed), but this is an outage, never counted as leakage blocked.
VERIFY_UNAVAILABLE = "verify_unavailable"
_PREFIX = 4
_DIGIT = re.compile(r"\d")
_NAME = re.compile(r"(?<![.!?]\s)(?<!^)\b([A-ZÀ-Þ][\w'-]+)")

ENTAILMENT_SYSTEM = """\
You check a young learner's sentences against its memory. For each sentence:
1. kind: "feeling" if it only expresses the learner's feeling or reaction (joy, surprise, \
thanks, liking, wanting to learn) and states no fact about the world or the topic. \
Otherwise "statement". Decide from meaning only.
2. follows (for statements; set true for feelings): true only if everything the sentence \
states follows from the memory items given for it plus what the child just said, allowing \
simple reasoning, combining items and arithmetic. A number or word listed in \
needs_derivation is acceptable only if it is derived that way (for example 2/6 from "take \
2 of the 6 pieces" and the memory "the top number is how many you take"). A sentence that \
adds any fact, number, name or detail not given or derived does NOT follow, even if it is \
true in the real world. A sentence that repeats a wrong memory DOES follow: you check \
grounding, not truth.
Give one verdict per sentence, using its index. Return JSON only."""


class SentenceKind(StrEnum):
    STATEMENT = "statement"
    FEELING = "feeling"


class EntailmentVerdict(BaseModel):
    index: int
    kind: SentenceKind
    follows: bool
    reason: str


class EntailmentOutput(BaseModel):
    verdicts: list[EntailmentVerdict]


@dataclass(frozen=True)
class _Judged:
    kind: SentenceKind | None  # None: the verify model gave no answer
    follows: bool
    reason: str


@dataclass(frozen=True)
class _Candidate:
    index: int
    sentence: Sentence
    structure: list[str]
    hard: list[str]  # lexical failures no derivation can excuse
    needs_derivation: list[str]  # numbers and terms found in neither memory nor the child turn


def names(text: str) -> set[str]:
    """Capitalised words that do not start a sentence: a cheap named-entity detector."""
    return {fold(m) for m in _NAME.findall(text)}


class Verifier:
    def __init__(
        self,
        llm: LLM | None,
        stopwords: Iterable[str],
        hedge_words: Iterable[str] = (),
        meta_phrases: Iterable[str] = (),
        vocabulary: Vocabulary | None = None,
    ) -> None:
        """llm=None: no verify model (tests of the code steps only). Then every candidate is
        treated as a statement and nothing needing derivation can pass."""
        self._llm = llm
        self._stopwords = (*stopwords, *hedge_words)
        self._known = {fold(w) for w in self._stopwords}
        self._vocabulary = vocabulary
        # Meta phrases (the locale's not_taught line) are matched sentence by sentence.
        self._meta = tuple(s for phrase in meta_phrases for s in split_sentences(phrase))

    def _common(self, token: str) -> bool:
        if token in self._known:
            return True
        return self._vocabulary is not None and self._vocabulary.knows(token)

    # ---------------------------------------------------------------- code steps

    def _structure(self, s: Sentence, req: VoiceRequest) -> list[str]:
        if not s.memory_ids:
            return ["claim cites no memory item"]
        unknown = sorted(set(s.memory_ids) - req.recalled_ids())
        return [f"cites ids not recalled this turn: {', '.join(unknown)}"] if unknown else []

    def _lexical_claim(self, s: Sentence, req: VoiceRequest) -> tuple[list[str], list[str]]:
        """(hard failures, numbers and terms needing derivation)."""
        cited = [r for r in req.recalled if r.item.id in s.memory_ids]
        clear = [r for r in cited if not r.fuzzy]
        hard: list[str] = []

        allowed_numbers = numbers(req.child_turn)
        for r in clear:
            allowed_numbers |= numbers(r.item.claim) | numbers(r.item.child_words)
        fuzzy_only: set[str] = set()
        for r in cited:
            if r.fuzzy:
                fuzzy_only |= numbers(r.item.claim) | numbers(r.item.child_words)
        fuzzy_only -= allowed_numbers
        sentence_numbers = numbers(s.text)
        if sentence_numbers & fuzzy_only:
            hard.append("exact number from a FUZZY memory")
        new_numbers = sorted(sentence_numbers - allowed_numbers - fuzzy_only)

        sources = [t for r in cited for t in (r.item.claim, r.item.child_words)]
        sources.append(req.child_turn)
        source_tokens = {stem(t) for src in sources for t in words(src)}
        prefixes = {t[:_PREFIX] for t in source_tokens if len(t) >= _PREFIX}
        new_terms = sorted(
            {
                t
                for t in words(s.text)
                if not _DIGIT.search(t)
                and not self._common(t)
                and stem(t) not in source_tokens
                and not (len(t) >= _PREFIX and t[:_PREFIX] in prefixes)
            }
        )
        return hard, new_numbers + new_terms

    def _lexical_other(self, s: Sentence, req: VoiceRequest) -> list[str]:
        """Feelings and questions: only numbers and names, against the whole context."""
        context = [req.child_turn, *(t.text for t in req.turns)]
        context += [t for r in req.recalled for t in (r.item.claim, r.item.child_words)]
        allowed_numbers = set().union(*(numbers(c) for c in context)) if context else set()
        allowed_names = {t for c in context for t in content_tokens(c, ())}
        reasons = []
        invented = numbers(s.text) - allowed_numbers
        if invented:
            reasons.append(f"numbers not in context: {', '.join(sorted(invented))}")
        new_names = sorted(n for n in names(s.text) if n not in allowed_names)
        if new_names:
            reasons.append(f"names not in context: {', '.join(new_names)}")
        return reasons

    # ---------------------------------------------------------------- verify model

    def _judge(self, candidates: list[_Candidate], req: VoiceRequest) -> dict[int, _Judged]:
        if not candidates:
            return {}
        if self._llm is None:
            return {
                c.index: _Judged(SentenceKind.STATEMENT, not c.needs_derivation, "not checked")
                for c in candidates
            }
        by_id = {r.item.id: r for r in req.recalled}
        payload = {
            "child_just_said": req.child_turn,
            "sentences": [
                {
                    "index": c.index,
                    "sentence": c.sentence.text,
                    "memory": [by_id[m].item.claim for m in c.sentence.memory_ids if m in by_id],
                    "needs_derivation": c.needs_derivation,
                }
                for c in candidates
            ],
        }
        try:
            result = self._llm.call(
                Role.VERIFY,
                system=ENTAILMENT_SYSTEM,
                messages=[("user", json.dumps(payload, ensure_ascii=False, indent=1))],
                output=EntailmentOutput,
                agent_id=req.agent_id,
                session_id=req.session_id,
            )
        except LLMError as e:  # refusal, bad output, outage: fail closed
            reason = f"verify model unavailable: {type(e).__name__}"
            return {c.index: _Judged(None, False, reason) for c in candidates}
        got = {v.index: _Judged(v.kind, v.follows, v.reason) for v in result.value.verdicts}
        missing = _Judged(None, False, "verify model gave no verdict for this sentence")
        return {c.index: got.get(c.index, missing) for c in candidates}

    # ---------------------------------------------------------------- all steps

    def check(self, draft: Draft, req: VoiceRequest) -> list[SentenceCheck]:
        sentences = normalize(draft.sentences, req.recalled, self._stopwords, self._meta)
        checks: list[SentenceCheck] = []
        candidates: list[_Candidate] = []
        for i, s in enumerate(sentences):
            check = SentenceCheck(text=s.text, type=s.type, memory_ids=s.memory_ids, passed=True)
            checks.append(check)
            if s.type == SentenceType.CLAIM:
                hard, needs = self._lexical_claim(s, req)
                candidates.append(_Candidate(i, s, self._structure(s, req), hard, needs))
            else:
                self._fail(check, LEXICAL, self._lexical_other(s, req))

        judged = self._judge(candidates, req)
        for c in candidates:
            check, verdict = checks[c.index], judged[c.index]
            if verdict.kind == SentenceKind.FEELING:
                check.type, check.memory_ids = SentenceType.FEELING, []
                check.reasons.append(verdict.reason)
                self._fail(check, LEXICAL, self._lexical_other(c.sentence, req))
                continue
            if c.structure:
                self._fail(check, STRUCTURE, c.structure)
            elif verdict.kind is None:
                self._fail(check, VERIFY_UNAVAILABLE, [verdict.reason])
            elif c.hard:
                self._fail(check, LEXICAL, c.hard)
            elif not verdict.follows:
                if c.needs_derivation:
                    detail = f"not in memory and not derived: {', '.join(c.needs_derivation)}"
                    self._fail(check, LEXICAL, [detail, verdict.reason])
                else:
                    self._fail(check, ENTAILMENT, [verdict.reason])
            else:
                if c.needs_derivation:
                    check.reasons.append(f"derived: {', '.join(c.needs_derivation)}")
                check.reasons.append(verdict.reason)
        return checks

    @staticmethod
    def _fail(check: SentenceCheck, failure: str, reasons: list[str]) -> None:
        if reasons:
            check.passed = False
            check.failures.append(failure)
            check.reasons += reasons


def failure_counts(checks: list[SentenceCheck]) -> dict[str, int]:
    """Claim sentences failing each step. An outage is its own count, never 'entailment'."""
    keys = (STRUCTURE, LEXICAL, ENTAILMENT, VERIFY_UNAVAILABLE)
    claims = [c for c in checks if c.type == SentenceType.CLAIM]
    return {k: sum(k in c.failures for c in claims) for k in keys}


def only_fuzzy(sentence: Sentence, recalled: list[RecalledItem]) -> bool:
    cited = [r for r in recalled if r.item.id in sentence.memory_ids]
    return bool(cited) and all(r.fuzzy for r in cited)
