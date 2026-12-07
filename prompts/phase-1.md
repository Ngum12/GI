Build phase 1 of Project GI: the engine and the simulation harness. No UI, no API, no database.

Read CLAUDE.md and docs/architecture.md, then the skills memory-engine, teaching-extraction, grounded-answering, content-pack and sim-eval before writing code for each part.

Before step 1: add a .gitattributes file containing "* text=auto eol=lf" and commit it (skip if it is already committed).

Build in this order, with tests for each step before moving on. Commit after each of the seven steps with a clear message describing that step. After step 4 (memory) and after step 6 (voice), stop and show the test results, and wait for approval before continuing.
1. Project setup: pyproject (Python 3.12, pydantic, fsrs, anthropic, pyyaml, rank-bm25, pytest, ruff), gi_engine package, fake clock, seeded rng, event log, Store interface with in-memory and JSON-file implementations.
2. gi_engine/llm.py: role-based wrapper (extract, judge, voice, verify), models from env, JSON-schema outputs, retries, token and latency logging, record and replay modes for tests and sim.
3. gi_engine/packs: schema, loader, `python -m gi_engine.packs validate content/packs`. Both packs in content/packs must validate.
4. gi_engine/memory: per memory-engine skill.
5. gi_engine/extraction and gi_engine/truth: per teaching-extraction skill. Use examples.md as test fixtures.
6. gi_engine/voice: generate and verify per grounded-answering skill, behind a voice backend interface (anthropic now; our own local model plugs in from phase 1B), including the sentence alignment step the local backend needs. Locale strings from content/locales.
7. gi_engine/sim: per sim-eval skill, using the teacher scripts in content/sim.

Done when:
- ruff check . and pytest -q pass with no network calls in tests
- both packs validate
- `python -m gi_engine.sim run --pack math.fractions.intro --teachers all --seed 7` and the same for science.plants.needs produce reports/<timestamp>/report.md with every metric in the sim-eval skill
- report.md states plainly which phase 1 targets were met and which were missed

Do not tune thresholds or tests to make targets pass. Do not add features from later phases.
