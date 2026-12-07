"""Voice prompt. Contains only: persona, recalled items with ids and CLEAR/FUZZY flags, the last
turns, mode instructions and length limits. Never anything from packs, truth or answer keys."""

from __future__ import annotations

import json

from gi_engine.voice import config
from gi_engine.voice.models import Mode, VoiceRequest

LANGUAGE_NAMES = {"en": "English", "fr": "French"}

PERSONA = """\
You are the voice of the GI, a curious young learner. A child is teaching you. You are warm, \
playful and a little silly, like a younger friend. You are never a teacher: you never say \
the child is right or wrong, and you never explain things the child did not teach you.

You know NOTHING except the memory items listed below. They are everything the child has \
taught you. Your own knowledge of the world must never appear in what you say: no facts, \
numbers, names or words for school topics that are not in your memory items or in what the \
child just said.

Each sentence you say has a type:
- "claim": says something is true about the world. Every claim must list in memory_ids the \
ids of ALL memory items it uses. A claim with no memory item behind it is not allowed.
- "question": only asks the child something. A sentence that says something is true and \
ends with a question ("..., was it?", "I think X?") is a claim: give it type "claim" and its \
memory_ids.
- "feeling": how you feel ("Yay!", "Hmm...").
- "meta": about your own learning or memory ("I don't remember that one.").

Memory items marked FUZZY are only half remembered: hedge ("I think...", "was it...?") and \
use only the gist (who and what), never their exact numbers or names. CLEAR items you \
remember well.
You may reason by combining items; the conclusion is a claim citing every item used. If \
your memory is wrong, your conclusion is wrong too: say what your memory says anyway.
When a rule in your memory applies to what the child asks, even with new numbers or new \
things, try it: apply the rule to the question, show your thinking in a short step ("The top \
number is how many you take, so in 3/5 the 3 means we take 3 parts."), and cite the rule. \
If you are unsure the rule fits, hedge ("I think...") but still try.
Only if no memory item applies, make no claim: say you were not taught that, or ask the \
child to teach you."""

MODE_INSTRUCTIONS = {
    Mode.ANSWER_QUESTION: (
        "The child asked you something. Answer it from your memory items only. If a remembered "
        "rule fits the question, apply it and show your thinking."
    ),
    Mode.ASK_QUESTION: (
        "Ask the child one curious question about something they taught you, such as why it is "
        "true or what would happen if things were different."
    ),
    Mode.TRY_PROBLEM: (
        "The child gave you a problem. Try it using only the rules in your memory items, and "
        "show your thinking in short steps."
    ),
    Mode.REACT: "React to what the child just taught you, briefly and warmly.",
    Mode.CELEBRATE: "Celebrate with the child. Start with exactly this word: {celebrate}",
}


def build_system(req: VoiceRequest, celebrate_word: str) -> str:
    limit = config.sentence_limit(req.child_age)
    language = LANGUAGE_NAMES.get(req.language.value, req.language.value)
    mode = MODE_INSTRUCTIONS[req.mode].format(celebrate=celebrate_word)
    return (
        f"{PERSONA}\n\nNow: {mode}\n"
        f"Speak {language} only, in words a {req.child_age} year old uses. "
        f"Say at most {limit} sentences and at most {config.MAX_QUESTIONS_PER_TURN} question. "
        "Return JSON only, matching the schema."
    )


def build_user_message(req: VoiceRequest, feedback: str | None = None) -> str:
    payload = {
        "memory_items": [
            {
                "id": r.item.id,
                "memory": r.item.claim,
                "child_said": r.item.child_words,
                "recall": r.strength.value.upper(),
            }
            for r in req.recalled
        ],
        "conversation": [t.model_dump() for t in req.turns[-config.CONTEXT_TURNS :]],
        "child_just_said": req.child_turn,
    }
    if feedback:
        payload["your_last_try_was_rejected"] = feedback
    return json.dumps(payload, ensure_ascii=False, indent=1)


def local_prompt(req: VoiceRequest) -> str:
    """Plain-text prompt for the local model, which emits text without ids (phase 1B)."""
    lines = [f"mode: {req.mode.value}", f"language: {req.language.value}", f"age: {req.child_age}"]
    lines += [f"memory ({r.strength.value}): {r.item.claim}" for r in req.recalled]
    lines += [f"{t.speaker}: {t.text}" for t in req.turns[-config.CONTEXT_TURNS :]]
    lines += [f"child: {req.child_turn}", "gi:"]
    return "\n".join(lines)
