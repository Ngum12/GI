---
name: verify
description: Run the project's checks before every commit - lint, tests and content pack validation.
---

# Verify

Run in order and stop at the first failure:
1. ruff check .
2. pytest -q
3. python -m gi_engine.packs validate content/packs

All three must pass before committing. Fix the cause, never weaken a test or a validation rule to make it pass. Tests must not call the network; if one does, make it use a fixture.
