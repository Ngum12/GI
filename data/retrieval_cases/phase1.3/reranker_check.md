# Reranker check (Phase 1.3)

Decided on: data/retrieval_cases/phase1-final-links/plants.jsonl. Held out: data/retrieval_cases/phase1-final-links/fractions.jsonl.
Rule (fixed before the run): Adopt the reranker only if its Hit@k is higher than the current recall's and its generic-probe retrievals are at most 25/100.
Reranker: BAAI/bge-reranker-v2-m3, floor 0.4, threshold 0.05.
Result: fails, not adopted.

## Selection cases

| Option | Hit@8 | Recall@8 | MRR | Not retrieved recovered | Lost | Generic probes with hits | Pack probes with hits | Untaught questions with hits |
|---|---|---|---|---|---|---|---|---|
| current (links on) (chosen) | 0.950 (210/221) | 0.867 | 0.793 | 0/11 | 0 | 25/100 | 39/40 | 78/79 |
| floor 0.40 + reranker (links on) | 0.674 (149/221) | 0.613 | 0.640 | 2/11 | 63 | 2/100 | 0/40 | 17/79 |

## Held-out cases (scored once, after the decision)

| Option | Hit@8 | Recall@8 | MRR | Not retrieved recovered | Lost | Generic probes with hits | Pack probes with hits | Untaught questions with hits |
|---|---|---|---|---|---|---|---|---|
| current (links on) (chosen) | 0.766 (157/205) | 0.684 | 0.547 | 6/54 | 0 | 34/100 | 32/40 | 58/65 |
| floor 0.40 + reranker (links on) | 0.327 (67/205) | 0.297 | 0.320 | 0/54 | 84 | 0/100 | 1/40 | 6/65 |
