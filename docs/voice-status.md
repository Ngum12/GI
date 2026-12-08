# Phase 1B voice: status (2026-12-08)

## Plan
Phase 1B fine-tunes an existing small open model as GI's words layer (no pretraining from scratch; no RunPod, no corpus generation). The safety and knowledge-poor filters (models/voice/data/) stay and will check fine-tune data. All GI words follow docs/gi-character-bible.md. The own-voice-model skill describes the plan.

## Done
- Licences: corpus sources and base models in docs/voice-licences.md. Training data rule: no proprietary-API output.
- Local voice backend (commit 979e128): `GI_VOICE_BACKEND=local` routes only the voice role to a llama.cpp server (`GI_LOCAL_LLM_URL`); the model name is logged from `GI_LOCAL_VOICE_MODEL`. Additive; the default is still anthropic. Both packs (seed 11) replay with identical reports before and after the change; only replay wall-clock latency differs.
- Fixed local persona from the Character Bible (gi_engine/voice/prompt.py `LOCAL_PERSONA`).
- VPS: llama.cpp b13085 built in ~/voice/llama.cpp. Our own Q4_K_M and Q8_0 GGUF copies, made from the official repos, are in ~/voice/models/<name>/ with SHA256SUMS.
- CPU baseline (harness: commit ee2c114) ran for Qwen3-0.6B, Qwen3-1.7B, Granite 4.0 1B and EuroLLM-1.7B-Instruct, both quants. Results are in data/baselines/voice-1b/.
- Not run: Granite 4.0 H-1B (skipped), and the Gutenberg pipeline test (stopped by the plan change).

## Findings so far
- Latency target (20-token reply under 1 s) is missed by every model on the 4-core VPS. Best: Qwen3-0.6B Q4_K_M at p50 1.06 s. The 1-1.7B models take 2.0-3.0 s at p50. The prompt is about 500 tokens (a fixed persona of about 400, plus the turn).
- Every base model answers untaught questions from its own knowledge ("I think a spider has eight legs"), so the verifier and the fine-tune both matter.
- EuroLLM-1.7B-Instruct often copies the prompt layout ("mode: react language: en ...") instead of speaking.
- CroissantLLMChat cannot encode "ŋ", so it can never say "Keyoŋe", and the server rejects any text containing that character (HTTP 400). Benchmarked separately with "ŋ" replaced by "n" in its system prompt only.

## Open
- Verifier stage (Haiku, about $0.16, approved) is blocked: this worktree has no .env and the key lives in the project-gi folder, which is off limits. It needs ANTHROPIC_API_KEY in the environment, or a .env in project-gi-voice.

## Next
1. Verifier stage, then the full report (data/baselines/voice-1b/report.md).
2. Latency: measure the prompt and generation split from llama-server timings; try a shorter persona, 2-bit/4-bit variants of the 0.6B model, and keeping the persona prefix cached.
3. Pick 1 or 2 base models; build the fine-tune set (bible moves × EN/FR × age bands; our own writing and allowed open-weight generations; safety and knowledge-poor filters); LoRA fine-tune; merge and quantize; compare with the anthropic voice in sim-eval.
