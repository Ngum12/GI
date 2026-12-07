"""Memory engine constants (memory-engine skill). Change only with evidence."""

from __future__ import annotations

# FSRS defaults were fitted on adult flashcard users. Phase 2 replaces this with k_child.
CHILD_STABILITY_SCALE = 0.5

# Link support: L = 1 - prod(1 - w_kind * R_j); R_eff = R + (1 - R) * ALPHA * L
LINK_WEIGHTS = {"because": 0.35, "example_of": 0.30, "related": 0.20, "contrasts": 0.15}
ALPHA = 0.4

# Recall
RECALL_TOP_K = 8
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
CONFLICT_RESOLVE_R_EFF = 0.2

# A new claim this similar (token Jaccard) to an item that failed recall this session is a
# re-teach of that item: it gets Rating.Again instead of becoming a new item.
RETEACH_SIMILARITY = 0.5
