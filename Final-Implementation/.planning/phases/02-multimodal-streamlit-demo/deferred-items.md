
## From Plan 02-03 execution (parallel agent worktree)

Pre-existing baseline failures observed in this fresh worktree, NOT caused by the cue_resolver edit:

- `tests/test_pipeline_smoke.py::test_personal_bucket_hit_rate` — fails with `FileNotFoundError: chroma_db not built for persona aac_user_01`. The worktree's `chroma_db/` is empty; the smoke test requires `python -m pipeline.retrieval --ingest` to have been run.
- `tests/test_pipeline_smoke.py::test_latency_under_budget` — same root cause.

Both failures reproduce against the PRE-edit baseline (HEAD before this plan's commits). Out of scope for Plan 02-03 per the executor's SCOPE BOUNDARY rule. The 4 passing smoke tests (`test_respond_shape` x 3 personas + `test_open_domain_bypass`) cover the `cue_resolver.resolve_cue` consumer surface end-to-end and remain green post-edit.

Suggested fix path (for whichever plan owns the demo dry-run / chroma_db init): run `python -m pipeline.retrieval --ingest` once after the per-folder fixture migration lands so the worktree's `chroma_db/` is populated before the smoke is re-run.
