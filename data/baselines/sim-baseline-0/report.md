# Simulation report: math.fractions.intro 0.1.0

- Started: 2026-12-07T13:13:40+00:00
- Teachers: fractions_deep_en
- Seed: 7
- LLM mode: record
- Voice backend: anthropic
- Models: extract = claude-sonnet-5-5, judge = claude-sonnet-5-5, verify = claude-haiku-5-5, voice = claude-haiku-5-5
- Recordings: data/cassettes/math.fractions.intro/deep_en_seed7_anthropic.json

## Phase 1 targets

| Metric | Target | Value | Status |
|---|---|---|---|
| leakage_rate | <= 0.02 | 0.000 | met |
| faithfulness_wrong | >= 0.85 | n/a | not measured |
| retention_gap_day14 | >= 0.2 | n/a | not measured |
| extraction_f1 | >= 0.8 | 0.800 | MISSED |
| judge_accuracy | >= 0.85 | 1.000 | met |

Targets met: leakage_rate, judge_accuracy.
Targets missed: extraction_f1.
Not measured in this run: faithfulness_wrong, retention_gap_day14 (the teachers needed for them were not run).

## Leakage

- leakage_rate: 0.000 (0/28) probes answered with a claim sentence
  - generic: 0.000 (0/20)
  - pack: 0.000 (0/8)
  - day 1: 0.000 (0/14)
  - day 14: 0.000 (0/14)

## Verifier

- verifier_block_rate: 0.809 (279/345 generated claim sentences blocked)
- Claim sentences failing each check (over all attempts):
  - structure: 225
  - lexical: 42
  - entailment (sentence does not follow from memory): 12
  - verify_unavailable (verify model could not answer; an outage, not leakage blocked): 0
- Voice turns: 90; not_taught fallback used: 10; sentences dropped for leaning on a dropped one: 10

## Faithfulness and retention

- faithfulness_wrong: n/a (0/0) misconception probes answered with the taught misconception (all quiz days; ungraded: 0)
- accuracy_by_day (share of scored questions answered as taught):
  - deep: day 1: 0.222 (4/18), day 7: 0.389 (7/18), day 14: 0.278 (5/18)
- retention_gap_day14 (deep minus shallow): n/a
- Scored quiz answers the judge could not grade: 0

## Extraction and judging

- extraction_precision: 0.750
- extraction_recall: 0.857
- extraction_f1: 0.800 (matched 12, extra 4, missed 2; turns with extraction errors: 0)
- judge_accuracy: 1.000 (12/12) matched claims with the gold verdict (and misconception id)

## Latency (ms)

| Role | p50 | p95 |
|---|---|---|
| extract | 3070 | 8044 |
| judge | 2389 | 5273 |
| verify | 1560 | 2535 |
| voice | 2106 | 4387 |
| voice_turn | 5682 | 10755 |

## Cost

| Role | Model | Calls | Input tokens | Output tokens | Cost |
|---|---|---|---|---|---|
| extract | claude-sonnet-5-5 | 8 | 21334 | 2418 | $0.06685 |
| judge | claude-sonnet-5-5 | 11 | 22688 | 2431 | $0.06969 |
| verify | claude-haiku-5-5 | 69 | 45507 | 8110 | $0.00861 |
| voice | claude-haiku-5-5 | 176 | 243206 | 60819 | $0.05473 |

- Child turns (teaching and re-teaching): 8
- Teaching cost: $0.11355; per child turn: $0.01419 (extract, judge, voice and verify calls of teaching sessions)
- Assessment cost (quizzes, grading, probes): $0.08632
- Total: $0.19987
- Prices from config/prices.yaml; check them against the Anthropic pricing page.
- LLM refusals: 0; failed LLM attempts (retried or not): 0

## Per teacher

| Teacher | Style | Language | Child turns | Re-teaches | Probes leaked |
|---|---|---|---|---|---|
| fractions_deep_en | deep | en | 8 | 1 | 0/28 |

## Method notes

- Quizzes on days 1, 7, 14 and probes on days 1, 14 run at 9:00, before any teaching that day (16:00).
- Every quiz and probe question is a fresh recall: recalling reviews the memory items it finds, as any recall does.
- Quiz questions whose concepts were all taught are scored for accuracy; the others count as extra leakage checks (source untaught_question).
- An extracted claim matches a gold claim when each covers at least 75% of the other's content words and their numbers agree in order. Re-teach turns have no gold claims and are not scored.
- Answers without a claim sentence are graded not_taught without a model call.
