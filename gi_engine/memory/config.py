"""Memory engine constants (memory-engine skill). Change only with evidence."""

from __future__ import annotations

# FSRS defaults were fitted on adult flashcard users. Phase 2 replaces this with k_child.
CHILD_STABILITY_SCALE = 0.5
# How the scale meets FSRS (docs/architecture.md, decision on the child scale):
# - once (default): a child's memory is an adult's at half strength. FSRS reviews the
#   unscaled stability (stored / scale) and judges the gain on it; its result is scaled once.
# - compound: the stored, already scaled stability went back into FSRS and was scaled again
#   on every review (x0.5 per review: seven clear same-day recalls took an item from 0.65 to
#   0.02). The behaviour of every run before 2026-12-12; kept only to replay them
#   (phase1-final, phase1.1: `python -m gi_engine.sim run --stability-scale compound`).
STABILITY_SCALE_MODES = ("once", "compound")
STABILITY_SCALE_MODE = "once"

# Link support: L = 1 - prod(1 - w_kind * R_j); R_eff = R + (1 - R) * ALPHA * L
LINK_WEIGHTS = {"because": 0.35, "example_of": 0.30, "related": 0.20, "contrasts": 0.15}
ALPHA = 0.4

# Recall
RECALL_TOP_K = 8
# Link-following recall (gi_engine/memory/links.py): items the search found bring their
# linked items (one hop, link weight x the linked item's R_eff) into the places left free.
# On by default since Phase 1.3, on design grounds: in the offline comparison on plants
# (python -m gi_engine.sim.retrieval_sweep --options) it tied the baseline (Hit@8 0.950,
# generic probes 25/100), so the selection rule alone did not choose it. Runs can turn it
# off (sim --links off), e.g. to replay recordings made before Phase 1.3.
RECALL_FOLLOW_LINKS = True
RECALL_FOLLOW_LINKS_REASON = (
    "chosen on design grounds (well-linked teaching should be recalled together); "
    "it tied the baseline on plants in the offline comparison (Hit@8 0.950, "
    "generic probes 25/100)"
)
CLEAR_THRESHOLD = 0.75

# Consolidation ("sleep")
CONSOLIDATION_MIN_GAP_HOURS = 8
SLOW_MIN_REVIEW_DAYS = 2
SLOW_MIN_ACTIVE_LINKS = 2
SLOW_MIN_R_EFF = 0.5
SLOW_STABILITY_BOOST = 1.5
FAST_STALE_AFTER_DAYS = 3
FAST_STALE_STABILITY_LOSS = 0.30

# Reconsolidation
REACTIVATION_WINDOW_TURNS = 6
# A conflict resolves when one item's R_eff is below RATIO times its rival's at the start of
# SESSIONS consecutive sessions; the weaker item is superseded.
CONFLICT_WEAKER_RATIO = 0.5
CONFLICT_WEAKER_SESSIONS = 2

# Items that failed recall this session and share at least this share of content words
# (token Jaccard) with the child's utterance are shown to the extraction model as possible
# re-teach targets. A filter only: the extraction model decides from meaning.
RETEACH_CANDIDATE_MIN_OVERLAP = 0.2


# Recall candidate search: "bm25" or "hybrid" (BM25 plus a local multilingual embedding model,
# fused by reciprocal rank). Chosen by env var; hybrid is the default.
RETRIEVER_ENV = "GI_RETRIEVER"
DEFAULT_RETRIEVER = "hybrid"
EMBEDDING_MODEL = "BAAI/bge-m3"  # multilingual (en, fr), runs on CPU
EMBEDDING_DEVICE = "cpu"
EMBEDDING_BATCH_SIZE = 16
# A dense-only candidate (no shared word with the cue) is kept only above this cosine
# similarity, so unrelated questions do not pull in memory. Chosen on the retrieval
# evaluation set (content/sim/retrieval_labels.yaml, python -m gi_engine.sim.retrieval_eval),
# not on sim targets: the highest Hit@8 that adds no generic-probe hits over BM25 alone.
HYBRID_DENSE_MIN_SIMILARITY = 0.5
HYBRID_RRF_K = 60  # reciprocal rank fusion constant
# Query rewriting for recall search: none | dense (rewritten cue for the dense side only) |
# both. The rewriter (gi_engine/memory/rewrite.py) drops stopwords, quiz framing words
# (content/locales/query_framing.yaml) and names, and keeps numbers and key nouns. Floor and
# rewrite were swept on the plants pack only, fractions held out (python -m
# gi_engine.sim.retrieval_sweep; phase1-final cases, data/retrieval_cases/phase1-final/):
# no setting raised plants Hit@8 without more generic-probe retrievals, so both stay.
QUERY_REWRITE_MODES = ("none", "dense", "both")
HYBRID_QUERY_REWRITE = "none"
# Reranker option: hybrid search at a lower dense floor, then a local cross-encoder keeps the
# candidates scoring at least RERANK_MIN_SCORE (a probability), best first. RERANK_MIN_SCORE
# is chosen on the plants pack's labelled eval set (python -m gi_engine.sim.retrieval_eval
# --rerank ...); whether to rerank at all is chosen in the retrieval sweep (plants only).
RERANKER_MODEL = "BAAI/bge-reranker-v2-m3"
RERANK_DENSE_MIN_SIMILARITY = 0.40
# Chosen 2026-12-08 on plants labels (rule: best Hit@8 with generic-probe hits no higher than
# BM25): 0.05 gave Hit@8 0.729 and 0/20 generic; every higher threshold lost hits.
RERANK_MIN_SCORE = 0.05
# Phase 1.3 check (data/retrieval_cases/phase1.3/reranker_check.md): with link following on,
# floor 0.40 + reranker fell from Hit@8 0.950 to 0.674 on plants, so it is not adopted.
RECALL_RERANK = False
