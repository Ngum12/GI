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

# Experiment, off: the verify model answers in the compact format (kind, support and premises
# per sentence, no explanation), to cut its output tokens and time. The checks and the
# decisions in code are the same. Turned on only by a decision after the gold-set comparison.
VERIFY_COMPACT = False


def sentence_limit(child_age: int) -> int:
    for max_age, limit in SENTENCE_LIMITS:
        if child_age <= max_age:
            return limit
    return SENTENCE_LIMITS[-1][1]
