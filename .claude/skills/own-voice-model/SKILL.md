---
name: own-voice-model
description: Use when working on our own GI voice model - building the knowledge-poor English and French corpus, the tokenizer, training, the dialogue fine-tune, the knowledge audit, plugging it into the llm wrapper as the voice backend, and comparing it with API models in sim-eval.
---

# Our own GI voice model

GI's character is defined by docs/gi-character-bible.md: personality, the ten conversation moves, humour by age band, language rules, voice and safety limits. Every GI utterance, prompt, fine-tune example and voice decision follows it. If code and the bible disagree, raise it with the team.

This model and the memory engine are the core of our invention. The memory engine is the GI's brain. This model is the GI's voice: a small model that speaks English and French like a curious young learner and is ignorant by construction. It knows almost nothing about the world except everyday child language, so everything it says about school subjects must come from the memory the child built.

## What it does and does not do
- Does: turn recalled memory items, the conversation and a mode into a short, warm, child-like utterance, in English or French.
- Does not: extract claims from child speech, judge truth, or hold knowledge. Those stay with capable models (extract, judge) and the memory engine.
- It does not emit memory ids. Citation is done after generation by the verifier, which aligns each sentence to the recalled items. This keeps the output format simple enough for a small model.

## Model
- Decoder-only transformer built from scratch with Hugging Face transformers (LlamaConfig: RMSNorm, RoPE, SwiGLU), so it can later be exported to ONNX or GGUF for phones.
- Sizes to train and compare: about 20M, 60M and 150M parameters. Context 1024 tokens.
- Our own SentencePiece BPE tokenizer trained on the bilingual corpus, French accents preserved. Vocabulary 8k for models up to 20M parameters, 16k above.
- Code: models/voice/ (data, tokenizer, train, finetune, eval, serve). Configs in YAML, seeds fixed, every run logged.

## Stage 1: the knowledge-poor bilingual corpus (models/voice/data/)
Target: 50 to 100 million words in total, roughly half English and half French, the amount of language a child hears.
Sources, each recorded in data/manifest.yaml with licence, size and filters applied:
1. BabyLM corpora (English, child-directed speech, dialogue, children's stories).
2. BabyBabelLM developmentally plausible data. Check what French data it includes and its licence.
3. CHILDES transcripts in English and French. Follow TalkBank's terms of use and citation rules.
4. Public-domain children's stories in English and French (for example Project Gutenberg).
5. Our own written child dialogues and stories, by the team.
6. Synthetic stories only from open-weight models whose licence allows training on their outputs (for example Mistral-Small-24B-Instruct-2501, Apache 2.0), self-hosted by us. Record the model, licence and prompts in the manifest.

Ignorance by construction (models/voice/data/filter.py). Remove school knowledge from the corpus:
- Build a block lexicon from every content pack's concept labels, descriptions, answers and misconception statements, in both languages, plus general subject lexicons (science, maths facts, geography, history, named people and places).
- Drop any passage that states a subject fact (a block term inside a factual sentence). Keep everyday mentions where no fact is taught ("we watered the garden") only if they pass the knowledge audit below.
- Drop arithmetic facts and number statements beyond simple counting in stories.
- Remove toxic, violent or adult content and personal data.
Using packs to filter training data removes knowledge from the voice. It never puts pack content into GI speech, so it respects the two-minds rule. Pack contents must never appear in training targets.

## Stage 2: pretraining (models/voice/train.py)
- Next-token prediction on the filtered corpus. Track perplexity on held-out English and French child speech.
- Train the three sizes. Keep the best checkpoint per size.

## Stage 3: the knowledge audit (models/voice/eval/audit.py)
Ask the base model every pack question, every probe_untaught item and 200 general world-knowledge questions, in English and French, as plain prompts.
- knowledge_score: share answered correctly, graded by the judge role. Target: no better than a no-knowledge baseline. If it is higher, find which sources leaked the knowledge, filter them and retrain.
This audit is a core result for Paper 1: it shows the voice is ignorant by construction, not by instruction.

## Stage 4: dialogue fine-tune (models/voice/finetune.py)
Train the model to speak from memory. Each example: input = mode + language + age band + recalled items (with CLEAR or FUZZY flags) + last turns; target = the GI utterance.
Example types, 50k to 200k in total, balanced across English and French:
- answer from CLEAR items; hedge with FUZZY items
- reason from two items to a conclusion, including wrong conclusions from wrong memory
- ask "why" and "what if" questions about a taught item
- try a problem using taught rules and show the thinking
- not_taught fallback when nothing relevant is recalled
- react and celebrate
Build examples from templates over the teacher scripts' claims and new synthetic claims on many everyday topics, so the skill of using memory is learned, not the content. Hold out every content pack's claims from fine-tuning data used for evaluation.

## Stage 5: plug in and compare
- gi_engine/llm.py gets a voice backend setting: GI_VOICE_BACKEND = anthropic | local. The local backend serves the model with the same generate interface. Verification runs unchanged.
- sim-eval runs with --voice-backend local and --voice-backend anthropic on the same seeds and writes a comparison table: leakage_rate, verifier_block_rate, faithfulness_wrong, accuracy_by_day, latency p50 and p95, cost per turn.

## Evaluation targets (initial, revise with evidence)
- knowledge_score not better than the no-knowledge baseline
- leakage_rate in sim-eval lower than the anthropic voice backend
- verifier_block_rate under 0.15
- fluency: in a blind review of 100 English and 100 French turns, team reviewers rate at least 80 percent natural for a young child
- latency p50 under 300 ms per turn on one server GPU

## Rules
- Every data source and filter decision goes in data/manifest.yaml. No unlicensed data.
- Training data rule: no output from proprietary APIs (OpenAI, Anthropic, Mistral API or any other hosted model) in any training data, whatever the dataset's own licence says. Only public domain, permissive open licences, or open-weight models whose licence allows it. Excluded so far: SimpleStories (gpt-4o-mini), LeCarnet (Mistral API). See docs/voice-licences.md.
- Fixed seeds, saved configs and a model card for every released checkpoint.
- Never train on real children's data until consent flows exist and the team decides to.
- Keep this repository private until the team has decided on patents and publication.
