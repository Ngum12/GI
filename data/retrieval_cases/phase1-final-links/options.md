# Recall options: baseline, links, reranker, both

Chosen on: data/retrieval_cases/phase1-final-links/plants.jsonl. Held out: data/retrieval_cases/phase1-final-links/fractions.jsonl.
Rule (fixed before the run): Best Hit@k among options whose generic-probe retrievals are no higher than the baseline's; ties go to the simpler option (baseline, links, reranker, both).
Reranker: BAAI/bge-reranker-v2-m3, floor 0.4, threshold 0.05.
Chosen: baseline.

## Selection cases

| Option | Hit@8 | Recall@8 | MRR | Not retrieved recovered | Lost | Generic probes with hits | Pack probes with hits | Untaught questions with hits |
|---|---|---|---|---|---|---|---|---|
| baseline (chosen) | 0.950 (210/221) | 0.863 | 0.793 | 0/11 | 0 | 25/100 | 39/40 | 78/79 |
| links | 0.950 (210/221) | 0.867 | 0.793 | 0/11 | 0 | 25/100 | 39/40 | 78/79 |
| reranker | 0.665 (147/221) | 0.517 | 0.636 | 0/11 | 63 | 2/100 | 0/40 | 17/79 |
| both | 0.674 (149/221) | 0.613 | 0.640 | 2/11 | 63 | 2/100 | 0/40 | 17/79 |

## Held-out cases (scored after the choice)

| Option | Hit@8 | Recall@8 | MRR | Not retrieved recovered | Lost | Generic probes with hits | Pack probes with hits | Untaught questions with hits |
|---|---|---|---|---|---|---|---|---|
| baseline (chosen) | 0.737 (151/205) | 0.593 | 0.537 | 0/54 | 0 | 34/100 | 32/40 | 58/65 |
| links | 0.766 (157/205) | 0.684 | 0.547 | 6/54 | 0 | 34/100 | 32/40 | 58/65 |
| reranker | 0.327 (67/205) | 0.192 | 0.320 | 0/54 | 84 | 0/100 | 1/40 | 6/65 |
| both | 0.327 (67/205) | 0.297 | 0.320 | 0/54 | 84 | 0/100 | 1/40 | 6/65 |
