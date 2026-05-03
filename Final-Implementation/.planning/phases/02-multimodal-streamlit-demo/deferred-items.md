# Phase 2 — Deferred Items (out-of-scope discoveries)

Per the deviation-rules scope-boundary clause: items here were noticed
during plan execution but were NOT caused by the plan's changes and are
therefore deferred. The orchestrator / next phase owns triage.

## Pre-existing failures in worktrees (Plans 02-03 + 02-04, independent)

### chroma_db not built in worktree

**When**: 2026-05-02, observed by Plans 02-03 and 02-04 (independent
parallel worktrees). Both reached the same conclusion separately.

**Symptom**: `pytest tests/test_pipeline_smoke.py -q` reports 2 failures
on the pre-Plan baseline (`58ea194`):

- `test_personal_bucket_hit_rate` → `FileNotFoundError: chroma_db not built for persona aac_user_01 at .../Final-Implementation/chroma_db/aac_user_01`
- `test_latency_under_budget` → same `FileNotFoundError`

**Cause**: The fresh worktrees were created without a populated
`./chroma_db/`. The persisted ChromaDB collections exist in main
`Final-Implementation/` but not in the spawned-from-58ea194 worktrees.
A trivial `python -m pipeline.retrieval --ingest` would fix the
worktree-local case, but is wasted work — the orchestrator merges back
to main where the persisted DB already exists.

The 4 passing smoke tests (`test_respond_shape` x 3 personas +
`test_open_domain_bypass`) cover the `cue_resolver.resolve_cue` and
`bucket_classifier.classify_chunk` consumer surfaces end-to-end and
remain green post-edit.

**Why deferred**:

- Pre-existing condition unrelated to Plan 02-03 or Plan 02-04 changes.
- Plan 02-06 (Wave 2) replaces the per-persona ingest path with a
  per-folder ingest pipeline that builds chroma_db at bind time anyway.
  After Wave 2 lands, the eval fixture folders can be re-ingested via
  `ingest_folder("data/aac_user_01")` etc. — this populates
  `./chroma_db/aac_user_01/` cleanly under the new layout.

**Owner**: Orchestrator (Wave 2 merge); Plan 02-06 (ingest
orchestration); Phase 4 eval harness.
