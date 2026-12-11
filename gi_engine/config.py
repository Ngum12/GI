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

# Prompt caching of each request's system prompt (Anthropic API, 5-minute cache). The same
# system prompt for every call of a role, so after the first call of a role its prefix is read
# from the cache: faster and cheaper. Prompts and replies are unchanged.
LLM_PROMPT_CACHE = True
# Keep the API connection open between turns (the SDK default closes it after 5 s idle, so
# almost every child turn paid for a new TLS connection).
LLM_KEEPALIVE_SECONDS = 300.0

# Env var choosing live | record | replay for the LLM transport.
LLM_MODE_ENV = "GI_LLM_MODE"

# Local voice (phase 1B): a llama.cpp server (llama-server) answers the voice role when
# GI_VOICE_BACKEND=local. Every other role keeps its usual transport.
LOCAL_LLM_URL_ENV = "GI_LOCAL_LLM_URL"
LOCAL_LLM_DEFAULT_URL = "http://127.0.0.1:8080"
LOCAL_VOICE_MODEL_ENV = "GI_LOCAL_VOICE_MODEL"  # model name logged for local voice calls
LOCAL_VOICE_DEFAULT_MODEL = "local-gguf"
LOCAL_LLM_TIMEOUT_SECONDS = 60.0
# Fixed sampling, so a request always gets the same reply from the same model file.
LOCAL_LLM_SAMPLING = {"temperature": 0.7, "top_p": 0.9, "seed": 11}
# Plain-text voice replies are one or two short sentences.
LOCAL_VOICE_MAX_TOKENS = 64
