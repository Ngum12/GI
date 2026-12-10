---
name: teaching-extraction
description: Use when building or changing how a child's spoken or typed teaching (later also board actions) becomes GI memory items, and how the system judges those items against content packs.
---

# Teaching extraction

Two steps, two prompts, two outputs. Never merge them.

## Step 1: extract (GI side, gi_engine/extraction/)
Input: the child's utterance, the last 6 turns, the GI's last question, session language (en or fr), the GI's currently recalled items (ids and claims) so corrections and links can point at them, and the items the GI failed to recall this session that share words with the utterance (possible re-teach targets; word overlap only selects them).
Do NOT include anything from content packs. Extraction must not know the right answer.

Output JSON:
{
  "teaching": bool,
  "claims": [
    {
      "claim": "simple sentence in the GI's voice",
      "child_words": "the exact span the claim came from",
      "kind": "fact | rule | procedure | example",
      "has_reason": bool,
      "has_example": bool,
      "links": [{"to_claim_index": int | null, "to_memory_id": str | null, "kind": "because | example_of | related | contrasts"}],
      "correction_of_memory_id": str | null,
      "reteach_of_memory_id": str | null,
      "child_certainty": "sure | unsure"
    }
  ],
  "needs_clarification": str | null,
  "unsafe": str | null
}

Rules
1. Keep the child's meaning exactly, mistakes included. Never fix, complete or upgrade it.
2. Add nothing the child did not say. No textbook wording, no extra facts.
3. Rewrite as short sentences a 7 year old would understand, in the session language.
4. A reason ("because...") becomes its own claim plus a because-link. An example becomes an example-claim plus an example_of-link.
5. Vague teaching ("it needs the thing") gives no claim. Set needs_clarification to a short question the GI can ask ("What thing does it need?").
6. Chit-chat gives teaching=false. Insults, personal data (addresses, phone numbers, full names of others) or anything unsafe sets unsafe with a reason and creates no claim.
7. Code switching is normal. A child may mix English and French in one sentence. Store the claim in the session language.
8. Correction, re-teach or new is decided from meaning, never from shared words. correction_of_memory_id: the claim replaces a listed item; an opposite is a correction even with identical words ("1/2 is bigger than 1/4" vs "1/4 is bigger than 1/2"; "plants do not need light" vs "plants need light"; same in French with "ne ... pas"). reteach_of_memory_id: the same meaning as a listed item (same comparison direction, same polarity, same numbers). Never both on one claim.
9. A comparison that goes on from an earlier one ("even bigger", "encore plus grand") names what it is compared with, from the child's own earlier words in the shown turns ("1/8 est encore plus grand que 1/4."). Keep the child's direction and words; if the earlier words do not say what is compared, keep the claim as said.

Code-level checks after the model (they remove, never rewrite): a claim with a number the child did not say (this turn or the child's own shown turns) is dropped; references to unknown memory ids or claims are cut; a claim with both correction and re-teach is treated as new; anything shaped like a phone number makes the turn unsafe before any model call, and unsafe utterances are withheld from the event log.

Teaching quality for the memory engine: shallow if no reason, no example and no link; adequate if one; elaborated if two or more. A because-link is the reason and an example_of-link is the example: each counts once, not again as a link.

## Step 2: judge (system side, gi_engine/truth/judge.py)
Input: step 1 claims and the active content pack (concepts, misconceptions).
Output per claim: {"concept_ids": [...], "verdict": "correct | misconception | incorrect_other | unrelated", "misconception_id": str | null, "confidence": 0..1}
Stored as TruthAnnotation linked to the memory item. Never shown to the GI and never placed in GI prompts. Used by assessment, parent and teacher views, research.

## Child language realities
Fillers (um, like, euh), run-on sentences, pronoun ambiguity ("it"), English-French mixing, local English and French varieties, and speech recognition errors ("photo since this" for "photosynthesis"). Tests must cover these. Gold examples: examples.md.

## Tests (tests/extraction/), with recorded LLM fixtures
- Every wrong-teaching example produces a stored wrong claim, and the judge marks the misconception.
- No invention: content words in claims must appear in child_words or the GI's recalled items, apart from simple rewording (lexical overlap rule plus the gold set).
- Vague input produces needs_clarification, never a claim.
- Corrections point to the right memory id.
- Reversed comparisons and negations (English and French) after a failed recall become corrections, never re-teaches; same-meaning repeats become re-teaches.
- Unsafe input produces no claim.
- Claim precision and recall against gold examples are reported by sim-eval.
