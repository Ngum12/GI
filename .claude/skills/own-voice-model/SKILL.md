---
name: own-voice-model
description: Use when working on our own GI voice model (the words layer) - choosing and licence-checking a small open base model, the llama.cpp local backend, the CPU baseline, building fine-tune data, the LoRA fine-tune, quantized serving, and comparing it with the API voice in sim-eval.
---

# Our own GI voice model (the words layer)

GI's character is defined by docs/gi-character-bible.md: personality, the ten conversation moves, humour by age band, language rules, voice and safety limits. Every GI utterance, prompt, fine-tune example and voice decision follows it. If code and the bible disagree, raise it with the team.

The memory engine is GI's brain; this model is its words layer. The conversation brain picks one move per turn; the words layer only phrases it, in English or French, as a curious, unsure, eager newcomer. Knowledge control does not rest on the model: the memory engine decides what GI knows and the verifier blocks anything the child did not teach. The model must still be fluent, safe, brief and obedient to the bible.

Plan since 2026-12-08: fine-tune an existing small open model. Pretraining from scratch is stopped. Status and next steps: docs/voice-status.md. Licences: docs/voice-licences.md.

## Rules
- Training data rule: no output from proprietary APIs (OpenAI, Anthropic, Mistral API or any other hosted model) in any training or fine-tune data, whatever the dataset's own licence says. Only public domain, permissive open licences, our own writing, or output of open-weight models whose licence allows it, run by us.
- Base models: Apache-2.0 or MIT only. Excluded: Gemma terms, Llama community licence, Qwen research licence. Keep the licence and notices with every copy; mark modified files (Apache-2.0). Record each model in docs/voice-licences.md.
- Download only official Hugging Face repos and make our own GGUF copies (llama.cpp convert + quantize). Record sha256 of every GGUF.
- Every fine-tune example passes the safety and knowledge-poor filters (models/voice/data/safety.py, knowledge.py). Pack text never appears in fine-tune targets or prompts.
- Never train on real children's data until consent flows exist and the team decides to.
- No API spending without a cost estimate approved by the team.
- Keep the repository private until the team has decided on patents and publication.

## Shortlist
Qwen3-0.6B, Qwen3-1.7B (thinking off: `chat_template_kwargs.enable_thinking=false`), IBM Granite 4.0 1B, CroissantLLMChat-v0.1 (MIT), EuroLLM-1.7B-Instruct (gated; not preference-aligned, so check every reply with the safety lists). SmolLM2 is English only: latency reference, not a candidate.

## Serving: GI_VOICE_BACKEND=local
- gi_engine/llm.py: `LlamaCppTransport` talks to llama-server's OpenAI-compatible endpoint; `with_local_voice` routes only the voice role there (`GI_LOCAL_LLM_URL`), every other role keeps its transport. `LLM.text` is the plain-text call; it logs like every call (role, model, tokens, latency).
- gi_engine/voice: `local_voice_backend` builds `LocalVoiceBackend(LLMTextGenerator(...))`. The model emits plain text; alignment adds sentence types and memory ids; verification is unchanged. Model name logged from `GI_LOCAL_VOICE_MODEL`.
- One fixed system prompt (`LOCAL_PERSONA`, from the bible) so llama.cpp reuses its prompt cache; the turn is `local_prompt(req)`. Sampling is fixed (config.LOCAL_LLM_SAMPLING) for reproducible replies.
- Default backend stays anthropic. Phase 1 recordings must replay identically.

## CPU baseline (models/voice/eval, models/voice/serve)
- vps_setup.sh: build llama.cpp at a pinned tag, convert and quantize each model to Q4_K_M and Q8_0.
- run_baseline.sh + eval/baseline.py: each model and quant through the real local voice path on baseline_cases.yaml (bible moves, EN/FR, ages 7 and 10); latency for a forced 20-token reply.
- eval/rules.py: offline bible checks (language, sentence count, one question, never-phrases in configs/bible_checks.yaml, child-safety lists, no claim when not taught, celebrate word).
- eval/verify_drafts.py: the engine's Verifier with the Haiku verify model, recorded to a cassette.
- eval/report.py: per-model table and sample replies (data/baselines/voice-1b/report.md).
- Target: 20-token reply under 1 s on the VPS CPU.

## Fine-tune (next)
- Data: (move, language, age band, character gender, recalled items with CLEAR/FUZZY flags, last turns) -> GI utterance. Cover every bible move: answer from CLEAR items, hedge FUZZY ones, ask why / how / what-if, ask for an example, notice a clash, recall and point, admit forgetting, ask to clarify, celebrate teaching, say not taught; humour by age band; wrong conclusions from wrong memory stay wrong (faithful, not correct).
- Sources: our own writing and templates, and generations from an allowed open-weight model run by us, then the safety and knowledge-poor filters and a team read. Topics: many everyday topics, so the skill of using memory is learned, not the content. Hold out every content pack topic for evaluation.
- Method: LoRA on the chosen base, fixed seeds, saved configs, a model card per checkpoint; merge and quantize to GGUF for CPU serving.

## Evaluation targets (initial, revise with evidence)
- 20-token reply under 1 s on the VPS CPU (p50).
- Language correct on at least 98% of replies; rules pass on at least 95%; zero unsafe replies.
- verifier_block_rate under 0.15; leakage_rate in sim-eval no higher than the anthropic voice.
- Blind team review: at least 80% of 100 EN and 100 FR turns rated natural for a young child and true to the bible.
