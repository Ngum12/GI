# Phase 1B voice: status (2026-12-08)

## Plan change (2026-12-08)
Phase 1B fine-tunes an existing small open model as GI's words layer. It no longer pretrains from scratch. Stopped: RunPod, corpus generation, tokenizer and pretraining work. Kept: the safety and knowledge-poor filters (models/voice/data/), which will now check fine-tune data.

The words layer follows docs/GI Character Bible.docx. The conversation brain picks one move per turn (ask why, ask how, ask for an example, ask what if, notice a clash, recall and point, admit forgetting, ask to clarify, celebrate teaching, say not taught). The words layer only phrases that move: one or two short sentences (usually 6 to 12 words), correct grammar, at most one question, an unsure and eager tone, adjective gender that matches the chosen character, and nothing the child did not teach. Knowledge control stays with the memory engine and the verifier, not with the model. The bible reports that in simulation, a voice that knows almost everything leaked nothing on 200 generic probes.

## Done
- Licence check of the corpus sources. SimpleStories and LeCarnet are excluded by the training data rule (docs/voice-licences.md). That rule now also covers fine-tune data.
- Corpus filters and tests: models/voice/data/ (cleaning, safety, knowledge-poor), tests/voice/.
- Gutenberg pipeline test: it ended on its own with HTTP 524 from the Gutendex catalogue (server timeout) before any book downloaded. Not rerun, per the plan change. The tokenizer was not trained.
- Candidate base models checked (licences: docs/voice-licences.md, "Base models for the words layer").

## Candidates
| Model | Licence | Params | French | GGUF | Verdict |
|---|---|---|---|---|---|
| Qwen3-0.6B | Apache-2.0 | 0.6B | "100+ languages" | official Qwen/Qwen3-0.6B-GGUF (Q8_0 only) | Baseline |
| Qwen3-1.7B | Apache-2.0 | 1.7B | "100+ languages" | official Qwen/Qwen3-1.7B-GGUF (Q8_0 only) | Baseline |
| Qwen2.5-0.5B-Instruct | Apache-2.0 | 0.49B | "29+ languages incl. French" | to convert | Baseline |
| Qwen2.5-1.5B-Instruct | Apache-2.0 | 1.54B | same | to convert | Baseline |
| Granite 4.0 1B (IBM, Oct 2025) | Apache-2.0 | 1.6B | French listed; MMMLU 45 | ibm-granite/granite-4.0-1b-GGUF | Baseline, strong pick |
| Granite 4.0 H-1B (hybrid Mamba2) | Apache-2.0 | ~1.6B | same | ibm-granite/granite-4.0-h-1b-GGUF | Baseline if llama.cpp runs it |
| EuroLLM-1.7B-Instruct | Apache-2.0 (gated: HF account and agreement) | 1.66B | 35 languages; FLORES en-fr 87.7 | to convert | Baseline after you accept the gate |
| CroissantLLMChat-v0.1 | MIT | 1.3B | built for French + English | to convert | Baseline; weak reasoning |
| SmolLM2-360M-Instruct | Apache-2.0 | 360M | English only | community | Latency floor only, not a candidate |
| SmolLM3-3B | Apache-2.0 | 3B | 6 languages incl. French | ggml-org/SmolLM3-3B-GGUF | Reference only, likely too slow |

All allow commercial use, fine-tuning and redistribution of fine-tunes. Apache-2.0 and MIT require keeping the licence and notices, and Apache-2.0 also requires marking modified files. EN and FR quality figures come from the model cards. Our own quality numbers come from the baseline below.

## Next: CPU baseline on the VPS (planned, not run)
VPS CPU: 4-core AMD EPYC with AVX2, FMA and F16C; 7.8 GB RAM, no swap; limit 5 GB.

1. Build llama.cpp from a pinned release tag in ~/voice/llama.cpp (CPU, AVX2), in tmux. About 10 minutes, no sudo.
2. Get the models: Q4_K_M and Q8_0 for each candidate. Use the official GGUF where one exists; otherwise convert from safetensors with llama.cpp's convert and quantize tools (fp16 at 1.7B is about 3.4 GB, under the cap). Record each file's sha256 and licence in models/voice/manifest.
3. Local backend: a LlamaCppTransport for the voice role in gi_engine/llm.py, selected by GI_VOICE_BACKEND=local and pointing at llama-server's OpenAI-compatible endpoint. It reuses the existing Transport interface, so logging (role, model, tokens, latency) and the event log work unchanged. This touches phase 1 code, so it needs approval first.
4. Benchmark (models/voice/eval/latency.py): 10 bible moves × EN/FR × 2 age bands, each with 1 to 3 recalled items taken from teacher-script claims (never pack text), with fixed seed and temperature and n_predict 20. Measure time to first token, decode tokens per second, total time for a 20-token reply (p50/p95, cold and warm prompt cache), and peak RSS. Target: total under 1 s. Expected from typical llama.cpp speeds on 4 AVX2 cores: 0.5–0.6B Q4 at about 30–40 tokens/s (meets target), 1.5–1.7B Q4 at about 10–15 tokens/s (about 1.5–2 s, likely misses). Prefill of a long prompt is the main risk, so keep the persona prefix cached and the prompt short. A fine-tune shortens the prompt further.
5. Offline quality checks, no API: language check (EN/FR), words per sentence, at most one question, the bible's "never says" list and the safety lexicon, and the verifier's deterministic lexical check (common-word lists; verify model off). Plus a blind team read of 20 EN and 20 FR replies per model.
6. Optional, needs your approval: running the verify model on the replies, to measure the verifier block rate. Estimate: 8 models × 80 replies = 640 calls × ~1,500 input + ~200 output tokens ≈ 0.96M in + 0.13M out. That is about $0.16 on claude-haiku-5-5 or about $3.20 on claude-sonnet-5-5 (prices from config/prices.yaml).

Then: pick 1 or 2 models, build the fine-tune set (moves × items × language × age band; filtered by the safety and knowledge-poor filters; no proprietary API output), LoRA fine-tune, and compare with the anthropic voice in sim-eval.
