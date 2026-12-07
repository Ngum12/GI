"""Engine-wide constants. Component-specific constants live in each component's config module."""

from __future__ import annotations

# LLM roles -> env var naming the model, and the default from docs/architecture.md.
LLM_MODEL_ENV = {
    "extract": ("GI_MODEL_EXTRACT", "claude-sonnet-5-5"),
    "judge": ("GI_MODEL_JUDGE", "claude-sonnet-5-5"),
    "voice": ("GI_MODEL_VOICE", "claude-haiku-5-5"),
    "verify": ("GI_MODEL_VERIFY", "claude-haiku-5-5"),
}

# Output budgets include adaptive thinking, so keep them generous.
LLM_MAX_TOKENS = {"extract": 16000, "judge": 16000, "voice": 4000, "verify": 4000}

# Thinking depth. Voice and verify run on every GI turn: speed first (target about 1 s).
LLM_EFFORT = {"extract": "medium", "judge": "medium", "voice": "low", "verify": "low"}

# Attempts per call for bad output (invalid JSON, schema mismatch) and transient API errors.
# The SDK also retries connection errors, 429 and 5xx on its own.
LLM_MAX_ATTEMPTS = 3
LLM_SDK_MAX_RETRIES = 2
LLM_BACKOFF_SECONDS = 1.0
LLM_TIMEOUT_SECONDS = 120.0

# Models that get the server-side refusal fallback (beta) by default.
LLM_FALLBACK_BETA = "server-side-fallback-2026-07-01"
LLM_FALLBACK_MODELS = frozenset({"claude-sonnet-5-5"})

# Env var choosing live | record | replay for the LLM transport.
LLM_MODE_ENV = "GI_LLM_MODE"
