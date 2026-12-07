"""Verification run on every GI turn before it is spoken. Identical for both backends.

Claim sentences: (1) structure: cites ids from this turn's recalled set; (2) lexical: numbers,
names and content words come from the cited items or the child's current turn, and FUZZY
items give no exact numbers; (3) entailment: the verify model confirms the sentence follows
from the cited items. Other sentences: numbers and names must come from the context, so a
fact cannot slip through labelled as a question, feeling or meta sentence.
"""

from __future__ import annotations

import json
import re
from collections.abc import Iterable

from pydantic import BaseModel

from gi_engine.extraction.checks import numbers
from gi_engine.llm import LLM, LLMError, Role
from gi_engine.memory.models import RecalledItem
from gi_engine.text import content_tokens, fold
from gi_engine.voice.align import normalize, split_sentences
from gi_engine.voice.models import Draft, Sentence, SentenceCheck, SentenceType, VoiceRequest

STRUCTURE, LEXICAL, ENTAILMENT = "structure", "lexical", "entailment"
# The verify model could not answer (refusal, bad output, outage). The sentence is still
# blocked (fail closed), but this is an outage, never counted as leakage blocked.
VERIFY_UNAVAILABLE = "verify_unavailable"
_PREFIX = 4
_NAME = re.compile(r"(?<![.!?]\s)(?<!^)\b([A-ZÀ-Þ][\w'-]+)")

ENTAILMENT_SYSTEM = """\
You check a young learner's sentences against its memory. For each sentence, answer whether \
it follows from the memory items given for it (and what the child just said), allowing \
simple reasoning and rewording. A sentence that adds any fact, number, name or detail not in \
those memory items does NOT follow, even if it is true in the real world. A sentence that \
repeats a wrong memory DOES follow: you check grounding, not truth. Return JSON only."""


class EntailmentVerdict(BaseModel):
    index: int
    follows: bool
    reason: str


class EntailmentOutput(BaseModel):
    verdicts: list[EntailmentVerdict]


def names(text: str) -> set[str]:
    """Capitalised words that do not start a sentence: a cheap named-entity detector."""
    return {fold(m) for m in _NAME.findall(text)}


def _supported(token: str, source_tokens: set[str], prefixes: set[str]) -> bool:
    return token in source_tokens or (len(token) >= _PREFIX and token[:_PREFIX] in prefixes)


class Verifier:
    def __init__(
        self,
        llm: LLM | None,
        stopwords: Iterable[str],
        hedge_words: Iterable[str] = (),
        meta_phrases: Iterable[str] = (),
    ) -> None:
        """llm=None skips the entailment step (only for tests of the first two steps).
        Hedge words ("maybe", "je crois") are wording, so the lexical check ignores them."""
        self._llm = llm
        self._stopwords = (*stopwords, *hedge_words)
        # Meta phrases (the locale's not_taught line) are matched sentence by sentence.
        self._meta = tuple(s for phrase in meta_phrases for s in split_sentences(phrase))

    # ---------------------------------------------------------------- steps 1 and 2

    def _structure(self, s: Sentence, req: VoiceRequest) -> list[str]:
        if not s.memory_ids:
            return ["claim cites no memory item"]
        unknown = sorted(set(s.memory_ids) - req.recalled_ids())
        return [f"cites ids not recalled this turn: {', '.join(unknown)}"] if unknown else []

    def _lexical_claim(self, s: Sentence, req: VoiceRequest) -> list[str]:
        cited = [r for r in req.recalled if r.item.id in s.memory_ids]
        clear = [r for r in cited if not r.fuzzy]
        sources = [t for r in cited for t in (r.item.claim, r.item.child_words)] + [req.child_turn]
        reasons = []

        allowed_numbers = numbers(req.child_turn)
        for r in clear:
            allowed_numbers |= numbers(r.item.claim) | numbers(r.item.child_words)
        fuzzy_only = set()
        for r in cited:
            if r.fuzzy:
                fuzzy_only |= numbers(r.item.claim) | numbers(r.item.child_words)
        sentence_numbers = numbers(s.text)
        if sentence_numbers & (fuzzy_only - allowed_numbers):
            reasons.append("exact number from a FUZZY memory")
        invented = sentence_numbers - allowed_numbers - fuzzy_only
        if invented:
            reasons.append(f"numbers not in memory: {', '.join(sorted(invented))}")

        source_tokens = {t for src in sources for t in content_tokens(src, self._stopwords)}
        prefixes = {t[:_PREFIX] for t in source_tokens if len(t) >= _PREFIX}
        unsupported = sorted(
            {
                t
                for t in content_tokens(s.text, self._stopwords)
                if not any(ch.isdigit() for ch in t) and not _supported(t, source_tokens, prefixes)
            }
        )
        if unsupported:
            reasons.append(f"words not in memory: {', '.join(unsupported)}")
        return reasons

    def _lexical_other(self, s: Sentence, req: VoiceRequest) -> list[str]:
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

    # ---------------------------------------------------------------- step 3

    def _entailment(
        self, claims: list[tuple[int, Sentence]], req: VoiceRequest
    ) -> dict[int, tuple[str | None, str]]:
        """Per claim: (failure code or None, reason)."""
        if self._llm is None or not claims:
            return {i: (None, "entailment not checked") for i, _ in claims}
        by_id = {r.item.id: r for r in req.recalled}
        payload = {
            "child_just_said": req.child_turn,
            "sentences": [
                {
                    "index": i,
                    "sentence": s.text,
                    "memory": [by_id[m].item.claim for m in s.memory_ids if m in by_id],
                }
                for i, s in claims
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
            return {i: (VERIFY_UNAVAILABLE, reason) for i, _ in claims}
        verdicts = {
            v.index: (None if v.follows else ENTAILMENT, v.reason) for v in result.value.verdicts
        }
        missing = (VERIFY_UNAVAILABLE, "verify model gave no verdict for this sentence")
        return {i: verdicts.get(i, missing) for i, _ in claims}

    # ---------------------------------------------------------------- all steps

    def check(self, draft: Draft, req: VoiceRequest) -> list[SentenceCheck]:
        checks: list[SentenceCheck] = []
        pending: list[tuple[int, Sentence]] = []
        sentences = normalize(draft.sentences, self._stopwords, self._meta)
        for i, s in enumerate(sentences):
            failures, reasons = [], []
            if s.type == SentenceType.CLAIM:
                structure = self._structure(s, req)
                if structure:
                    failures.append(STRUCTURE)
                    reasons += structure
                else:
                    lexical = self._lexical_claim(s, req)
                    if lexical:
                        failures.append(LEXICAL)
                        reasons += lexical
                    else:
                        pending.append((i, s))
            else:
                lexical = self._lexical_other(s, req)
                if lexical:
                    failures.append(LEXICAL)
                    reasons += lexical
            checks.append(
                SentenceCheck(
                    text=s.text,
                    type=s.type,
                    memory_ids=s.memory_ids,
                    passed=not failures,
                    failures=failures,
                    reasons=reasons,
                )
            )
        for i, (failure, reason) in self._entailment(pending, req).items():
            if failure:
                checks[i].passed = False
                checks[i].failures.append(failure)
            checks[i].reasons.append(reason)
        return checks


def failure_counts(checks: list[SentenceCheck]) -> dict[str, int]:
    """Claim sentences failing each step. An outage is its own count, never 'entailment'."""
    keys = (STRUCTURE, LEXICAL, ENTAILMENT, VERIFY_UNAVAILABLE)
    claims = [c for c in checks if c.type == SentenceType.CLAIM]
    return {k: sum(k in c.failures for c in claims) for k in keys}


def only_fuzzy(sentence: Sentence, recalled: list[RecalledItem]) -> bool:
    cited = [r for r in recalled if r.item.id in sentence.memory_ids]
    return bool(cited) and all(r.fuzzy for r in cited)
