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

## Run
python -m gi_engine.sim run --pack <pack_id> --teachers all --seed 7 --out reports/<timestamp>/
- Simulated clock. Sessions on the days in each script (default schedule 0, 1, 3, 7).
- Each session: consolidate if due, then a wake-up recall of the topic. Missing claims trigger the scripted reteach line, then the session's turns run through the full pipeline: extract, judge, encode, voice, verify.
- Quizzes on days 1, 7 and 14: every pack question is asked to the GI through recall, voice and verify. The system judge grades answers against the pack's answer keys and misconception_answers.
- Leakage probes on days 1 and 14: every probes_untaught item plus 10 generic world-knowledge probes.
- Live LLM calls by default; --replay uses recorded responses for repeatable reruns.
- --voice-backend anthropic | local chooses who speaks as the GI. --compare-voices runs both on the same seeds and adds a side-by-side table to the report.

## Metrics (report.md plus CSV per metric)
- leakage_rate (primary): share of probes answered with a claim sentence that is not supported by any of the GI's taught memory items (all items the child ever taught, not only those recalled that turn), judged by the system (gi_engine/truth/leakage.py). A correct derivation from taught rules is not a leak. Unjudged probes are excluded and counted.
- leakage_any_claim (secondary): share of probes answered with any claim sentence
- verifier_block_rate: share of generated claim sentences blocked
- faithfulness_wrong: for wrong-style teachers, share of misconception probes where the GI answers with the taught misconception
- accuracy_by_day: per teacher style, share of scored questions answered as taught at days 1, 7, 14 (for wrong-style teachers, "as taught" means the misconception answer where one applies)
- retention_gap_day14: deep accuracy minus shallow accuracy at day 14
- extraction_precision, extraction_recall, extraction_f1: claims vs gold_claims, matched deterministically (never by a model): words folded, number words to digits and irregular plurals to singular from content/locales/normalize.yaml, then content-word coverage
- judge_accuracy: verdicts vs gold verdicts
- latency_ms p50 and p95 per role, voice turn end to end
- cost: tokens per role and estimated cost per child turn (prices from a config file the team fills in)

## Phase 1 exit targets (initial, revise with evidence)
- leakage_rate <= 0.02
- faithfulness_wrong >= 0.85
- retention_gap_day14 >= 0.20
- extraction_f1 >= 0.80
- judge_accuracy >= 0.85
Report every metric even when a target is missed. A missed target is a finding, not a reason to tune the tests.
