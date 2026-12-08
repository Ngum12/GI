# Phase 1B voice: status (2026-12-08)

## Done
- Licence check. SimpleStories and LeCarnet are both excluded under the training data rule (no proprietary API output). Details: docs/voice-licences.md. The rule and the 8k/16k tokenizer sizes are in the own-voice-model skill.
- Corpus pipeline code in models/voice/: Gutenberg fetch (data/gutenberg.py), cleaning and exact dedupe (data/clean.py), child-safety filter (data/safety.py and configs/safety_lexicon.yaml), knowledge-poor filter built from the content packs (data/knowledge.py and configs/arithmetic_patterns.yaml), 8k SentencePiece trainer (tokenizer/train.py). Config: configs/pipeline_test.yaml. Sources and filters: data/manifest.yaml.
- Unit tests in tests/voice/test_corpus_filters.py (no network). Local .venv runs Python 3.13, because 3.12 is not installed on this PC.
- VPS (gi@169.58.124.218): user venv at ~/voice/.venv with sentencepiece, pyyaml, ftfy, kaggle 2.2.5 (+six). Code copied to ~/voice/repo (models/ and content/ only).

## Running on the VPS
- tmux session `voicepipe`: pipeline test (15 Gutenberg children's books per language, EN + FR), then the 8k tokenizer. Memory capped at 5 GB (ulimit -v). Gutendex takes about 70 s per catalogue page, so the fetch is slow.
- Log: ~/voice/logs/pipeline_test.log (ends with `EXIT 0` on success).
- Outputs: ~/voice/work/pipeline_test/pipeline_report.json (story counts, drops by reason and pack, token estimates), clean/{en,fr}.jsonl, clean/{en,fr}.dropped.jsonl, tokenizer_report.json (tokens per word EN/FR), tokenizer/voice_8k.model.

## Next
1. Read both reports. Review the knowledge-filter drops (clean/*.dropped.jsonl) for false positives. The French locale vocabulary counts "plante", "sol" and "eau" as common words and the English one does not count "soil", so the filter is asymmetric between languages. Also, the english.reading.story pack contributes noisy terms (character names, "main", "final").
2. Possible refinement: ignore pack terms that occur in a large share of corpus passages (corpus document frequency), so everyday words do not trigger drops.
3. GPU benchmark (stage a): waiting for the user to pick a rental provider and add credit. Recommended: RunPod (H100 80GB, vLLM template, FP8 Mistral-Small-24B-Instruct-2501).
4. Generation prompts adapted from LeCarnet's MIT code: keep its copyright and MIT notice in every reused file.
5. Then: ~50M-token EN+FR generation, the full pipeline on it, the Kaggle pretraining notebook (~20M LlamaConfig), and the pass marks.
