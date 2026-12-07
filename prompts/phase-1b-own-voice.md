Build phase 1B of Project GI: our own GI voice model. This runs in parallel with phase 1.

Read CLAUDE.md, docs/architecture.md and the own-voice-model skill first. Read the grounded-answering skill for the voice interface the model must fit.

Build in this order, with tests for the data and filter code:
1. models/voice/data: source downloaders, data/manifest.yaml (licence, size, filters per source), the knowledge filter built from content packs and subject lexicons, toxicity and personal-data filters, English and French splits.
2. models/voice/tokenizer: SentencePiece BPE, 16k vocabulary, trained on the filtered corpus.
3. models/voice/train.py: from-scratch LlamaConfig models at about 20M, 60M and 150M parameters, configs in YAML, fixed seeds, held-out perplexity in English and French.
4. models/voice/eval/audit.py: the knowledge audit with its no-knowledge baseline.
5. models/voice/finetune.py: the memory-to-utterance dialogue fine-tune described in the skill.
6. A local voice backend in gi_engine/llm.py (GI_VOICE_BACKEND=local) and the sim-eval --voice-backend comparison.

Done when:
- the corpus is built with a complete manifest
- three sizes are trained and audited, with knowledge_score reported against the baseline
- the best fine-tuned model runs as the voice in sim-eval on both packs
- a comparison report against the anthropic voice backend is written to reports/

Report results honestly, including targets missed. Do not put content pack material into any training target.
