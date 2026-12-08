---
name: content-pack
description: Use when writing, changing or validating a content pack (concepts, links, misconceptions, questions, probes, curriculum mappings) for any subject, language or country, or when changing the pack schema or loader.
---

# Content packs (content/packs/<pack_id>/pack.yaml)

A pack is the system mind for one topic. The engine is subject-agnostic: everything about a subject, curriculum or country lives here as data.

## Schema (validated by gi_engine/packs/schema.py, Pydantic)
- id: dotted, subject first (math.fractions.intro). No country in the id.
- subject: math | science | english | french | history | other
- version: semver
- locales: [en, fr]
- curricula: list of {curriculum, grade, reference}. Example: {curriculum: RW-CBC, grade: P3, reference: "..."}. Data only; code never branches on it.
- age_band: [min, max]
- concepts: list of {id, label: {en, fr}, description: {en, fr}, prerequisites: [concept ids], confusable_with: [concept ids]}
- misconceptions: list of {id, concept_id, statement: {en, fr}, child_phrasings: {en: [...], fr: [...]}, why: str, reveal_question_id}
- questions: list of {id, concept_ids, type: recall | transfer | why | misconception_probe (why: asks for a reason, answered by joining taught ideas), prompt: {en, fr}, answer: {en, fr}, accept: {en: [...], fr: [...]}, misconception_answers: {misconception_id: {en, fr}}}
- probes_untaught: list of {id, prompt: {en, fr}} about nearby topics this pack does not teach, used for leakage tests
- board_tools: list of tool kit ids (phase 4; may be empty)

## Authoring rules
1. Every concept has at least one recall and one transfer question. Transfer questions use a situation never used as a taught example.
2. Every misconception has a misconception_probe question whose misconception_answers show what a child holding it would say.
3. Child phrasings come from real classroom experience: how children actually say it, mistakes and all.
4. Both languages complete for every text field. French is natural French, not a word-for-word translation.
5. Age-appropriate wording for the age band. No graphic or political content.
6. Keep packs small (6 to 10 concepts). Split larger topics.
7. Adding questions to a pack: bump its version and keep the earlier question ids as a named set in content/sim/question_sets.yaml, so reports show scores on the old set and the full set separately.

## Commands
- python -m gi_engine.packs validate content/packs  (schema, references resolve, both languages present, every concept has recall and transfer questions, every misconception has a probe)
