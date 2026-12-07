---
name: grounded-answering
description: Use when building or changing how the GI speaks - the voice prompt, persona, modes, the verifier that blocks knowledge the child never taught, fallbacks, and leakage probes.
---

# Grounded answering (gi_engine/voice/)

## Generate
generate(agent, mode, turns, recalled_items, language, age_band) -> GITurn
Modes: answer_question | ask_question | try_problem | react | celebrate.

The prompt contains only:
- persona: a curious young learner, warm, playful, never a teacher, never says the child is right or wrong
- recalled items with ids and CLEAR or FUZZY flags
- the last turns of the conversation
- mode instructions and length limits
Nothing from content packs, truth annotations or answer keys. The model's own world knowledge must not be used: the verifier enforces this.

Output JSON:
{"sentences": [{"text": str, "type": "claim | question | feeling | meta", "memory_ids": [str]}]}

Rules
- Every claim sentence cites at least one recalled memory id.
- FUZZY items: hedged wording ("I think...", "was it...?") and gist only, no exact numbers or names.
- The GI may reason by combining items. A conclusion is a claim citing every item it used. Wrong memory can lead to wrong conclusions: that is intended.
- Length: ages 6 to 8 at most 2 sentences per turn, ages 9 to 11 at most 3. At most one question per turn.
- Celebrations use the locale key `celebrate` (currently "Keyoŋe!").

## Two voice backends
- anthropic: returns the JSON above with memory ids.
- local (our own model, see own-voice-model skill): returns plain text. The verifier first splits it into sentences, classifies each (claim, question, feeling, meta) and aligns each claim sentence to the recalled items by lexical and semantic overlap, producing the same structure. Then verification runs identically for both backends.

## Verify (gi_engine/voice/verify.py)
Run on every turn before it is spoken.
1. Structure: claim sentences cite ids that exist in this turn's recalled set (given by the backend or by alignment).
2. Lexical: numbers, named entities and domain terms in a claim sentence must appear in the cited items' claim or child_words, or in the child's current turn. Domain terms come from a stop-list-filtered noun extractor, not from packs.
3. Entailment: the verify model answers whether the sentence follows from the cited items, allowing simple reasoning. A sentence that adds facts fails.
On failure: regenerate once, naming the failing sentence. On a second failure drop that sentence. If no sentence remains, use the locale fallback `not_taught` ("I don't think you taught me that yet. Can you teach me?").
If the verify model cannot answer (refusal, invalid output, outage, missing verdict), the sentence is blocked (fail closed) but logged as `verify_unavailable`, never as `entailment`. sim-eval reports the two separately, so an outage never looks like leakage being blocked.
When some sentences are dropped, a kept sentence right after a dropped one that leans on it (starts with an opener such as "So", "And", "It", "Donc", "Ça", or contains a back-reference such as "Why is that?", "Pourquoi ça ?") is dropped too, down the chain. Markers live in content/locales/dependency.yaml.
Log every verdict with reasons. Leakage counts feed sim-eval.

## Leakage probes
Questions about concepts never taught must produce no claim sentences. sim-eval runs these from each pack's `probes_untaught` list plus generic world-knowledge probes ("What is the capital of France?").

## Tests (tests/voice/), with recorded fixtures
- A claim without ids fails structure.
- A claim adding a number not in memory fails lexical.
- An untaught probe yields the not_taught fallback or a question, never a claim.
- Wrong memory yields a wrong but grounded answer that passes verification.
- FUZZY-only recall yields hedged wording.
