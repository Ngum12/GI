---
name: memory-engine
description: Use when building or changing the GI's memory - memory items, retrievability and decay, recall sampling, links, fast and slow stores, consolidation, reconsolidation of corrections, and per-child calibration.
---

# GI memory engine

## Purpose
The GI remembers like a child, not like a database. It must forget over time, keep well-taught (elaborated, linked) ideas longer, recall partially, consolidate between sessions ("sleep"), and accept corrections only once the old idea has been reactivated.

## Data (gi_engine/memory/models.py)
MemoryItem
- id, agent_id, created_at, source_event_id
- claim: short sentence in the GI's voice, e.g. "plants need light to make food"
- child_words: verbatim text it came from
- language: en | fr
- kind: fact | rule | procedure | example
- elaboration: has_reason, has_example (bools), declared_links (int)
- links: list of {target_id, kind: because | example_of | related | contrasts}
- store: fast | slow
- card: py-fsrs Card (stability, difficulty, last_review, state)
- reviewed_days: set of dates with a review (for consolidation)
- status: active | superseded | conflicting; superseded_by; conflicts_with
No correctness fields here. Correctness lives in TruthAnnotation (gi_engine/truth/), owned by the system mind.

## FSRS
Use py-fsrs (`pip install fsrs`). Do not reimplement FSRS formulas.
- Configure the Scheduler with no learning or relearning steps so every review updates stability directly. Check the installed version's API for the exact parameter names.
- FSRS defaults were fitted on adult flashcard users. Multiply every stability produced by FSRS by CHILD_STABILITY_SCALE = 0.5 until per-child calibration exists (phase 2), then by k_child.
- R(item, now) = scheduler retrievability for the card at now.

## Effective retrievability
- Link support: L = 1 - product over linked active items j of (1 - w_kind * R_j), with w: because 0.35, example_of 0.30, related 0.20, contrasts 0.15.
- R_eff = R + (1 - R) * ALPHA * L, ALPHA = 0.4.
All constants in gi_engine/memory/config.py.

## Encoding new teaching
First rating from teaching quality, set by extraction:
- shallow (no reason, no example, no link) -> Rating.Hard
- adequate (one of reason, example, link) -> Rating.Good
- elaborated (two or more) -> Rating.Easy
New items start in the fast store.

## Recall (gi_engine/memory/recall.py)
recall(agent_id, cue, now, rng) -> list[RecalledItem]
1. Candidate search over active and conflicting items by relevance to the cue, through the Retriever interface (gi_engine/memory/retrieval.py). Top k = 8 (RECALL_TOP_K).
   - Default: HybridRetriever. A BM25 ranking (stopwords removed) and a dense ranking from a local multilingual embedding model (BGE-M3, CPU, sentence-transformers, normalized vectors) are fused with reciprocal rank fusion (HYBRID_RRF_K). The dense side only proposes items whose cosine similarity to the cue is at least HYBRID_DENSE_MIN_SIMILARITY, so an unrelated cue returns nothing instead of the nearest item. Lexical hits are always kept. Ties break by item id, so results are deterministic.
   - BM25Retriever stays available. GI_RETRIEVER=bm25|hybrid chooses (build_retriever); unknown values are an error.
   - The embedding model runs locally: no API calls from memory. Embeddings are cached by text. The model loads lazily, so importing the engine never loads torch. Install with the `embeddings` extra.
   - Tests use a fake Embedder, never the real model.
   - The similarity floor is chosen on the labelled eval set (`python -m gi_engine.sim.retrieval_eval --thresholds ...`, labels in content/sim/retrieval_labels.yaml): the highest Hit@k among floors that add no generic-probe hits over BM25 alone (BGE-M3, Dec 2026: 0.50). Re-run it when the model, the floor or the labels change.
   - Search only ranks; it never changes what an item says, and recall strength still comes from R_eff below.
   - Link-following (RECALL_FOLLOW_LINKS, gi_engine/memory/links.py): the items the search found bring their linked items as candidates, one hop only, links counted in both directions, each scored link weight (LINK_WEIGHTS) x the linked item's R_eff (best link counts). They only fill places the search left free, up to RECALL_TOP_K; their recall attempts are logged with via=link. Retrieval cases keep each item's links and its R_eff just before the recall, so the option can be swept offline. On by default since Phase 1.3, on design grounds (it tied the baseline on plants, so the selection rule alone did not choose it); the sim report says so, and `sim run --links off` replays recordings made before Phase 1.3.
   - Reranker (RECALL_RERANK, LocalReranker with RERANKER_MODEL bge-reranker-v2-m3, run locally): hybrid search at dense floor RERANK_DENSE_MIN_SIMILARITY 0.40, then the cross-encoder scores each fused candidate (sigmoid probability) and keeps those at or above RERANK_MIN_SCORE, best first. RERANK_MIN_SCORE is chosen on the plants labelled set only (retrieval_eval --rerank; table in data/retrieval_cases/rerank_threshold_plants.md).
   - Query rewriting (HYBRID_QUERY_REWRITE: none | dense | both, default none): QueryRewriter drops stopwords, quiz framing words (content/locales/query_framing.yaml, data per language) and names, keeping numbers and key nouns, before the dense side (dense) or both sides (both) see the cue. `search` is unchanged when it is none.
   - Diagnosis: `explain(cue, items)` gives each item's lexical rank, dense similarity, dense rank and final rank, from the same ranking code as `search`. The sim keeps every assessment recall as a retrieval case (retrieval_cases.jsonl in the report folder) and lists, for each "not retrieved" answer, where the relevant memory ranked (report section and retrieval_diagnosis.csv).
   - Retrieval settings are swept offline on recorded cases (`python -m gi_engine.sim.retrieval_sweep --select <cases> --held-out <cases>`): choose on one pack, report the other as held out, never choose on the held-out pack. The current setting must reproduce the recorded run (its "differs from recorded" count is 0). Rule: highest Hit@k with no more generic-probe retrievals than the current setting.
2. For each candidate compute R_eff and draw u from rng:
   - u < R_eff and R_eff >= 0.75: CLEAR, full claim.
   - u < R_eff and R_eff < 0.75: FUZZY, claim passed with fuzzy=True. The voice must hedge and may use only the gist (subject and relation), not exact numbers or names.
   - otherwise: not recalled.
3. Every attempt is a review: CLEAR -> Rating.Good, FUZZY -> Rating.Hard. A failed recall that the child re-teaches in the same session -> Rating.Again on the existing item (no new item); re-teaching an item that did not fail -> Rating.Good. Update the card, add the day to reviewed_days, log an event.
   Re-teach is decided by the extraction model from meaning (`reteach_of_memory_id`), never by word overlap: "1/2 is bigger than 1/4" and "1/4 is bigger than 1/2" overlap completely and mean the opposite, and so do negations. Word overlap (RETEACH_CANDIDATE_MIN_OVERLAP) only selects which failed items the extraction prompt is shown as possible re-teach targets.
4. Conflicting items can both be recalled. The voice shows confusion between them.

## Consolidation (gi_engine/memory/consolidate.py)
consolidate(agent_id, now) runs at session start when 8 or more hours have passed since the last run.
- Move fast -> slow if reviewed on 2 or more distinct days, or it has 2 or more active links and R_eff >= 0.5. Multiply stability by 1.5 once on the move.
- Fast items older than 3 days that do not qualify lose 30 percent of stability, once.
- Log one consolidation event with counts.

## Reconsolidation (corrections)
A correction targets an existing item.
- Target recalled in this session within the last 6 turns (reactivated): mark it superseded, create the new item, copy its links, rate Good.
- Otherwise: create the new item and mark both conflicting. A conflict resolves when the child corrects again while the old item is reactivated, or when one item's R_eff is below CONFLICT_WEAKER_RATIO (0.5) times its rival's at the start of CONFLICT_WEAKER_SESSIONS (2) consecutive sessions; the weaker item is then superseded. The check runs once per session, at session start. (An absolute R_eff floor never fires: FSRS-6's power-law tail keeps taught items above 0.2 for years of simulated time.)

## Tests (tests/memory/), all with fake clock and seeded rng
- Elaborated vs shallow item of the same age: higher R_eff at day 7 and day 14.
- Spacing: reviews at days 1, 3, 7 give higher stability than three reviews on day 0.
- Two strong links raise R_eff above the same item without links.
- Consolidation moves qualifying items and applies the 1.5 boost exactly once.
- Correction while reactivated supersedes; while inactive creates a conflict; conflict resolution rules hold (relative rule needs two consecutive sessions, counts each session once, resets when the gap closes).
- Re-teach follows reteach_of_memory_id only: reversed comparisons and negations, in English and French, are never treated as re-teach by word overlap.
- Same seed and clock produce identical recall sequences.
