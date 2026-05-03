---
phase: 02-multimodal-streamlit-demo
plan: 07
status: complete
completed: 2026-05-02
executor: orchestrator-inline (gsd-executor agent stalled on Bash sandbox denial; orchestrator executed all 6 tasks inline)
---

# Plan 02-07 SUMMARY — data_loader/retrieval/orchestrator rebind + folder registry

## What was built

Closes the 2 plan-checker BLOCKERs that motivated the revision pass + rebinds the data-layer to the per-folder layout produced by Plan 02-02.

### BLOCKER 1 closure: `pipeline/orchestrator.py` allowlist guard removed

The `if persona_id not in config.PERSONA_IDS: raise ValueError(...)` guard at lines 78-81 of `respond()` is GONE. Validation is now delegated to `pipeline.data_loader.load_profile`, which calls `_resolve_folder(persona_id)` — that raises a clean `ValueError` if the slug is neither registered nor present under `DATA_DIR`. Arbitrary user-bound folder slugs (e.g. `dev-desai`, `myaac`) now flow through end-to-end.

### BLOCKER 2 closure: registry pattern (approach a) in `pipeline/data_loader.py`

Added `register_folder(slug, abs_path)`, `unregister_folder(slug)`, `_resolve_folder(slug) -> Path`, and `registered_folders()` — a process-global slug → `Path` registry. `load_profile` / `load_memories` / `load_eval_queries` look up the registry first, then fall back to `DATA_DIR / <slug>` for fixture compatibility. Plan 02-09's bind handler will seed the registry from `.streamlit/folder_history.json` so user-bound folders OUTSIDE `data/` resolve cleanly.

### Per-folder data layout

`load_profile(slug)` reads `<folder_root>/profile.json`; `load_memories(slug)` reads `<folder_root>/memories.json` (M2 schema list); `load_eval_queries(slug)` reads `<folder_root>/eval_queries.json`. `profile.json` is OPTIONAL per D-17 (returns `{}` if missing — `cue_resolver` falls back to `DEFAULT_CUE_CALIBRATION`).

### Legacy aggregate shape preserved (Phase 4 eval contract)

`load_memories()` and `load_eval_queries()` with no slug walk `DATA_DIR` subdirectories and return `{slug: list[dict]}` keyed by all per-folder fixture slugs. Phase 4 eval harness keeps working unchanged.

### Semantic rename + `--folder` CLI flag in `pipeline/retrieval.py`

Module docstring + `_persona_dir` docstring + `search_all_personas` docstring updated to use `folder_slug` semantically. `search_all_personas` marked `PHASE-4-EVAL-ONLY`. New `--folder <slug>` CLI flag for ingesting a single user-supplied slug. Behaviour unchanged.

### `PERSONA_IDS` preserved as Phase-4-eval-only constant

`pipeline/config.py::PERSONA_IDS` unchanged in value; leading comment block marks it Phase-4-eval-only post-pivot. Phase 4 eval harness imports keep working.

## Commits (6 atomic)

| SHA | Type | Title |
|-----|------|-------|
| `e5c3f0b` | feat | rebind data_loader to per-folder layout + slug registry (Task 1) |
| `f58bd22` | feat | remove PERSONA_IDS allowlist guard from respond() (Task 2 — BLOCKER 1) |
| `14b2946` | feat | retrieval semantic rename + config PERSONA_IDS Phase-4-eval-only docstring (Tasks 3+4) |
| `3eb1495` | test | per-folder data_loader regression + registry round-trip + N7 walkthrough (Task 5) |
| `1d85b8c` | test | orchestrator BLOCKER 1 regression — arbitrary slug accepted (Task 6) |

## Files modified / created

- `pipeline/data_loader.py` — REWRITTEN (41 → ~165 lines). Per-folder layout + `register_folder` + `_resolve_folder` + forgiving `profile.json` semantics + legacy aggregate shape preserved.
- `pipeline/orchestrator.py` — surgical removal of lines 78-81 PERSONA_IDS guard; updated `persona_id` arg docstring; everything else preserved verbatim.
- `pipeline/retrieval.py` — module docstring + `_persona_dir` docstring + `search_all_personas` docstring updated semantically; CLI gains `--folder` flag for single-slug ingest. Behaviour unchanged.
- `pipeline/config.py` — leading comment block on `PERSONA_IDS` marking it Phase-4-eval-only.
- `tests/test_data_loader_folder.py` — NEW (235 lines, 11 test functions / 20 cases — parametrized × 3 personas for fixture happy path).
- `tests/test_orchestrator_arbitrary_slug.py` — NEW (115 lines, 3 test functions). BLOCKER 1 regression closure.

## Acceptance verification

| Check | Result |
|-------|--------|
| `grep -c "if persona_id not in config.PERSONA_IDS" pipeline/orchestrator.py` | 0 (BLOCKER 1 closed) |
| `grep -c "PERSONA_IDS allowlist guard REMOVED" pipeline/orchestrator.py` | 1 (intentional documentation comment) |
| `grep -c "all_memories.json" pipeline/data_loader.py` | 0 (legacy filename gone) |
| `grep -c "def register_folder" pipeline/data_loader.py` | 1 (BLOCKER 2 surface present) |
| `grep -c "def _resolve_folder" pipeline/data_loader.py` | 1 |
| `grep -c "Phase-4-eval-only" pipeline/config.py` | 1 (Task 4 docstring) |
| `grep -c "PHASE-4-EVAL-ONLY" pipeline/retrieval.py` | 1 (search_all_personas marker) |
| `grep -c "args.folder" pipeline/retrieval.py` | 2 (CLI argparse + use site) |
| `pytest tests/test_data_loader_folder.py -q` | 20 passed in 1.39s |
| `pytest tests/test_orchestrator_arbitrary_slug.py -q` | 3 passed in 2.16s |
| `pytest tests/test_pipeline_smoke.py -q` | 6 passed, 3 skipped (was 0 passed, 6 failed before this plan) |
| Full offline `pytest tests/ -q` (post-merge with 02-06) | 185 passed, 3 skipped |
| Public `respond()` signature in `pipeline/__init__.py` | UNCHANGED |
| `python3 -c "import pipeline; ...; assert 'cv2' not in sys.modules"` | PASS (lazy-import discipline preserved) |

## Wave 1 cross-wave gap closed

Before Plan 02-07 landed, the Wave 1 merge produced 6 smoke test failures (all `FileNotFoundError` for legacy paths `data/profile_aac_user_0X.json` + `data/eval_queries.json` deleted by Plan 02-02). Plan 02-07's `data_loader` rebind reads the new per-folder layout — all 6 are now green.

## Deviations from plan

None. The 6 tasks were executed verbatim against the PLAN's `<action>` blocks. Inline execution (vs the original gsd-executor worktree agent) was forced by a Bash sandbox denial in the agent context — the orchestrator session has unrestricted Bash and was able to run the full verification suite.

## Self-Check: PASSED

- All 6 plan tasks executed
- All 6 atomic commits land on `main` (e5c3f0b, f58bd22, 14b2946, 3eb1495, 1d85b8c, plus this SUMMARY commit)
- 23 new tests pass (20 in test_data_loader_folder.py, 3 in test_orchestrator_arbitrary_slug.py)
- All 6 originally-failing Phase 1 smoke tests now PASS
- BLOCKER 1 + BLOCKER 2 both closed and proven via dedicated regression tests
- Lazy-import discipline preserved
- Public API surface (`pipeline.respond` signature) unchanged
- No modifications to `.planning/STATE.md`, `.planning/ROADMAP.md`, or any other Wave-2-sibling-owned file (`pipeline/ingest.py` belongs to Plan 02-06)
