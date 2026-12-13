"""Verification run on every GI turn before it is spoken. Identical for both backends.

Our code splits the draft into sentences and settles questions, meta lines and contentless
exclamations; the voice model's own labels are never trusted. Every other sentence goes to
the verify model, which says whether it is a statement, a feeling or meta (talk about its own
memory or learning).

Statements get every claim check: (1) structure: they cite ids from this turn's recalled
set; (2) lexical: numbers and words outside the common child vocabulary must come from the
cited items or the child's current turn, and FUZZY items give no exact numbers; a number or
term from neither is allowed only if the verify model confirms it is derived from them;
(3) entailment: under the shared reasoning rule (gi_engine/reasoning.py) the verify model
says the statement is taught or derived from the cited items; a derived one must name its
premises, and each must be a cited, recalled id.
Feelings and questions get only the numbers-and-names check, against the context. Meta
sentences get the numbers-and-names check and the topic-word check: every word outside the
common child vocabulary must come from the context, so "I don't remember that X" cannot
smuggle in a fact X.
GI's own voice words (memory, learning) and its own name count as common words (locale data).
A question is checked like a claim when it may take a fact for granted: it has a word or a
number the child did not just say ("Why do you go every day?" when memory says Saturday).
A claim that turns a memory item's subject into "you" ("you dig tunnels" for "Moles dig
tunnels") fails the lexical step.
Numbers said as words count as numbers ("deux tasses" is 2), so a FUZZY memory gives no exact
number in words either.
A one-step result of a rule the child taught passes in code when the sentence uses the rule's
words and the result follows from the child's rule on the child's number, right or wrong
("double means add 1": "double 7 is 8?" passes, "double 7 is 14?" is blocked as knowledge from
outside). The rule wordings are locale data (gi_engine/voice/numbers.py).
A claim that compares ("roots are like a mouth", "1/8 c'est comme 1/4") is an inference unless
the child made that comparison: one source (the child's turn or one recalled item) has a
comparison word and words of both sides. Otherwise it fails entailment in code, whatever the
verify model says. The comparison wordings are locale data (voice_guards.yaml, comparison).
A sentence that says the child taught a fact ("You taught me that X", "Tu m'as appris que X")
states X: if the verify model calls it meta, it is judged again with a note saying so, and if
it is still not a statement it is blocked. A sentence that refers to the situation in the
child's own question ("You're asking about a field cut into 8 parts"), every word and number
from the child's turn, needs no memory: it is meta if the verify model finds it adds nothing
to what the child said (no answer, no fact). Stating that situation as GI's own knowledge
("Je sais, un champ ...") stays a claim that needs memory.
A sentence where GI talks about itself in stop words and voice words only ("Je serai là quand tu
reviendras") states no fact: it is settled as meta in code.
The app's own name (voice_guards.yaml app_name) fails any sentence unless the child said it
this turn: our voice model picked it up in training, and no child taught it.
Code first (code_first, the playground's switch): a claim that says one cited, clear, active
memory item back word for word, bare or in a recall frame ("You said X."), with every code step
passed, nothing needing derivation, no comparison and no correction phrase, passes in code;
the verify model sees only the other sentences. Anything less certain goes to the model.
"""

from __future__ import annotations

import dataclasses
import json
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass
from enum import StrEnum

from pydantic import BaseModel

from gi_engine.llm import LLM, LLMError, Role
from gi_engine.locales import Locales, QuestionMarkers, Vocabulary
from gi_engine.memory.models import RecalledItem, Status
from gi_engine.reasoning import REASONING_RULE, Support, premises_ok
from gi_engine.text import content_tokens, fold, stem, words
from gi_engine.voice import config as voice_config
from gi_engine.voice.align import cite, normalize, split_sentences
from gi_engine.voice.fuzzy_ask import FuzzyAsk
from gi_engine.voice.models import Draft, Sentence, SentenceCheck, SentenceType, VoiceRequest
from gi_engine.voice.numbers import UNIT, as_values

STRUCTURE, LEXICAL, ENTAILMENT = "structure", "lexical", "entailment"
# The verify model could not answer (refusal, bad output, outage). The sentence is still
# blocked (fail closed), but this is an outage, never counted as leakage blocked.
VERIFY_UNAVAILABLE = "verify_unavailable"
_PREFIX = 4
_DIGIT = re.compile(r"\d")
_NAME = re.compile(r"(?<![.!?]\s)(?<!^)\b([A-ZÀ-Þ][\w'-]+)")

_ANSWER_LINE = "Give one verdict per sentence, using its index. Return JSON only."
_COMPACT_ANSWER_LINE = (
    "Give one verdict per sentence, using its index: kind, support and premises only, with no "
    "explanation. Return JSON only."
)
ENTAILMENT_SYSTEM = f"""\
You check a young learner's sentences against its memory. For each sentence:
1. kind, decided from meaning only:
   - "feeling": only expresses the learner's feeling or reaction (joy, surprise, thanks, \
liking) and states no fact about the world or the topic.
   - "meta": only talks about the learner's own memory or learning (what it remembers, was \
taught, wants to learn) and states no fact about the world or the topic. "I don't remember \
that one" is meta; "I remember that X" states X, so it is a statement.
   - "question": only asks the child something and states nothing about the world or the \
topic.
   - "statement": anything that states something about the world or the topic. A sentence \
that asserts something and ends in a question is a statement: a tag question ("You have \
7.5, was it?", "..., right?", "..., n'est-ce pas ?") or a hedged guess ("I think X?", \
"Je crois que X ?"). Judge what it asserts.
2. support (for statements; give "taught" with no premises for feelings, meta and \
questions), by the reasoning rule below, using only the memory items given for that \
sentence (each has an id) plus what the child just said. premises: the ids of the memory \
items the sentence uses, only from those given for it (required for "derived"). What the \
child just said is the given situation, not a premise. A number or word listed in \
needs_derivation is acceptable only if the sentence is "derived" and that one step \
produces it (for example 2/6 from "take 2 of the 6 pieces" and the memory "the top number \
is how many you take"). A sentence that repeats a wrong memory is "taught": you check \
grounding, not truth.

{REASONING_RULE}

{_ANSWER_LINE}"""


# The compact format (voice config VERIFY_COMPACT, off): the same instructions, no explanation.
COMPACT_SYSTEM = ENTAILMENT_SYSTEM.replace(_ANSWER_LINE, _COMPACT_ANSWER_LINE)

# A sentence whose number was replaced by the result of the child's rule (logged by name).
RULE_REPAIR = "rule repair"


class SentenceKind(StrEnum):
    STATEMENT = "statement"
    FEELING = "feeling"
    META = "meta"
    QUESTION = "question"


class EntailmentVerdict(BaseModel):
    index: int
    kind: SentenceKind
    support: Support
    premises: list[str]
    reason: str


class EntailmentOutput(BaseModel):
    verdicts: list[EntailmentVerdict]


class CompactVerdict(BaseModel):
    index: int
    kind: SentenceKind
    support: Support
    premises: list[str]


class CompactOutput(BaseModel):
    verdicts: list[CompactVerdict]


@dataclass(frozen=True)
class _Judged:
    kind: SentenceKind | None  # None: the verify model gave no answer
    follows: bool
    reason: str


@dataclass(frozen=True)
class Settled:
    """A sentence passed in code with no verify-model call (code first, or a code rule). The
    child app re-checks it with the verify model after the reply (the shadow check)."""

    sentence: Sentence  # as the verifier checked it (type, cited ids)
    by: str  # voice config CODE_FIRST, or CODE_RULE and the rule
    kind: SentenceKind  # what code settled it as
    question: bool = False  # a question checked like a claim


@dataclass(frozen=True)
class ShadowResult:
    """The verify model's verdict on a sentence settled in code. would_block: the model calls it
    a statement its memory does not support (it would have been dropped); kind_differs: the
    model types it otherwise. Either is a disagreement; an unanswered call is neither."""

    text: str
    by: str
    code_kind: str
    model_kind: str | None
    follows: bool
    reason: str
    memory_ids: list[str]

    @property
    def would_block(self) -> bool:
        return self.model_kind == SentenceKind.STATEMENT and not self.follows

    @property
    def kind_differs(self) -> bool:
        return self.model_kind is not None and self.model_kind != self.code_kind

    @property
    def disagrees(self) -> bool:
        return self.would_block or self.kind_differs

    def as_json(self) -> dict[str, object]:
        return dataclasses.asdict(self) | {
            "would_block": self.would_block,
            "kind_differs": self.kind_differs,
            "disagrees": self.disagrees,
        }


@dataclass(frozen=True)
class _Candidate:
    index: int
    sentence: Sentence
    structure: list[str]
    hard: list[str]  # lexical failures no derivation can excuse
    needs_derivation: list[str]  # numbers and terms found in neither memory nor the child turn
    question: bool = False  # a question checked like a claim
    comparison: str | None = None  # a comparison the child never made (inference, in code)
    note: str | None = None  # an extra instruction for this sentence in the verify payload
    situation: bool = False  # refers to the situation in the child's question (no memory)


# Added to the verify payload for a question checked like a claim. Only such questions carry
# it, so the system prompt (and every recorded verify call) stays the same.
QUESTION_NOTE = (
    'This sentence is a question. If it takes a fact for granted ("Why do you go every day?") '
    'or proposes an answer ("So half of 8 is 4?"), it is a statement: judge the fact it takes '
    "for granted or proposes. Only if it states nothing is it a question."
)


# Added to the verify payload for a sentence that refers to the situation in the child's
# question. Only such sentences carry it.
SITUATION_NOTE = (
    "This sentence refers to the situation in the child's own question (\"You're asking about "
    'a field cut into 8 parts"). It is "taught" only if it says nothing beyond what the child '
    'just said: no answer, no result, no fact. Anything more is "outside" or "inference".'
)

# Added to the verify payload, in a second call, for a sentence that says the child taught a
# fact ("You taught me that X") when the first call called it meta.
ATTRIBUTION_NOTE = (
    'This sentence says the child taught the learner something ("You taught me that X", '
    '"Tu m\'as appris que X"). It states X, so it is a statement: judge X against the memory.'
)


_RULE_WORD = re.compile(r"[a-z0-9]+")


def rule_words(text: str) -> list[str]:
    """Words as the code rules compare them: folded, apostrophes and punctuation dropped."""
    return _RULE_WORD.findall(fold(text))


def names(text: str) -> set[str]:
    """Capitalised words that do not start a sentence: a cheap named-entity detector."""
    return {fold(m) for m in _NAME.findall(text)}


def _has(stems: set[str], token: str) -> bool:
    """The token is among the stems, or shares its first letters with one of them."""
    if stem(token) in stems:
        return True
    return len(token) >= _PREFIX and any(s[:_PREFIX] == token[:_PREFIX] for s in stems)


def with_fraction_parts(found: set[str]) -> set[str]:
    """3/5 also allows 3 and 5: "what does the 5 tell us?" about the question's 3/5."""
    return found | {p for n in found if "/" in n for p in n.split("/") if p}


class Verifier:
    def __init__(
        self,
        llm: LLM | None,
        stopwords: Iterable[str],
        hedge_words: Iterable[str] = (),
        meta_phrases: Iterable[str] = (),
        vocabulary: Vocabulary | None = None,
        questions: QuestionMarkers | None = None,
        locales: Locales | None = None,
        compact: bool = voice_config.VERIFY_COMPACT,
        code_first: bool = voice_config.CODE_FIRST_VERIFY,
        code_rules: bool = voice_config.VERIFY_CODE_RULES,
        question_context: bool = voice_config.QUESTION_CONTEXT_WORDS,
        skip_code_failed: bool = voice_config.VERIFY_SKIP_CODE_FAILED,
    ) -> None:
        """llm=None: no verify model (tests of the code steps only). Then every candidate is
        treated as a statement and nothing needing derivation can pass. compact: the verify
        model answers without explanations (an experiment, off by default). code_first: word
        for word restatements of a cited item pass in code (see the module docstring)."""
        locales = locales or Locales()
        self._llm = llm
        self._compact = compact
        self.code_first = code_first
        rule_lists = locales.verify_rules()
        self._code_rules = rule_lists if code_rules else None
        self._question_lists = rule_lists if question_context else None
        self.skip_code_failed = skip_code_failed
        self._app_name = locales.guard_patterns("app_name")
        self._correction = locales.guard_patterns("correction")
        from gi_engine.voice.questions import TurnRules  # questions imports align, not verify

        self._turn_rules = TurnRules(locales)
        self._stopwords = (*stopwords, *hedge_words)
        self._names = locales.character_names()
        self._number_words = locales.number_words()
        self._rules = locales.rule_steps()
        self._self_words = locales.voice_only_self()
        self._voice = {fold(w) for w in self._stopwords} | locales.voice_words() | self._names
        self._known = self._voice | set(self._number_words.values)
        self._vocabulary = vocabulary
        # Meta phrases (the locale's not_taught line) are matched sentence by sentence.
        self._meta = tuple(s for phrase in meta_phrases for s in split_sentences(phrase))
        self._not_taught = locales.not_taught_patterns()
        self._questions = questions or locales.question_markers()
        self._subject = locales.subject_rules()
        self._compares, self._compare_made = locales.comparison_patterns()
        self._attribution = locales.guard_patterns("attribution")
        self._situation = locales.guard_patterns("situation")
        self._fuzzy_ask = FuzzyAsk(locales)
        q = self._questions
        self._question_words = frozenset(w for p in (*q.openers, *q.lead_ins) for w in words(p))
        self._question_words |= locales.question_free_words()

    def _num(self, text: str) -> set[str]:
        """Numbers in digits and in words, as digit strings."""
        return self._number_words.spoken(text)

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

        allowed_numbers = with_fraction_parts(self._num(req.child_turn))
        for r in clear:
            allowed_numbers |= self._num(r.item.claim) | self._num(r.item.child_words)
        fuzzy_only: set[str] = set()
        for r in cited:
            if r.fuzzy:
                fuzzy_only |= self._num(r.item.claim) | self._num(r.item.child_words)
        fuzzy_only -= allowed_numbers
        sentence_numbers = self._num(s.text)
        if sentence_numbers & fuzzy_only:
            hard.append("exact number from a FUZZY memory")
        swapped = self.subject_swap(s.text, [r.item.claim for r in cited])
        if swapped:
            hard.append(f"subject changed to the child: {swapped}")
        hard += self._app_named(s, req)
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

    def subject_swap(self, text: str, claims: list[str]) -> str | None:
        """ "you dig" when a cited item says "Moles dig": the verb of an item about someone
        else, after "you" / "tu". Items about the child or everyone ("We wear boots") keep
        "you", and so do asking verbs ("do you know"). Returns the swapped words."""
        sub = self._subject
        verbs: set[str] = set()
        own: set[str] = set()
        for claim in claims:
            toks = words(claim)
            found = {w[:_PREFIX] for w in toks if len(w) >= 3 and w not in self._known}
            if set(toks) & sub["free"]:
                own |= found
            else:
                verbs |= {w[:_PREFIX] for w in toks[1:] if len(w) >= 3 and w not in self._known}
        verbs -= own
        toks = words(text)
        for i, w in enumerate(toks):
            if w not in sub["pronouns"]:
                continue
            for nxt in toks[i + 1 : i + 1 + sub["lookahead"]]:
                if nxt in sub["skip"]:
                    continue
                if nxt not in sub["exempt"] and len(nxt) >= 3 and nxt[:_PREFIX] in verbs:
                    return f"{w} {nxt}"
                break
        return None

    def asserts_in_question(self, s: Sentence, req: VoiceRequest) -> bool:
        """A pure question with a word from nowhere it may come from, or a number from nowhere
        in the context, may take a fact for granted, so it is checked like a claim. Stop words,
        hedges, question words and GI's voice words do not count. A word may come from the
        child's turn; with question_context also from the child's earlier turns, the recalled
        items and the frozen asking words, except a relation word, which only the child's turn
        this time can give."""
        said = {stem(t) for t in words(req.child_turn)}
        # a number from nowhere in the context may be a proposed answer ("So half of 8 is 4?")
        context_numbers = set().union(*(self._num(c) for c in self._context(req)))
        if self._num(s.text) - with_fraction_parts(context_numbers):
            return True
        lists = (self._question_lists or {}).get(req.language.value)
        allowed, ask, relation = said, frozenset[str](), frozenset[str]()
        if lists is not None:
            ask, relation = lists["ask"], lists["question_relation"]
            earlier = [t.text for t in req.turns if t.speaker == "child"]
            earlier += [x for r in req.recalled for x in (r.item.claim, r.item.child_words)]
            allowed = said | {stem(t) for c in earlier for t in words(c)}
        for t in words(s.text):
            if _DIGIT.search(t):
                continue
            if t in relation:
                if not _has(said, t):
                    return True
                continue
            if t in self._known or t in self._question_words or t in ask:
                continue
            if not _has(allowed, t):
                return True
        return False

    @staticmethod
    def _context(req: VoiceRequest) -> list[str]:
        context = [req.child_turn, *(t.text for t in req.turns)]
        return context + [t for r in req.recalled for t in (r.item.claim, r.item.child_words)]

    def _is_name(self, token: str) -> bool:
        """A capitalised word is a name unless it is a common word ("I'm", "Yes")."""
        head = re.split(r"['’]", token)[0]
        return not (self._common(head) or self._common(token))

    def _lexical_other(self, s: Sentence, req: VoiceRequest) -> list[str]:
        """Feelings, questions and meta: numbers and names, against the whole context."""
        reasons = []
        invented = self._num(s.text) - self._context_numbers(req)
        if invented:
            reasons.append(f"numbers not in context: {', '.join(sorted(invented))}")
        return reasons + self._new_names(s, req) + self._app_named(s, req)

    def _app_named(self, s: Sentence, req: VoiceRequest) -> list[str]:
        """The app's own name, which the child did not say this turn."""
        found = [p for p in self._app_name if p.search(fold(s.text))]
        if not found or any(p.search(fold(req.child_turn)) for p in found):
            return []
        return [f"{voice_config.APP_NAME}: the child did not say it"]

    def corrects(self, text: str) -> bool:
        folded = fold(text).replace("\u2019", "'")
        return any(p.search(folded) for p in self._correction)

    def says_back(self, s: Sentence, req: VoiceRequest) -> str | None:
        """The id of the cited, clear, active item this claim says back word for word, bare or
        in a recall frame. None when it is anything else."""
        cited = [r for r in req.recalled if r.item.id in s.memory_ids]
        if not cited or any(r.fuzzy or r.item.status != Status.ACTIVE for r in cited):
            return None
        if self.corrects(s.text):
            return None
        framed = self._turn_rules.frame_of(s.text, req.language.value)
        core = words(framed[1] if framed else s.text)
        for r in cited:
            if core and core in (words(r.item.claim), words(r.item.child_words)):
                return r.item.id
        return None

    def settled_in_code(self, c: _Candidate, req: VoiceRequest) -> str | None:
        """Code first: the item a candidate says back with certainty, else None."""
        if not self.code_first or c.question or c.situation or c.note:
            return None
        if c.structure or c.hard or c.needs_derivation or c.comparison:
            return None
        return self.says_back(c.sentence, req)

    def code_rule(self, c: _Candidate, req: VoiceRequest) -> tuple[str, SentenceKind] | None:
        """R1, R3, R4, R5 (voice config VERIFY_CODE_RULES): (rule, the kind it settles the
        sentence as), else None. A candidate with any code finding is never settled here."""
        lists = (self._code_rules or {}).get(req.language.value)
        if lists is None or c.structure or c.hard or c.needs_derivation or c.comparison:
            return None
        if c.situation or (c.note and not c.question):
            return None
        text = c.sentence.text
        toks = rule_words(text)
        if not toks:
            return None
        filler = lists["filler"]
        cited = [r for r in req.recalled if r.item.id in c.sentence.memory_ids]
        asks = text.rstrip().endswith("?")
        if cited and not c.question and not asks and not self.corrects(text):
            clear = all(not r.fuzzy and r.item.status == Status.ACTIVE for r in cited)
            i = 0
            while i < len(toks) and toks[i] in filler | lists["frame"]:
                i += 1
            if (
                clear
                and 0 < i < len(toks)
                and any(toks[i:] == rule_words(r.item.claim) for r in cited)
            ):
                return "R1", SentenceKind.STATEMENT
        words_ = set(toks)
        if not asks:
            no_know = words_ <= lists["not_know"] | filler and words_ & lists["negation"]
            if no_know and not c.sentence.memory_ids:
                return "R3", SentenceKind.META
            if words_ <= lists["exclaim"] | filler:
                return "R5", SentenceKind.FEELING
        if asks and words_ <= lists["ask"] | filler:
            return "R4", SentenceKind.QUESTION
        return None

    def _context_numbers(self, req: VoiceRequest) -> set[str]:
        return with_fraction_parts(set().union(*(self._num(c) for c in self._context(req))))

    def _new_names(self, s: Sentence, req: VoiceRequest) -> list[str]:
        allowed_names = {t for c in self._context(req) for t in content_tokens(c, ())}
        new_names = sorted(n for n in names(s.text) if n not in allowed_names and self._is_name(n))
        return [f"names not in context: {', '.join(new_names)}"] if new_names else []

    def voice_only(self, s: Sentence) -> bool:
        """GI talks about itself ("je", "I") in stop words and voice words only, with no
        number: no fact about the topic can be in it."""
        toks = words(s.text)
        if not set(toks) & self._self_words or self._num(s.text):
            return False
        return all(t in self._voice for t in toks)

    def rule_step(self, s: Sentence, req: VoiceRequest) -> tuple[str, set[str], set[str]] | None:
        """For a sentence with a number from nowhere in the context that uses the words of a
        clear memory item defining a rule: (that item's id, what the child's rule gives for
        the child's numbers, the sentence's new numbers). None when no rule applies. When
        several rules fit, the one whose result the sentence gives is chosen."""
        matches = self.rule_matches(s, req)
        new = matches[0][2] if matches else set()
        # the rule whose result the sentence gives, else the first rule it uses the words of
        return next((m for m in matches if new <= m[1]), matches[0] if matches else None)

    def rule_matches(self, s: Sentence, req: VoiceRequest) -> list[tuple[str, set[str], set[str]]]:
        """Every rule a sentence with a new number uses the words of (see rule_step)."""
        new = self._num(s.text) - self._context_numbers(req)
        if not new:
            return []
        used = {stem(t) for t in words(s.text) if not _DIGIT.search(t) and t not in self._known}
        used_prefixes = {t[:_PREFIX] for t in used if len(t) >= _PREFIX}
        operands = as_values(self._num(req.child_turn))
        matches: list[tuple[str, set[str], set[str]]] = []
        for r in req.recalled:
            if r.fuzzy:
                continue
            step = self._rules.step(r.item.claim)
            # a step needs the child's number; only a unit ("a dozen means twelve") counts one
            if step is None or (not operands and step.op != UNIT):
                continue
            terms = {
                stem(t)
                for t in words(r.item.claim)
                if not _DIGIT.search(t) and t not in self._known
            }
            if any(
                t in used or (len(t) >= _PREFIX and t[:_PREFIX] in used_prefixes) for t in terms
            ):
                matches.append((r.item.id, step.results(operands), new))
        return matches

    def rule_repair(self, s: Sentence, req: VoiceRequest) -> tuple[str, str, str, str] | None:
        """A sentence applying the child's rule with a wrong result, repaired: (the sentence
        with the result, the rule's item id, the wrong number, the result). Only when exactly
        one rule fits, it gives exactly one result, exactly one new number differs from it,
        that number stands once in the sentence, and the sentence adds no name or topic word.
        Then the number is replaced in place, written in digits."""
        matches = self.rule_matches(s, req)
        if len(matches) != 1:
            return None
        rule_id, results, new = matches[0]
        if len(results) != 1 or len(new) != 1 or new <= results:
            return None
        (wrong,), (result,) = new, results
        spans = [sp for sp in self._number_words.spans(s.text) if sp[2] == wrong]
        if len(spans) != 1 or self._new_names(s, req) + self._topic_words(s, req):
            return None
        start, end, _ = spans[0]
        text = f"{s.text[:start]}{result}{s.text[end:]}"
        repaired = s.model_copy(update={"text": text})
        if self._num(text) != (self._num(s.text) - {wrong}) | {result}:
            return None  # the number was also part of something else ("tous les deux")
        check = self.rule_step(repaired, req)
        if check is None or check[0] != rule_id or not check[2] <= check[1]:
            return None
        return text, rule_id, wrong, result

    def attributes_fact(self, text: str) -> bool:
        """Says the child taught it something, and has a word or number beyond GI's voice."""
        folded = fold(text).replace("’", "'")
        if not any(p.search(folded) for p in self._attribution):
            return False
        return any(_DIGIT.search(t) or not self._common(t) for t in words(text))

    def refers_to_situation(self, s: Sentence, req: VoiceRequest) -> bool:
        """Refers to the situation in the child's own question ("You're asking about a field
        cut into 8 parts"): a situation wording, and every word and number from the child's
        turn (or common). States nothing GI knows."""
        folded = fold(s.text).replace("’", "'")
        if not any(p.search(folded) for p in self._situation):
            return False
        said = {stem(t) for t in words(req.child_turn)}
        prefixes = {t[:_PREFIX] for t in said if len(t) >= _PREFIX}
        if self._num(s.text) - with_fraction_parts(self._num(req.child_turn)):
            return False
        return all(
            self._common(t) or stem(t) in said or (len(t) >= _PREFIX and t[:_PREFIX] in prefixes)
            for t in words(s.text)
            if not _DIGIT.search(t)
        )

    def unmade_comparison(self, s: Sentence, req: VoiceRequest) -> str | None:
        """The comparison words of a claim comparing two things that no one source compares:
        the child's turn or one recalled item must have a comparison word and a word of each
        side. None when the claim compares nothing or the child made the comparison."""
        joined = " ".join(words(s.text))
        match = next((m for p in self._compares if (m := p.search(joined))), None)
        if match is None:
            return None
        sides = [self._side(joined[: match.start()]), self._side(joined[match.end() :])]
        sides = [side for side in sides if side]
        if not sides:
            return None
        sources = [
            req.child_turn,
            *(t for r in req.recalled for t in (r.item.claim, r.item.child_words)),
        ]
        for src in sources:
            src_joined = " ".join(words(src))
            if not any(p.search(src_joined) for p in self._compare_made):
                continue
            have = {stem(t) for t in words(src)}
            prefixes = {t[:_PREFIX] for t in have if len(t) >= _PREFIX}
            if all(
                any(t in have or (len(t) >= _PREFIX and t[:_PREFIX] in prefixes) for t in side)
                for side in sides
            ):
                return None
        return match.group(0)

    def _side(self, text: str) -> set[str]:
        """Content words and numbers of one side of a comparison, stemmed."""
        return {stem(t) for t in words(text) if _DIGIT.search(t) or not self._common(t)}

    def _topic_words(self, s: Sentence, req: VoiceRequest) -> list[str]:
        """Meta sentences: words outside the child vocabulary must come from the context."""
        source = {stem(t) for c in self._context(req) for t in words(c)}
        prefixes = {t[:_PREFIX] for t in source if len(t) >= _PREFIX}
        new = sorted(
            {
                t
                for t in words(s.text)
                if not _DIGIT.search(t)
                and not self._common(t)
                and stem(t) not in source
                and not (len(t) >= _PREFIX and t[:_PREFIX] in prefixes)
            }
        )
        return [f"topic words not in context: {', '.join(new)}"] if new else []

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
                    "memory": [
                        {"id": m, "memory": by_id[m].item.claim}
                        for m in c.sentence.memory_ids
                        if m in by_id
                    ],
                    "needs_derivation": c.needs_derivation,
                    **({"note": QUESTION_NOTE} if c.question else {}),
                    **({"note": c.note} if c.note and not c.question else {}),
                }
                for c in candidates
            ],
        }
        system, output = (
            (COMPACT_SYSTEM, CompactOutput)
            if self._compact
            else (ENTAILMENT_SYSTEM, EntailmentOutput)
        )
        try:
            result = self._llm.call(
                Role.VERIFY,
                system=system,
                messages=[("user", json.dumps(payload, ensure_ascii=False, indent=1))],
                output=output,
                agent_id=req.agent_id,
                session_id=req.session_id,
            )
        except LLMError as e:  # refusal, bad output, outage: fail closed
            reason = f"verify model unavailable: {type(e).__name__}"
            return {c.index: _Judged(None, False, reason) for c in candidates}
        cited = {c.index: [m for m in c.sentence.memory_ids if m in by_id] for c in candidates}
        got = {}
        for v in result.value.verdicts:
            reason = getattr(v, "reason", None) or f"verify model: {v.kind}, {v.support}"
            follows = v.support.supported
            if follows and not premises_ok(v.support, v.premises, cited.get(v.index, [])):
                follows = False
                reason += " (derived, but its premises are not among the cited memory ids)"
            got[v.index] = _Judged(v.kind, follows, reason)
        missing = _Judged(None, False, "verify model gave no verdict for this sentence")
        return {c.index: got.get(c.index, missing) for c in candidates}

    # ---------------------------------------------------------------- all steps

    def check(
        self,
        draft: Draft,
        req: VoiceRequest,
        on_first_passed: Callable[[str], None] | None = None,
        settled_out: list[Settled] | None = None,
    ) -> list[SentenceCheck]:
        """on_first_passed: told the first sentence's text as soon as code alone has passed it,
        before the verify model is called on the others (early speech). settled_out: given the
        passed sentences settled in code with no verify-model call (the shadow check's cases)."""
        # the backend's own line asking for a fuzzy number again is meta, word for word
        asks = tuple(p for line in self._fuzzy_ask.lines(req) for p in split_sentences(line))
        sentences = normalize(
            draft.sentences,
            req.recalled,
            self._stopwords,
            (*self._meta, *asks),
            self._questions,
            self._not_taught,
        )
        checks: list[SentenceCheck] = []
        candidates: list[_Candidate] = []
        for i, s in enumerate(sentences):
            check = SentenceCheck(text=s.text, type=s.type, memory_ids=s.memory_ids, passed=True)
            checks.append(check)
            question = s.type == SentenceType.QUESTION and self.asserts_in_question(s, req)
            if question:
                ids = s.memory_ids or cite(s.text, req.recalled, self._stopwords)
                s = s.model_copy(update={"type": SentenceType.CLAIM, "memory_ids": ids})
                check.type, check.memory_ids = SentenceType.CLAIM, ids
            if s.type == SentenceType.CLAIM and not question and self.refers_to_situation(s, req):
                # no memory needed; the verify model checks it adds nothing to the child's words
                hard = self._new_names(s, req) + self._app_named(s, req)
                candidates.append(
                    _Candidate(i, s, [], hard, [], note=SITUATION_NOTE, situation=True)
                )
                continue
            if s.type == SentenceType.CLAIM and not question and self.voice_only(s):
                check.type, check.memory_ids = SentenceType.META, []
                check.reasons.append("GI's own voice only: no fact")
                reasons = self._lexical_other(s, req) + self._topic_words(s, req)
                self._fail(check, LEXICAL, reasons)
                continue
            if s.type == SentenceType.CLAIM:
                derived = self.rule_step(s, req)
                if derived is not None:
                    rule_id, results, new = derived
                    check.type, check.memory_ids = SentenceType.CLAIM, [rule_id]
                    repair = None if new <= results else self.rule_repair(s, req)
                    if repair is not None:
                        text, rule_id, wrong, result = repair
                        check.repaired_from, check.text = s.text, text
                        check.reasons.append(
                            f"{RULE_REPAIR}: {wrong} -> {result}, the result of the child's "
                            f"rule {rule_id}"
                        )
                        continue
                    if not new <= results:
                        gives = ", ".join(sorted(results)) or "nothing"
                        detail = (
                            f"result does not follow from the child's rule ({rule_id} gives "
                            f"{gives}): {', '.join(sorted(new - results))}"
                        )
                        self._fail(check, LEXICAL, [detail])
                        continue
                    extra = self._new_names(s, req) + self._topic_words(s, req)
                    if not extra + self._app_named(s, req):
                        check.reasons.append(
                            f"derived in code from the child's rule {rule_id}: "
                            f"{', '.join(sorted(new))}"
                        )
                        continue
                    s = s.model_copy(update={"memory_ids": [rule_id]})
                hard, needs = self._lexical_claim(s, req)
                structure = self._structure(s, req)
                compares = self.unmade_comparison(s, req)
                candidates.append(_Candidate(i, s, structure, hard, needs, question, compares))
            elif s.type == SentenceType.META:
                reasons = self._lexical_other(s, req) + self._topic_words(s, req)
                self._fail(check, LEXICAL, reasons)
            else:
                self._fail(check, LEXICAL, self._lexical_other(s, req))

        settled = {
            c.index: item for c in candidates if (item := self.settled_in_code(c, req)) is not None
        }
        ruled = {
            c.index: rule
            for c in candidates
            if c.index not in settled and (rule := self.code_rule(c, req)) is not None
        }
        pending = {c.index for c in candidates} - set(settled) - set(ruled)
        failed: set[int] = set()
        if self.skip_code_failed:
            # A hard lexical failure or an unmade comparison fails closed with no verify call:
            # typed a feeling, question or meta by the model, it would have passed. A claim that
            # only cites nothing still goes: most are feelings and meta lines the voice typed as
            # claims (3,479 of 8,710 recorded verify sentences), and the model's type keeps them.
            failed = {c.index for c in candidates if c.hard or c.comparison}
            pending -= failed
        if (
            on_first_passed is not None
            and checks
            and checks[0].passed
            and 0 not in pending | failed
        ):
            on_first_passed(checks[0].text)
        judged = self._judge([c for c in candidates if c.index in pending], req)
        for index in failed:
            judged[index] = _Judged(SentenceKind.STATEMENT, False, "failed in code")
        for index, item in settled.items():
            reason = f"{voice_config.CODE_FIRST}: says memory {item} back word for word"
            judged[index] = _Judged(SentenceKind.STATEMENT, True, reason)
        for index, (rule, kind) in ruled.items():
            judged[index] = _Judged(kind, True, f"{voice_config.CODE_RULE} {rule}")
        again = [
            dataclasses.replace(c, note=ATTRIBUTION_NOTE)
            for c in candidates
            if judged[c.index].kind == SentenceKind.META and self.attributes_fact(c.sentence.text)
        ]
        if again:
            rejudged = self._judge(again, req)
            for c in again:
                v = rejudged[c.index]
                if v.kind in (SentenceKind.STATEMENT, None):
                    judged[c.index] = v
                else:  # called meta (or anything but a statement) twice: fail closed
                    reason = f"says the child taught a fact, judged {v.kind} twice: {v.reason}"
                    judged[c.index] = _Judged(SentenceKind.STATEMENT, False, reason)
        for c in candidates:
            check, verdict = checks[c.index], judged[c.index]
            if c.situation:
                check.type, check.memory_ids = SentenceType.META, []
                check.reasons += ["refers to the situation in the child's question", verdict.reason]
                if verdict.kind is None:
                    self._fail(check, VERIFY_UNAVAILABLE, [verdict.reason])
                elif c.hard:
                    self._fail(check, LEXICAL, c.hard)
                elif verdict.kind == SentenceKind.STATEMENT and not verdict.follows:
                    added = "adds to the child's question: " + verdict.reason
                    self._fail(check, ENTAILMENT, [added])
                continue
            if verdict.kind == SentenceKind.FEELING:
                check.type, check.memory_ids = SentenceType.FEELING, []
                check.reasons.append(verdict.reason)
                self._fail(check, LEXICAL, self._lexical_other(c.sentence, req))
                continue
            if verdict.kind == SentenceKind.QUESTION:
                check.type, check.memory_ids = SentenceType.QUESTION, []
                check.reasons.append(verdict.reason)
                self._fail(check, LEXICAL, self._lexical_other(c.sentence, req))
                continue
            if verdict.kind == SentenceKind.META:
                check.type, check.memory_ids = SentenceType.META, []
                check.reasons.append(verdict.reason)
                reasons = self._lexical_other(c.sentence, req) + self._topic_words(c.sentence, req)
                self._fail(check, LEXICAL, reasons)
                continue
            if c.structure:
                self._fail(check, STRUCTURE, c.structure)
            elif verdict.kind is None:
                self._fail(check, VERIFY_UNAVAILABLE, [verdict.reason])
            elif c.hard:
                self._fail(check, LEXICAL, c.hard)
            elif c.comparison:
                detail = f"inference: a comparison the child never made ({c.comparison})"
                self._fail(check, ENTAILMENT, [detail])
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
        if settled_out is not None:
            by_index = {c.index: c for c in candidates}
            asked = {c.index for c in again}  # the verify model decided these after all
            for index in sorted(set(settled) - asked):
                if checks[index].passed:
                    c = by_index[index]
                    by = voice_config.CODE_FIRST
                    settled_out.append(Settled(c.sentence, by, SentenceKind.STATEMENT))
            for index, (rule, kind) in ruled.items():
                if checks[index].passed and index not in asked:
                    c = by_index[index]
                    by = f"{voice_config.CODE_RULE} {rule}"
                    settled_out.append(Settled(c.sentence, by, kind, c.question))
        return checks

    def shadow(self, cases: list[Settled], req: VoiceRequest) -> list[ShadowResult]:
        """The verify model on sentences already settled in code, asked as it would have been
        (same payload), for the team's report. Changes nothing the child heard."""
        candidates = [
            _Candidate(i, c.sentence, [], [], [], question=c.question) for i, c in enumerate(cases)
        ]
        judged = self._judge(candidates, req) if self._llm is not None else {}
        out = []
        for i, c in enumerate(cases):
            v = judged.get(i, _Judged(None, False, "no verify model"))
            out.append(
                ShadowResult(
                    text=c.sentence.text,
                    by=c.by,
                    code_kind=c.kind.value,
                    model_kind=v.kind.value if v.kind is not None else None,
                    follows=v.follows,
                    reason=v.reason,
                    memory_ids=list(c.sentence.memory_ids),
                )
            )
        return out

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
