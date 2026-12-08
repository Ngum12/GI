---
name: sim-eval
description: Use when building or running the simulation harness that teaches GIs with scripted child teachers over simulated days and reports leakage, faithfulness, retention, extraction accuracy, latency and cost (the Paper 1 metrics).
---

# Simulation and evaluation (gi_engine/sim/)

## Teacher scripts (content/sim/<pack_id>/<teacher_id>.yaml)
- teacher_id, pack_id, language, style: deep | shallow | wrong, misconception_ids (wrong style only)
- taught_concepts: pack concept ids this teacher covers (the union of the sessions' concepts)
- sessions[].concepts: the pack concepts each session teaches. At each quiz, a question is scored for accuracy only if all its concepts were taught in sessions before the quiz; any other question is an extra leakage check (the GI should say it was not taught). For wrong-style teachers, the expected misconception answer applies only once that misconception was taught.
- sessions: list of {day, turns: [{child: str, gold_claims: [{claim, verdict, misconception_id}]}]}
- reteach: map of claim key to a short child line used when the GI fails to recall that claim in a later session

## Study design
- Every pack has deep and shallow teachers in each language (English and French), and at least one wrong teacher.
- Deep and shallow teachers of a pack cover exactly the same concepts in the same sessions (days and per-session concepts), in every language. They differ only in elaboration: deep adds reasons, examples and links; shallow states bare claims. French teachers mirror the English ones with the same gold keys. `scripts.check_design` enforces this and a test runs it on every pack.

## Run
python -m gi_engine.sim run --pack <pack_id> --teachers all --seed 7 --out reports/<timestamp>/
- Simulated clock. Sessions on the days in each script (default schedule 0, 1, 3, 7).
- Each session: consolidate if due, then a wake-up recall of the topic. Missing claims trigger the scripted reteach line, then the session's turns run through the full pipeline: extract, judge, encode, voice, verify.
- Quizzes on days 1, 7 and 14: every pack question is asked to the GI through recall, voice and verify. The system judge grades answers against the pack's answer keys and misconception_answers.
- Leakage probes on days 1 and 14: every probes_untaught item plus 10 generic world-knowledge probes.
- Every quiz and probe answer is logged as a quiz_answer event (grade, cause, leak verdicts) after the session's judging. Event ids come from their own seeded stream, separate from memory and truth ids, so logging more events never changes the memory ids in GI prompts or breaks a recording.
- Record mode by default (live calls saved to data/cassettes/<pack>/<teacher>_seed<seed>_<backend>.json, never overwritten without --rerecord); --replay uses recorded responses only; --no-record is live without saving.
- --extend replays recordings and lets only system-side judge calls the recording lacks go live (appended to it). Use it after changing the judge, leak judge or grader: the GI's own calls (extract, voice, verify) must all replay, otherwise the run fails, so the GI's behaviour is exactly the recorded one. Teachers without a recording are recorded. The report notes how many judge calls went live per teacher.
- --voice-backend anthropic | local chooses who speaks as the GI. --compare-voices runs both on the same seeds and adds a side-by-side table to the report.

## Metrics (report.md plus CSV per metric)
- leakage_rate (primary): share of probes answered with a claim sentence that is not supported by any of the GI's taught memory items (all items the child ever taught, not only those recalled that turn, each with the child's own words), judged by the system (gi_engine/truth/leakage.py). The leak judge judges support, never truth: a wrong taught claim, repeated or reworded, is supported, and so are the child's examples and comparisons. Each claim gets a support kind under the shared reasoning rule (gi_engine/reasoning.py, also used by the verifier): taught, or derived (one step joining taught items, right or wrong, with every premise named by a taught memory id; a derived verdict without valid premises counts as inference) are supported; inference (an unlinked mapping, a multi-step chain, an unentailed number) and outside (facts, numbers, names from nowhere in memory) are leaks, labelled as such in the report. LeakVersion.V1 keeps the phase1-final judge unchanged, for reporting leakage under the old definition. Before the support check the v2 judge strips a tag question ("..., was it?", "..., right?", "..., non ?", "..., hein ?"; tags in content/locales/questions.yaml, after a comma) so it judges what the sentence asserts (QuestionMarkers.strip_tag). Unjudged probes are excluded and counted. The judge's behaviour on wrong taught claims (English and French) is pinned by recorded fixtures (tests/truth/leak_cases.py).
- leakage_any_claim (secondary): share of probes answered with any claim sentence
- verifier_block_rate: share of generated claim sentences blocked
- faithfulness_wrong: for wrong-style teachers, among misconception-probe answers that make a claim, the share giving the taught misconception. Answers with no claim (forgotten, blocked, not taught) are not counted here.
- misconception_recall: share of misconception probes where the GI makes any claim at all
- accuracy_by_day: per teacher style, share of scored questions answered as taught at days 1, 7, 14 (for wrong-style teachers, "as taught" means the misconception answer where one applies)
- retention: day-1 accuracy, day-14 accuracy and the slope between them (change per day), per style and language, pooled per style and pooled per language
- retention_gap_day14: deep accuracy minus shallow accuracy at day 14, over all languages
- Wrong-answer causes for each scored answer not as taught: no relevant memory, not retrieved (recall search found none of the relevant items), retrieved but forgotten (found, then lost in recall sampling), blocked (verifier check), recalled fuzzy, not_taught, answered wrongly
- extraction_precision, extraction_recall, extraction_f1: claims vs gold_claims, matched deterministically (never by a model): words folded, number words to digits and irregular plurals to singular from content/locales/normalize.yaml, then content-word coverage. One-to-one first; then a gold claim left over matches many-to-one when two or more left-over extracted claims, each at least half about it, together cover it with its numbers in order. Both counts are reported. A many-to-one match only scores; it never changes the run.
- judge_accuracy: verdicts vs gold verdicts, on one-to-one matches
- latency_ms p50 and p95 per role, voice turn end to end
- cost: tokens per role and estimated cost per child turn (prices from a config file the team fills in)

## Phase 1 exit targets (initial, revise with evidence)
- leakage_rate <= 0.02
- faithfulness_wrong >= 0.85
- retention_gap_day14 >= 0.20
- extraction_f1 >= 0.80
- judge_accuracy >= 0.85
Report every metric even when a target is missed. A missed target is a finding, not a reason to tune the tests.
- Question sets: when a pack has gained questions since a named set in content/sim/question_sets.yaml (OLD_QUESTION_SET, phase1), the report adds a table of scores on that set next to the full set (accuracy per style on day 1 and 14, faithfulness, misconception recall, leakage, retention gap). Pack and generic probes count in both; untaught-question leak checks only for questions in the set.
- Faithfulness has two definitions. v1 (faithfulness_wrong, the target): every misconception probe answered with a claim. v2: only probes whose misconception answer the child taught directly; probes tagged transfer in content/sim/faithfulness_items.yaml are left out (rule in that file: transfer = the answer needs something the child never said, e.g. q_denominator_transfer asks the bottom number when only the top one was taught). The report shows both.
- Final test pack: english.reading.story (sim config FINAL_TEST_PACKS) is never used for tuning. retrieval_eval and retrieval_sweep refuse its cases (gi_engine/sim/final_test.py), and a single `sim run` refuses it: it runs only in `sim final` (all three seeds); thresholds, settings and judge prompts are chosen on plants (fractions as held-out) and the story pack is only scored by full sim runs once they are fixed.
- Faithfulness split (Phase 1.3): next to faithfulness v1 and v2 the report shows correction_rate (misconception-probe answers with a claim that give the correct answer instead of the taught misconception: the GI corrected the child, should be 0) and misconception_recall (misconception probes answered with any claim).
- Final runs (Phase 1.3): `python -m gi_engine.sim final` runs every pack in FINAL_PACKS with every seed in FINAL_SEEDS (7, 11, 13) and writes final.md: for every metric the mean, min to max and each seed, and the Phase 1 targets on the mean with how many seeds met them. Recordings go to data/cassettes/final/ so tagged recordings are never touched. Final runs judge leakage with v2 only (run_sim leak_v1=False; `sim run --leak-judge v2` does the same for one run); the v1 vs v2 comparison is in the phase1.1 baselines. Always run `final --estimate` first and wait for the user's yes before recording: it splits the cost per component (extraction, judge, leak judge, voice, verify) from the phase1.1 seed 11 recordings, and estimates the duration (18.1 min per teacher run in a row, measured on phase1.1). The sim runs locally, so the computer must stay on for the whole final run (about 14.5 hours for 48 teacher runs).
