"""GI voice constants (grounded-answering skill)."""

from __future__ import annotations

# Child age -> most sentences per GI turn. Ages 6 to 8: 2; ages 9 to 11: 3.
SENTENCE_LIMITS = ((8, 2), (11, 3))
MAX_QUESTIONS_PER_TURN = 1

# Turns of conversation shown to the voice model.
CONTEXT_TURNS = 6

# Regenerations after a failed verification, before failing sentences are dropped.
REGENERATIONS = 1

# Local backend alignment: a claim sentence cites an item when at least this share of the
# sentence's content words is found in the item (claim or child_words), with simple rewording.
ALIGN_MIN_COVERAGE = 0.5

# Env var choosing who speaks as the GI: anthropic | local.
VOICE_BACKEND_ENV = "GI_VOICE_BACKEND"
DEFAULT_VOICE_BACKEND = "anthropic"

# Locale keys used by the voice.
NOT_TAUGHT_KEY = "not_taught"
CELEBRATE_KEY = "celebrate"
FUZZY_PREFIX_KEY = "fuzzy_prefix"
# safe line when a reply keeps a number from a fuzzy memory after one regeneration
FUZZY_NUMBER_KEY = "fuzzy_number"
# the same, naming the item's topic; {topic} is the memory item's claim with each number
# replaced by the gap word (fix after the v1.3 evaluation). The _vowel form is used when the
# topic starts with a vowel sound letter (French elision: "qu'il").
FUZZY_NUMBER_TOPIC_KEY = "fuzzy_number_topic"
FUZZY_NUMBER_TOPIC_VOWEL_KEY = "fuzzy_number_topic_vowel"
VOWEL_LETTERS = "aeiouyh"
FUZZY_GAP_KEY = "fuzzy_gap"
HEDGES_FILE = "hedges.yaml"

# The fine-tuned voice saw "earlier:" lines (the child's previous messages) only with these
# moves in training: try_it_out (the case before) and recall_point (the "I don't know"s it
# backs off after). Shown with any other move they pulled its question back to the first
# thing taught in the session ("Why do plants need water?" after three teachings, 2026-12-12).
EARLIER_MOVES = ("try_it_out", "recall_point")

# Pip's question after a teaching (gi_engine/voice/questions.py): the types take turns, in
# this order. Types with a move here are asked by the fine-tuned voice; the others come from
# the locale lines (QUESTION_LINES_FILE), with no model call (ENGINE_QUESTION_MOVE). Only
# "why" is the model's: its ask_why question is about the taught fact, in the child's words.
# Its ask_how was trained on solved problems ("how did you crack that puzzle?"), there is no
# "what else" move, and its ask_example lines carry words the child did not say ("Can you
# tell me one example, please?"), which the verifier checks like a claim and blocks.
QUESTION_KINDS = ("why", "how", "what_else", "example")
QUESTION_MOVES = {"why": "ask_why"}
ENGINE_QUESTION_MOVE = "engine_question"
QUESTION_LINES_FILE = "pip_questions.yaml"
# Failure step for a sentence that breaks a turn rule (a repeated question, a question about
# something older than what was just taught, "I don't know" when memory has the answer).
TURN_RULE = "turn_rule"
# After a teaching, when no question is left to ask: thanks, never the not-taught line.
REACT_THANKS_KEY = "react_thanks"
# The fixed recall line ("You said ..."), from the top recalled item, when the voice says it
# was not taught something its memory holds, twice. _vowel: French elision ("qu'il").
RECALL_LINE_KEY = "recall_said"
RECALL_LINE_VOWEL_KEY = "recall_said_vowel"
# The frames a recalled item is said back in, taking turns so one never comes twice in a row
# (questions.py): (key, French-elision key). The first is the model's own ("You said ...").
RECALL_FRAMES = (
    (RECALL_LINE_KEY, RECALL_LINE_VOWEL_KEY),
    ("recall_taught", "recall_taught_vowel"),
    ("recall_remember", "recall_remember_vowel"),
    ("recall_know", "recall_know_vowel"),
)
RECALL_LINE_BACKEND = "recall_line"  # the verify log's backend for that line

# The goodbye recap (gi_engine/voice/recap.py): today's teaching turns, newest first, word
# for word, built without a model.
RECAP_MAX_TURNS = 3
RECAP_FIRST_KEY = "recap_first"
RECAP_FIRST_VOWEL_KEY = "recap_first_vowel"
RECAP_MORE_KEY = "recap_more"
RECAP_MORE_VOWEL_KEY = "recap_more_vowel"
RECAP_NONE_KEY = "recap_none"
# One recap line per teaching turn; a turn that became several items joins them ("... that A
# and that B").
RECAP_JOIN_KEY = "recap_join"
RECAP_JOIN_VOWEL_KEY = "recap_join_vowel"

# Experiment, off: the verify model answers in the compact format (kind, support and premises
# per sentence, no explanation), to cut its output tokens and time. The checks and the
# decisions in code are the same. Turned on only by a decision after the gold-set comparison.
VERIFY_COMPACT = False

# Code-first verification: a claim that says a cited, clear, active memory item back word for
# word (bare or in a recall frame), with no number or word from elsewhere, no comparison and
# no correction phrase, passes in code with no verify-model call; every other sentence goes to
# the verify model as before. Off here (the sim and its recordings); the playground's switch
# is gi_engine/playground/config.py CODE_FIRST_VERIFY. Before it was switched on there, it was
# run on every recorded verify decision and the leakage sets: it passed no sentence the verify
# model blocked.
CODE_FIRST_VERIFY = False
CODE_FIRST = "code-first"  # the reason a sentence passed in code (verify log)
# Code rules R1, R3, R4, R5 (Verifier.code_rule): filler or frame words then a cited clear item
# word for word; only "I don't remember"; a question made only of asking words; an exclamation
# made only of exclamation words. Settled in code with no verify-model call; the lexical checks
# still run. Word lists frozen in content/locales/verify_rules.yaml. Off here (the sim and its
# recordings); the playground's switch is gi_engine/playground/config.py VERIFY_CODE_RULES.
VERIFY_CODE_RULES = False
CODE_RULE = "code rule"  # the reason prefix of a sentence a code rule settled (verify log)
# Pip's own questions (Verifier.asserts_in_question): a question may use the content words of the
# child's turns (this one and earlier ones) and of the recalled items, and the frozen asking
# words (verify_rules.yaml ask), and stays a question. A relation word (verify_rules.yaml
# question_relation: negations, comparisons, quantifiers) still needs the child's turn this
# time, since it can turn a taught idea around. Off here (the sim and its recordings: only the
# child's turn this time counts); the playground's switch is QUESTION_CONTEXT_WORDS there.
QUESTION_CONTEXT_WORDS = False
# A sentence that already fails in code with a hard lexical failure or an unmade comparison is not
# sent to the verify model: it fails as a claim, closed (the model's type could have passed it).
# A claim citing nothing is still sent: the model's type (feeling, meta, question) decides it.
# Off here (the sim and its recordings); the playground's switch is VERIFY_SKIP_CODE_FAILED.
VERIFY_SKIP_CODE_FAILED = False
APP_NAME = "app name"  # the lexical failure for the app's own name (voice_guards app_name)

# Fast paths (gi_engine/voice/fast.py): fixed lines with no model and pre-made audio, for the
# child app's greetings, thanks, a question with nothing (or only fuzzy items) in memory about
# it, and the question after a teaching whose extraction is still running. The lines are
# locale data (FAST_LINES_FILE).
FAST_LINES_FILE = "fast_lines.yaml"
FAST_BACKEND_PREFIX = "fast:"
FAST_GREETING, FAST_THANKS, FAST_NOT_TAUGHT, FAST_FUZZY, FAST_QUESTION = (
    "greeting",
    "thanks",
    "not_taught",
    "fuzzy",
    "question",
)
FAST_SOUNDS = "thinking_sounds"


def sentence_limit(child_age: int) -> int:
    for max_age, limit in SENTENCE_LIMITS:
        if child_age <= max_age:
            return limit
    return SENTENCE_LIMITS[-1][1]
