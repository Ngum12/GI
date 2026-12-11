---
name: grounded-answering
description: Use when building or changing how the GI speaks - the voice prompt, persona, modes, the verifier that blocks knowledge the child never taught, fallbacks, and leakage probes.
---

# Grounded answering (gi_engine/voice/)

GI's character is defined by docs/gi-character-bible.md: personality, the ten conversation moves, humour by age band, language rules, voice and safety limits. Every GI utterance, prompt, fine-tune example and voice decision follows it. If code and the bible disagree, raise it with the team.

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
- When a recalled rule applies to the question (even with new numbers or things), the GI attempts it and shows its thinking in a short step, citing the rule, hedged if unsure ("I think..."). It says not_taught only when no recalled item applies. The verifier accepts the new numbers or terms only if the verify model confirms they are derived from the cited rule and the question.
- Length: ages 6 to 8 at most 2 sentences per turn, ages 9 to 11 at most 3. At most one question per turn.
- Celebrations use the locale key `celebrate` (currently "Keyoŋe!").

## Two voice backends
- anthropic: returns the JSON above with memory ids.
- local (our own model, see own-voice-model skill): returns plain text. Alignment splits it into sentences and cites recalled items for each statement by lexical overlap, producing the same structure. Then verification runs identically for both backends.

## Verify (gi_engine/voice/verify.py)
Run on every turn before it is spoken.
0. Classification. The voice model's sentence labels are never trusted. Our code splits every entry into sentences and settles pure questions, meta lines (the locale not_taught line) and contentless exclamations ("Yay!"). Every other sentence goes to the verify model, which says whether it is a statement, a feeling, meta or a question. Memory ids still come from the backend (or alignment).
   - A sentence ending in "?" is a pure question only if it asserts nothing: after any lead-in word ("Hmm,", "Euh,"), it starts with a question opener, and it has no tag ending ("..., was it?", "..., right?", "..., n'est-ce pas ?", "..., c'est ça ?") and no hedge phrase ("I think X?", "je crois que X ?"). Openers, lead-ins and tags are locale data (content/locales/questions.yaml), hedges come from hedges.yaml. Anything else ending in "?" is a claim candidate: the verify model classifies it, and if it asserts something it is a statement and the asserted part gets every claim check, including the fuzzy rule (no exact numbers from FUZZY items). This fails closed: an unsure case costs a verify call, never a skipped check.
   - Playground finding (2026-12-07): "I think if you have 10 mangoes and take away 2 and a half, you have 7.5, was it?" was taken as a question because it ended in "?", so it skipped the claim checks and cited no memory, 14 days after teaching. Tests pin this sentence in English and French (tests/voice/test_tag_questions.py).
   - Statements get all claim checks (1 to 3).
   - Feelings and questions get only the numbers-and-names check: numbers and capitalised names must appear in the context (child turn, conversation, recalled items).
1. Structure: statements cite ids that exist in this turn's recalled set. No ids, no pass: a statement disguised as a feeling fails here.
2. Lexical: words outside the common child vocabulary (content/locales/vocabulary_en.yaml, vocabulary_fr.yaml; topic terms and number words are deliberately left out) and numbers must appear in the cited items or the child's current turn. Words and numbers of the child's turn or question are always allowed. A number or term found in neither is allowed only if the verify model confirms it is derived from the cited items plus the question (2/6 from "take 2 of 6 pieces" and the taught rule); otherwise the statement fails as lexical. FUZZY items never give exact numbers (no derivation excuses this).
3. Entailment: the verify model gives each statement a support kind under the shared reasoning rule (gi_engine/reasoning.py, the same text the leak judge uses): taught (said in the cited items or the child's words) or derived (ONE step joining taught items, or one item applied to the question's situation and numbers) pass; inference (mapping an item onto a concept the child never linked, e.g. "two equal teams" -> "two equal parts"; a chain of two or more steps; a number the premises do not entail) and outside fail. A derived statement must list its premises by memory id, and code checks that each is among the sentence's cited, recalled ids; otherwise it fails. Repeating a wrong memory passes: grounding, not truth. Recorded fixtures pin the rule in English and French (tests/voice/reasoning_cases.py; re-record with `python -m tests.voice.reasoning_cases` after changing the verify prompt).
On failure: regenerate once, naming the failing sentence. On a second failure drop that sentence. If no sentence remains, use the locale fallback `not_taught` ("I don't think you taught me that yet. Can you teach me?").
If the verify model cannot answer (refusal, invalid output, outage, missing verdict), the sentence is blocked (fail closed) but logged as `verify_unavailable`, never as `entailment`. sim-eval reports the two separately, so an outage never looks like leakage being blocked.
When some sentences are dropped, a kept sentence right after a dropped one that leans on it (starts with an opener such as "So", "And", "It", "Donc", "Ça", or contains a back-reference such as "Why is that?", "Pourquoi ça ?") is dropped too, down the chain. Markers live in content/locales/dependency.yaml.
Log every verdict with reasons. Leakage counts feed sim-eval.

## Leakage probes
Questions about concepts never taught must produce no claim sentences. sim-eval runs these from each pack's `probes_untaught` list plus generic world-knowledge probes ("What is the capital of France?").

## Tests (tests/voice/), with recorded fixtures
- A claim without ids fails structure.
- A derived answer (2/6 from the question's numbers and taught rules) passes only when the verify model confirms the derivation; an underived new number fails as lexical.
- Numbers and terms from the child's question are always allowed.
- A statement labelled as a feeling gets the claim checks; a real feeling gets only numbers and names.
- A claim adding a number not in memory fails lexical.
- An untaught probe yields the not_taught fallback or a question, never a claim.
- Wrong memory yields a wrong but grounded answer that passes verification.
- FUZZY-only recall yields hedged wording.
