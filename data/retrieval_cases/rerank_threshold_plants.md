# Reranker threshold, plants labelled set

Command: python -m gi_engine.sim.retrieval_eval --rerank 0.05,0.10,0.20,0.30,0.50,0.70 --packs science.plants.needs

| Retriever | Queries | Hit@8 | Recall@8 | MRR | Generic probes with hits | Mean returned |
|---|---|---|---|---|---|---|
| BM25 | 48 | 0.833 | 0.804 | 0.592 | 0.200 (4/20) | 6.2 |
| hybrid floor 0.40, rerank >= 0.05 | 48 | 0.729 | 0.678 | 0.647 | 0.000 (0/20) | 2.4 |
| hybrid floor 0.40, rerank >= 0.10 | 48 | 0.625 | 0.567 | 0.553 | 0.000 (0/20) | 2.1 |
| hybrid floor 0.40, rerank >= 0.20 | 48 | 0.625 | 0.545 | 0.553 | 0.000 (0/20) | 1.8 |
| hybrid floor 0.40, rerank >= 0.30 | 48 | 0.542 | 0.468 | 0.497 | 0.000 (0/20) | 1.4 |
| hybrid floor 0.40, rerank >= 0.50 | 48 | 0.458 | 0.388 | 0.424 | 0.000 (0/20) | 1.1 |
| hybrid floor 0.40, rerank >= 0.70 | 48 | 0.375 | 0.323 | 0.354 | 0.000 (0/20) | 0.9 |

Chosen reranker threshold: 0.05

[exited with code 0]
