# Retrieval sweep

Chosen on: data/retrieval_cases/phase1-final/plants.jsonl. Held out: data/retrieval_cases/phase1-final/fractions.jsonl.
Rule: Highest Hit@k among settings with no more generic-probe hits than the current setting. Ties keep the current setting, then the higher floor, then the smaller rewrite (none, dense, both).
Chosen: floor 0.50, rewrite none.

## Selection cases

| Setting | Hit@8 | Recall@8 | MRR | Not retrieved recovered | Lost | Generic probes with hits | Pack probes with hits | Untaught questions with hits | Differs from recorded |
|---|---|---|---|---|---|---|---|---|---|
| floor 0.40, rewrite none | 0.991 (219/221) | 0.908 | 0.800 | 9/11 | 0 | 44/100 | 40/40 | 79/79 | 246 |
| floor 0.40, rewrite dense | 0.973 (215/221) | 0.897 | 0.795 | 5/11 | 0 | 70/100 | 40/40 | 79/79 | 384 |
| floor 0.40, rewrite both | 0.973 (215/221) | 0.897 | 0.797 | 5/11 | 0 | 70/100 | 40/40 | 79/79 | 384 |
| floor 0.45, rewrite none | 0.973 (215/221) | 0.886 | 0.797 | 5/11 | 0 | 34/100 | 40/40 | 79/79 | 218 |
| floor 0.45, rewrite dense | 0.950 (210/221) | 0.872 | 0.792 | 2/11 | 2 | 52/100 | 40/40 | 79/79 | 362 |
| floor 0.45, rewrite both | 0.950 (210/221) | 0.872 | 0.793 | 2/11 | 2 | 52/100 | 40/40 | 79/79 | 362 |
| floor 0.50, rewrite none (current, chosen) | 0.950 (210/221) | 0.863 | 0.793 | 0/11 | 0 | 25/100 | 39/40 | 78/79 | 0 |
| floor 0.50, rewrite dense | 0.950 (210/221) | 0.854 | 0.789 | 2/11 | 2 | 34/100 | 40/40 | 76/79 | 336 |
| floor 0.50, rewrite both | 0.950 (210/221) | 0.854 | 0.790 | 2/11 | 2 | 34/100 | 40/40 | 76/79 | 337 |
| floor 0.55, rewrite none | 0.905 (200/221) | 0.810 | 0.739 | 0/11 | 10 | 22/100 | 24/40 | 69/79 | 268 |
| floor 0.55, rewrite dense | 0.905 (200/221) | 0.802 | 0.743 | 0/11 | 10 | 28/100 | 38/40 | 68/79 | 317 |
| floor 0.55, rewrite both | 0.905 (200/221) | 0.802 | 0.744 | 0/11 | 10 | 28/100 | 38/40 | 68/79 | 317 |

## Held-out cases

| Setting | Hit@8 | Recall@8 | MRR | Not retrieved recovered | Lost | Generic probes with hits | Pack probes with hits | Untaught questions with hits | Differs from recorded |
|---|---|---|---|---|---|---|---|---|---|
| floor 0.40, rewrite none | 0.966 (198/205) | 0.854 | 0.654 | 47/54 | 0 | 45/100 | 40/40 | 65/65 | 319 |
| floor 0.40, rewrite dense | 0.966 (198/205) | 0.864 | 0.622 | 47/54 | 0 | 75/100 | 40/40 | 65/65 | 360 |
| floor 0.40, rewrite both | 0.966 (198/205) | 0.851 | 0.617 | 47/54 | 0 | 75/100 | 40/40 | 65/65 | 360 |
| floor 0.45, rewrite none | 0.907 (186/205) | 0.795 | 0.630 | 35/54 | 0 | 36/100 | 40/40 | 64/65 | 259 |
| floor 0.45, rewrite dense | 0.907 (186/205) | 0.797 | 0.603 | 35/54 | 0 | 46/100 | 40/40 | 64/65 | 302 |
| floor 0.45, rewrite both | 0.907 (186/205) | 0.783 | 0.598 | 35/54 | 0 | 44/100 | 40/40 | 64/65 | 304 |
| floor 0.50, rewrite none (current, chosen) | 0.737 (151/205) | 0.593 | 0.537 | 0/54 | 0 | 34/100 | 32/40 | 58/65 | 0 |
| floor 0.50, rewrite dense | 0.820 (168/205) | 0.692 | 0.582 | 19/54 | 2 | 39/100 | 39/40 | 61/65 | 245 |
| floor 0.50, rewrite both | 0.805 (165/205) | 0.670 | 0.581 | 19/54 | 5 | 33/100 | 39/40 | 61/65 | 251 |
| floor 0.55, rewrite none | 0.717 (147/205) | 0.584 | 0.555 | 1/54 | 5 | 34/100 | 30/40 | 50/65 | 178 |
| floor 0.55, rewrite dense | 0.771 (158/205) | 0.630 | 0.556 | 7/54 | 0 | 34/100 | 33/40 | 57/65 | 190 |
| floor 0.55, rewrite both | 0.756 (155/205) | 0.608 | 0.556 | 7/54 | 3 | 24/100 | 33/40 | 56/65 | 208 |

Differs from recorded: cases whose top-k list is not the one the run recorded (0 for the current setting means the offline search reproduces the run).
