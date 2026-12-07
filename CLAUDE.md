# Project GI (working brand: Keyoŋe)

Children aged 6 to 11 teach a GI (Grown Intelligence): an agent that starts knowing nothing, learns only from its child, forgets like a brain, and is assessed in the child's place. Architecture and decisions: docs/architecture.md.

## Our invention
Two parts of this system are ours and are the heart of the invention: the brain (the memory engine) and the voice (our own small, knowledge-poor English and French model). Build them with the most care in the project. Never replace either with a third-party service. API models are used only for extraction, judging and as a temporary voice baseline to compare ours against.

## Stack
- Python 3.12, Pydantic v2, pytest, ruff. Engine package: `gi_engine/`.
- Phase 1 storage: the `Store` interface with in-memory and JSON-file implementations. Postgres (SQLAlchemy 2 + Alembic) arrives in phase 3 behind the same interface.
- Phase 3+: FastAPI backend, React + TypeScript + Vite mobile-first web app.
- LLM: Anthropic API, called only through `gi_engine/llm.py`. Model per role comes from env vars (see docs/architecture.md).

## Non-negotiable rules
1. Two minds. The GI's mind (memory items) and the system's mind (content packs, truth annotations, answer keys) never mix. Nothing from a pack, a truth annotation or an answer key may enter a prompt that produces GI speech or GI memory.
2. Faithful, not correct. The GI stores what the child taught, mistakes included. Extraction and memory never correct the child.
3. Grounded speech. Every claim sentence the GI says cites memory item ids and passes the verifier. Otherwise the GI says it was not taught that.
4. No country, curriculum or grade logic in code. These live in content packs and locale files as data.
5. Subject-agnostic engine. Subject-specific material lives in packs (later also in board tool kits), never in engine code.
6. One LLM wrapper. No direct SDK calls outside `llm.py`. Every call logs role, model, input and output tokens, latency.
7. Deterministic tests. Randomness uses an injected seeded RNG; time uses an injected clock. Unit tests never hit the network: use recorded fixtures or fakes.
8. Append-only event log for every teach, recall, consolidation, correction, quiz answer and LLM call. Research depends on it.
9. English and French from day one. Child-facing text comes from locale files or packs, never hard-coded strings.
10. No real child data before phase 5 consent flows exist. Phases 1 to 4 use simulation and team testers only.

## Skills (read the relevant one before touching that component)
memory-engine, own-voice-model, teaching-extraction, grounded-answering, content-pack, sim-eval, verify.

## Style
Small modules, type hints everywhere, docstrings only where the logic is not obvious. Constants in config modules, not inline. Do not add markdown docs unless asked.
