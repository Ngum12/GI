"""Teaching extraction constants."""

from __future__ import annotations

# Conversation turns shown to the extraction model.
CONTEXT_TURNS = 6

# Safety net under the model's own unsafe flag: anything shaped like a phone number
# (7+ digits, spaces or dashes allowed between them) is personal data.
PHONE_PATTERN = r"(?:\d[\s\-.]?){7,}"

# A claim word counts as coming from the child when it shares at least this many leading
# letters with a word in the sources (handles "coupes" -> "coupée", "grows" -> "growing").
SHARED_PREFIX_LEN = 4

# The speaker name of the child's turns in recent_turns. A claim may take numbers from the
# child's own earlier turns (a comparison's referent), never from the GI's turns.
CHILD_SPEAKER = "child"
