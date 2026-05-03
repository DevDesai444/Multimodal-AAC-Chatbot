# Phase 2 — Deferred Items (out-of-scope discoveries)

Per the deviation-rules scope-boundary clause: items here were noticed
during plan execution but were NOT caused by the plan's changes and are
therefore deferred. The orchestrator / next phase owns triage.

## Pre-existing failures in this worktree

### chroma_db not built in worktree (discovered during Plan 02-04)

**When**: 2026-05-03, during Plan 02-04 (`pipeline/bucket_classifier.py`) execution.

**Symptom**: `pytest tests/test_pipeline_smoke.py -q --smoke-offline` reports
2 failures even on the pre-Plan-02-04 baseline (`58ea194`):

- `test_personal_bucket_hit_rate` -> `FileNotFoundError: chroma_db not built for persona aac_user_01 at .../Final-Implementation/chroma_db/aac_user_01`
- `test_latency_under_budget` -> same `FileNotFoundError`

**Cause**: The worktree was created without a populated `./chroma_db/`. The
fix is one command: `python -m pipeline.retrieval --ingest`. The Phase 1
smoke tests that exercise retrieval depend on the persisted ChromaDB
collections existing, which they do in main `Final-Implementation/` but
not here.

**Why deferred**: Pre-existing condition, unrelated to Plan 02-04's
changes (the `bucket_classifier.py` module + its dedicated test file).
All other smoke tests (`test_open_domain_bypass`, `test_respond_shape[*]`)
still pass after Plan 02-04 changes. Building ChromaDB inside this
worktree would be wasted work — the orchestrator merges the worktree back
to main where the persisted DB already exists.

**Owner**: Orchestrator / merger of Wave 1 worktrees.
