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

- Verifier stage done (claude-haiku-5-5; 323 live calls, about $0.12; recorded in data/cassettes/voice_baseline/verify_haiku.json). Block rates are 50-79% of claim sentences, far above the 0.15 target, because the base models add their own knowledge. Full table and samples: data/baselines/voice-1b/report.md.

## Fine-tune data, step 1 (templates v0.2, waiting for review)
- Base model: Qwen3-0.6B; backup Granite 4.0 1B.
- 16 moves × EN/FR × ages 6-11. New moves: try_it_out, stuck_halfway, compare, explain_smaller, coach_quiz, guard_personal. Memory comes only from our seeds and teacher-script claims, never from pack text.
- Data rules, enforced by the offline filter (models/voice/finetune/filter.py, configs/finetune_filter.yaml):
  - one question per reply (react, recall_point and celebrate may have none), no double asks;
  - no echo of 5+ child words; the why-question matches the fact type;
  - what-if changes only by negation or frequency; numbers and content words must be grounded;
  - French: "ça" at most once, gender agreement by GI's gender, "montrer" only in ask_clarify.
- Balance: about 3,000 pairs, 1/3 not-taught, 3% personal-data guard. No opener over 15% and no ending over 20% per cell; only fr/recall_point is short (n=57 of 68).
- Guard child lines come from the user's seeds/personal_guard.yaml; GI only deflects.
- Human style lines: data/finetune/human/dionne_lines.md (move | lang | age_band | GI line). Every line goes to train. The rule checks are reported in stats.json and do not drop lines.
- Review file: data/finetune/v0-templates/review.md (30 EN + 30 FR). Recorded tests for the new moves: tests/voice/fixtures/finetune_new_moves.jsonl.
- Paraphrases: moved from Kaggle to the VPS (llama.cpp, Qwen3-1.7B Q4, in tmux with logs), same prompts and filters. They start after the review is approved.
- Kaggle GPU smoke test (gi-gpu-smoke, nvidia-smi only): pushed 13:00 UTC, still QUEUED at 13:31 UTC. Training goes to Colab free or the VPS CPU instead, as the user decides.

## Engine rules for move choice (step 3, not training data)
- Hard moves (try_it_out, stuck_halfway, coach_quiz) are used at most every third turn.
- try_it_out only when the child gave a case earlier.
- After two "I don't know"s, back off kindly and switch to an easy move.
- Fact type tags are not model input (runtime memory has none); the model learns the right why-question from the fact text.

## Next
1. After review approval: paraphrases on the VPS, assemble 3,000 pairs, then a 50 + 50 review.
2. LoRA training (Colab free or VPS CPU), Q4 GGUF, a short runtime prompt, then the Haiku-verifier re-run for evaluation only.
3. Latency: shorter persona, keep the persona prefix cached.
