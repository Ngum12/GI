# Architecture and decisions

## The two minds
- GI mind: memory items built only from the child's teaching. Feeds GI speech.
- System mind: content packs (concepts, misconceptions, questions, answer keys) and truth annotations (system judgement of each memory item). Feeds assessment, parent and teacher views, research. Never feeds GI speech or GI memory.

## Components
| Component | Module | Phase |
|---|---|---|
| LLM wrapper (roles, logging, retries, cost) | gi_engine/llm.py | 1 |
| Event log (append-only) | gi_engine/events.py | 1 |
| Store interface (memory, annotations, events) | gi_engine/store/ | 1 |
| Memory engine (FSRS state, links, recall sampling, consolidation, reconsolidation) | gi_engine/memory/ | 1 |
| Teaching extraction (GI side) | gi_engine/extraction/ | 1 |
| Truth judge (system side) | gi_engine/truth/ | 1 |
| GI voice and verifier | gi_engine/voice/ | 1 |
| Content packs (schema, loader, validator) | gi_engine/packs/ | 1 |
| Simulation harness and metrics | gi_engine/sim/ | 1 |
| Our own GI voice model (corpus, tokenizer, training, audit, fine-tune, local backend) | models/voice/ | 1B, in parallel with 1 |
| Questioning policy and session state machine | gi_engine/session/ | 2 |
| Assessment engine (GI quiz, child quiz, prediction task) | gi_engine/assess/ | 2 |
| Per-child forgetting calibration | gi_engine/memory/calibrate.py | 2 |
| API (FastAPI, websockets for streaming) and Postgres store | api/ | 3 |
| Speech in and out | api/speech/ | 3 |
| Web app for children | web/ | 3 |
| Board tool kit framework (maths first), character animation, garden | web/ | 4 |
| Parent view, safety filters, consent, analytics, deployment | api/, web/ | 5 |

## Decisions (December 2026)
1. Stack: Python 3.12 + FastAPI + Postgres (SQLAlchemy 2, Alembic) for the backend; React + TypeScript + Vite for the web app. Reason: the engine, FSRS maths and ML work are Python-native; memory items, concept graphs and research logs are relational.
2. Our own model and the API: the GI's voice will be our own small, knowledge-poor bilingual model (phase 1B, own-voice-model skill), selected with GI_VOICE_BACKEND = local. Until it is ready, and afterwards as the comparison baseline, the voice can run on the Anthropic API (GI_VOICE_BACKEND = anthropic). Extraction and judging need a capable model and use the Anthropic API behind `gi_engine/llm.py`; later they may move to an open model we host. Role to model mapping by env var:
   - GI_MODEL_EXTRACT = claude-sonnet-5-5 (extraction quality matters most)
   - GI_MODEL_JUDGE = claude-sonnet-5-5
   - GI_MODEL_VOICE = claude-haiku-5-5 (speed: target about 1 second per GI turn)
   - GI_MODEL_VERIFY = claude-haiku-5-5
   Set a monthly spend limit in the Anthropic Console before running simulations. The wrapper records tokens per call so sim-eval can report cost per child turn.
3. Voice (phase 3): open-source first. Listening: faster-whisper (English and French, self-hostable). Speaking: Piper TTS with one English and one French child-friendly voice. Re-evaluate against paid services in phase 3 on two measures only: word error rate on child speech and end-to-end latency.
4. Content: first packs are `math.fractions.intro` and `science.plants.needs`, both bilingual. Curriculum and grade mappings (Rwanda CBC first) are data fields in each pack.
5. The child's memory scale (2026-12-12): a child's memory is treated as an adult's at half strength (`CHILD_STABILITY_SCALE = 0.5` until per-child calibration in phase 2). FSRS reviews the unscaled strength (stored stability / scale), so it judges each review's gain as it would for an adult, and its result is scaled once. Same-day successful recalls then give FSRS's small short-term gain (never a loss), and spaced recalls the full gain. Before this, the scale was applied again on every review, compounding (`STABILITY_SCALE_MODE = "compound"`, kept only to replay runs recorded before it; see `content/sim/findings.yaml`, `stability_scale_compounding`).

## Phases
1. Engine and simulation, no UI. Exit: sim-eval targets met (see sim-eval skill).
1B. In parallel: our own voice model. Exit: knowledge audit passed and sim-eval comparison against the API voice written (see own-voice-model skill).
2. Questioning policy, session state machine, assessment, calibration.
3. API, Postgres, streaming voice, minimal child web app.
4. Board tool kits, animated character, garden.
5. Parent view, safety, consent, analytics, deployment, first pilot.

## To-do
- French content pack: the child app's French topic card has no pack yet (`french: null` in content/app/topics.yaml), so Pip never runs a check while a child teaches French. Write a French-language pack, then point the topic at it.
