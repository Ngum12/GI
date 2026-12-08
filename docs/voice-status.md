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

## Fine-tune data v1.1 (review v1 approved with fixes; training)
- Base model: Qwen3-0.6B; backup Granite 4.0 1B.
- 16 moves x EN/FR x ages 6-11. Memory comes only from our seeds and teacher-script claims, never from pack text.
- Data rules, enforced by the offline filter (models/voice/finetune/filter.py, configs/finetune_filter.yaml):
  - one question per reply (recall_point, celebrate and guard_personal may have none), no double asks;
  - 6-12 words per sentence; one short exclamation of 1-5 words ("Whoa!", "3!") is outside that rule and the sentence limit;
  - no echo of 5+ child words; the why-question matches the fact type;
  - what-if changes the child's fact only by negation (facts already negated get no what-if);
  - "keep it for you" only in ask_how, ask_why, celebrate, compare, explain_smaller, at most 10% of replies (6% now);
  - the character's name is a prompt variable (default Pip; Nova, Tiko, Lumi, Bobo, Zia in 30% of pairs so the model reads it); never "GI", never used to address the child;
  - numbers and content words must be grounded; paraphrases are checked strictly (everyday words count too), since unrelated words came from the model;
  - one language per reply: no sentence or word of the other language (shared sounds like hm, wow, cool are fine);
  - French: "ça" at most once, gender agreement, "montrer" only in ask_clarify, no "je propose que";
  - French: "de/à + le/les" before a noun must contract (no "de le vendredi", never "de de"); before a verb "le" is a pronoun and fine; no "plus de tout";
  - admit_forgetting paraphrases in French use no le/la/les object pronoun (the forgotten thing has no known gender);
  - a reply thanks at most once;
  - ask_how child lines are results the child worked out ("Half of 6 is 3"); having/owning facts are description, not action;
  - a paraphrase is used only while the current seeds still make its input and ask kind.
- Openers follow the move's feeling: surprise (wow, whoa, ooh) for new knowledge, examples, try_it_out; calm (hmm, oh, okay) for guard, clarify, not-taught, forgetting.
- Back-off after two "I don't know"s: recall_point only, with no new question.
- Balance: about 3,000 pairs, 1/3 not-taught, 3% personal-data guard. No opener over 15% and no ending over 20% per cell.
- Guard child lines come from the user's seeds/personal_guard.yaml; GI only deflects.
- Human style lines: data/finetune/human/dionne_lines.md. Every line goes to train; rule checks are reported in stats.json.
- Paraphrases: VPS, llama-server with our Qwen3-1.7B Q4_K_M (tmux para-server / para-run, logs in ~/voice/logs). 1,440 jobs, 3 rewrites each, same filter. Moves that carry the child's facts (notice_clash, recall_point, coach_quiz, try_it_out, stuck_halfway, compare) stay templates only: in the smoke test the small model swapped the sides of a clash. About 44% of new rewrites passed the filter in the last smoke test.
- Paraphrase run done: 1,440 jobs, 4,304 rewrites. llama-server's default 8 GB prompt cache grew to 6.8 GB mid-run; restarted with --cache-ram 0 (2.5 GB). Always start it that way on the VPS.
- Assembled set v1.1 (data/finetune/v1): 2,998 pairs (1,500 EN, 1,498 FR; fr/ask_how 2 short), 2,849 train and 150 val (one human line always in train), 1,000 not-taught (33%), 966 paraphrases and 2,032 templates, 2,501 unique replies, keep share 5.6%, 42 back-offs. French admit_forgetting is templates only now (every paraphrase used "me le redire").
- Known slip the rules cannot catch: a what-if that changes the subject.

## LoRA training (VPS CPU; running)
- Kaggle smoke test queued for 30+ minutes; deleted. Training runs on the VPS CPU in tmux.
- Benchmark (Qwen3-0.6B, fp32, LoRA r=16 on all linear layers, gradient checkpointing, ~100 tokens per pair): about 5 s per pair at batch 1-2 once warm; steady memory 3.1-3.2 GB, 4.8 GB peak at load. Batch 4 without checkpointing reached 7 GB and was killed.
- Estimate for ~2,850 training pairs: about 4 h per epoch; 2 epochs about 8 h, 3 epochs about 12 h. The paraphrase run must finish first (both need the CPU and memory).
- Smoke test (20 pairs, 10 steps, checkpoint at step 5, resume to 10): works; loss logged, samples written, resume continues the schedule. Peak RSS 4.81 GB (a short spike at model load), 3.05 GB while training. Test checkpoint deleted.
- Run: tmux lora on the VPS, ~/voice/work/lora-qwen3-0.6b, log ~/voice/logs/lora-train.log. 2 epochs, batch 2, about 2,850 steps; 10 val samples at step 300.
- Granite 4.0 1B would need about twice the time and more than 5 GB in fp32.

## Engine rules for move choice (step 3, not training data)
- Hard moves (try_it_out, stuck_halfway, coach_quiz) are used at most every third turn.
- try_it_out only when the child gave a case earlier; what-if only for facts that can take a negation.
- After two "I don't know"s, back off kindly to recall_point (or a celebrate/react), never a hard ask.
- Fact type tags are not model input (runtime memory has none); the model learns the right why-question from the fact text.

## Next
1. LoRA training finishes (2 epochs, about 8 h, samples at step 300).
2. Merge, Q4 GGUF, a short runtime prompt, then the Haiku-verifier re-run for evaluation only.
3. Latency: shorter persona, keep the persona prefix cached.
