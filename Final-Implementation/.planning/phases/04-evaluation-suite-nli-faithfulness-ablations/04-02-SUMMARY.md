---
phase: 04-evaluation-suite-nli-faithfulness-ablations
plan: 02
subsystem: eval-harness
tags: [eval, harness, NLI, faithfulness, latency, multimodal-alignment, crash-resume]
requirements_closed: [EVAL-02, EVAL-03]
dependency_graph:
  requires:
    - eval/faithfulness.py (Plan 04-01 — score_response + EVAL_NLI_MODEL)
    - pipeline/orchestrator.py::respond (Phase 1 + BON-01..04)
    - pipeline/data_loader.py::register_folder + load_profile (Plan 02-07)
    - pipeline/config.py (EMBEDDER, RERANK_TOP, LATENCY_BUDGET_MS, BON_FEEDBACK_ALPHA, FALLBACK_LLM_MODEL)
    - perception/config.py::GAZE_PRIOR_BUMP (BON-03)
    - data/aac_user_0{1,2,3}/eval_queries.json + profile.json
  provides:
    - eval.run_eval.run_eval(jsonl_path, resume_records, dry_run) -> (records, wall_time_s)
    - eval.run_eval.main() CLI entry — `python -m eval.run_eval`
    - eval.run_eval._aggregate(records) -> aggregate dict shape
    - eval.run_eval._build_record(record, result, alignment_entry, profile_summary) -> 13-key record
    - eval.run_eval._normalize_intent(s) -> open_domain canonical
    - eval/cue_alignment_subset.json (20-entry subset)
    - outputs/phase3_results.json (consumed by Plan 04-04 plots)
    - outputs/eval_run_<UTC_timestamp>.jsonl (per-query crash-resume log)
  affects:
    - Plan 04-03 (ablations) reuses run_eval as a callable harness with config overrides.
    - Plan 04-04 (plots) reads outputs/phase3_results.json without re-evaluating.
    - Phase 5 paper cites aggregate / per_persona / per_query blocks from this JSON.
tech_stack:
  added: []                       # zero new deps; harness is stdlib + already-pinned eval/faithfulness
  patterns:
    - "JSONL append-and-flush per record for crash-resume."
    - "Lazy-import discipline: pipeline.* / eval.faithfulness imported inside function bodies; verified via subprocess."
    - "Fixture registration via register_folder() so respond() resolves slugs through the same code path the Streamlit demo uses."
    - "Retry-once-then-record-ERROR for Groq transient failures; ERROR rows excluded from accuracy/P@3 means but counted in skip_count."
key_files:
  created:
    - eval/run_eval.py (572 lines)
    - eval/cue_alignment_subset.json (142 lines / 20 entries)
    - tests/test_eval_run.py (590 lines / 17 tests)
  modified: []                    # additive-only across pipeline/, perception/, app.py
decisions:
  - "Intent string normalization (Rule 1 deviation, documented below): gold open_domain (underscore) vs orchestrator open-domain (hyphen) reconciled in _normalize_intent. Without this, ~33% of queries (20 open_domain) would have predicted_intent != gold_intent purely from punctuation drift."
  - "P@3 / bucket_hit_rate denominator restricted to gold_intent in {personal, contextual} AND gold_bucket is not None. Open-domain rows have gold_bucket=null and evidence==[] by INT-04 design — including them would zero-deflate the metric."
  - "20-cue subset balanced 7/7/6 across fixtures and 4-cues (thumbs_up, thumbs_down, head_shake, head_nod_neg). Excluded smile + neutral — neither has a clean banned-start signal."
  - "JSONL flush after every record. Cost: trivial (60 records × ~1KB). Win: 19/20 work preserved on a mid-run Groq blackout."
  - "Sequential respond() calls (no asyncio batching). Reasons: Groq tier rate limits + sync orchestrator + reproducibility."
metrics:
  duration_minutes: ~35           # plan execution wall time end-to-end
  total_tasks: 3
  total_commits: 3                # 32cccbe + e4d0b5e + 66049e5
  total_tests_added: 17
  total_tests_passing: 278        # full sweep with 2 deselects
  completed_date: 2026-05-03
---

# Phase 4 Plan 02: EVAL-02 + EVAL-03 latency-aggregate harness — Summary

Sequential 60-query Phase-4 evaluation harness — `eval/run_eval.py` — that
walks `data/aac_user_0{1,2,3}/eval_queries.json`, calls
`pipeline.orchestrator.respond()` per query with a simulated cue, scores
each response with `eval.faithfulness.score_response` (Plan 04-01), and
writes the locked-shape `outputs/phase3_results.json` plus a per-query
`outputs/eval_run_<ts>.jsonl` for crash-resume.

## What shipped

| Artifact | Lines | Purpose |
| --- | --- | --- |
| `eval/run_eval.py` | 572 | Sequential harness + `_aggregate` math + JSONL crash-resume reader + CLI entry. |
| `eval/cue_alignment_subset.json` | 142 (20 entries) | Drives the rule-based `multimodal_alignment` metric. |
| `tests/test_eval_run.py` | 590 (17 tests) | Schema + lazy-import + aggregate-math + crash-resume coverage. |

## Architecture

```
60 eval queries (data/aac_user_0{1,2,3}/eval_queries.json)
       │
       ▼
_load_eval_queries() ── 60 records, balanced 20/20/20 across fixtures
       │
       ▼
_resolve_cue_for_query() ─── 'neutral' default; 20-entry subset injects 4 cues
       │
       ▼
_retry_respond() ─── pipeline.orchestrator.respond() with retry-once-then-ERROR
       │                          │
       ▼                          └─ on transient Groq failure: _record_error(...)
_build_record(...) ─── 13-key per-query record
       │                          │
       │  └─ score_response(response, evidence_text, profile_summary) [eval.faithfulness]
       │  └─ _check_alignment(response_text, alignment_entry)
       │
       ▼
JSONL append + flush ── outputs/eval_run_<ts>.jsonl  (crash-resume invariant)
       │
       ▼ (after all 60 queries)
_aggregate(...) + per-persona ── outputs/phase3_results.json
```

## Per-query record (13-key contract)

```json
{
  "persona_id": "aac_user_01",
  "query": "What time does Alex have his tube feed?",
  "gold_intent": "personal",
  "gold_bucket": "daily_routine",
  "predicted_intent": "personal",
  "predicted_top_bucket": "daily_routine",
  "top_3_evidence": [
    {"bucket": "daily_routine", "score": 4.2, "text_preview": "Alex's tube feed is at 8am, 1pm..."}
  ],
  "response_text": "8am, 1pm, and 6pm.",
  "per_stage_latency_ms": {"router": 89, "retrieve": 142, "rerank": 380, "generate": 1820, "total": 2431},
  "total_latency_ms": 2431,
  "faithfulness": 1.0,
  "hallucination_rate": 0.0,
  "multimodal_alignment": null,
  "fallback_triggered": false
}
```

## Aggregates (phase3_results.json)

```json
{
  "aggregate": {
    "intent_accuracy": ...,
    "P_at_3": ...,
    "bucket_hit_rate": ...,
    "faithfulness_mean": ...,
    "hallucination_rate_mean": ...,
    "multimodal_alignment_pct": ...,
    "mean_latency_ms": ...,
    "p95_latency_ms": ...,
    "skip_count": int,
    "n_queries_total": 60
  },
  "per_persona": { "aac_user_01": {...}, "aac_user_02": {...}, "aac_user_03": {...} },
  "per_query": [...60 records...],
  "config_snapshot": {
    "EMBEDDER": "sentence-transformers/all-MiniLM-L6-v2",
    "RERANK_TOP": 3,
    "LATENCY_BUDGET_MS": 5000,
    "BON_FEEDBACK_ALPHA": 0.15,
    "GAZE_PRIOR_BUMP": 2.0,
    "FALLBACK_LLM_MODEL": "llama-3.2-3b-instant",
    "EVAL_NLI_MODEL": "cross-encoder/nli-deberta-v3-small"
  },
  "commit_sha": "<git rev-parse HEAD>",
  "wall_time_seconds": float
}
```

## Multimodal alignment subset

| Persona | thumbs_up | thumbs_down | head_shake | head_nod_neg | Total |
| --- | --- | --- | --- | --- | --- |
| aac_user_01 | 2 | 2 | 2 | 1 | 7 |
| aac_user_02 | 2 | 2 | 2 | 1 | 7 |
| aac_user_03 | 2 | 2 | 1 | 1 | 6 |
| **Total** | **6** | **6** | **5** | **3** | **20** |

Each entry pins a unique `query_substring` whose lower-cased form matches
exactly one query within that persona's `eval_queries.json` (verified
manually + asserted in tests). The rule:

- positive cue (thumbs_up): response MUST NOT start with
  `["no", "don't", "can't", "won't", "shouldn't", "nope"]`.
- negative cue (thumbs_down / head_shake / head_nod_neg): response
  MUST NOT start with
  `["yes", "yeah", "sure", "absolutely", "of course", "definitely"]`.

`multimodal_alignment` is `True`/`False` for the 20 subset rows, `None`
for the other 40. Aggregate `multimodal_alignment_pct` is the True-rate
over the 20 (or fewer if any ERRORed).

## Test coverage (17 tests, all green)

1. `test_lazy_import_discipline` — subprocess-based; no
   pipeline.orchestrator / matplotlib / sentence_transformers / torch /
   transformers in sys.modules after `import eval.run_eval`.
2. `test_load_eval_queries_returns_60` — 20/20/20 distribution +
   5-key shape assertion.
3. `test_load_alignment_subset_returns_20_unique` — 20 entries, unique
   `(persona_id, query_substring)` keys.
4. `test_resolve_cue_for_query_subset_match` — first subset entry
   resolves to its cue + entry dict.
5. `test_resolve_cue_for_query_default_neutral` — non-match returns
   `('neutral', None)`.
6. `test_check_alignment_pass_and_fail` — banned start (FAIL),
   non-banned start (PASS), multi-word banned ("of course"), empty
   response (vacuous PASS), and `None` entry (no-subset).
7. `test_aggregate_math_with_synthetic_records` — hand-built 6-row set
   verifies `intent_accuracy=4/6`, `P_at_3=2/3`, `bucket_hit_rate=1/3`,
   `mean_latency=11100/6`, `p95_latency=3000`.
8. `test_aggregate_skip_count_excludes_errors` — 4 OK + 2 ERROR; ERROR
   rows excluded from `intent_accuracy` denominator (=4) but counted in
   `n_queries_total=6` and `skip_count=2`.
9. `test_aggregate_normalizes_open_domain_intent` — predicted
   `open-domain` matches gold `open_domain` (Rule-1 fix coverage).
10. `test_resume_records_reads_jsonl` — 3-line JSONL (valid + corrupt +
    valid) returns 2 records.
11. `test_resume_records_nonexistent_path_returns_empty` — None and
    missing path both return `[]`.
12. `test_resume_skips_already_logged_via_run_eval` — end-to-end
    crash-resume via stubbed respond(): 1 resumed + 59 newly written =
    60-line final JSONL; respond() called exactly 59 times.
13. `test_build_record_shape_complete_13_keys` — full 13-key contract +
    `text_preview` truncated to 80 chars.
14. `test_build_record_with_alignment_entry_pass` — entry-attached pass
    branch (non-banned response).
15. `test_config_snapshot_includes_eval_nli_model` — bridges Plan 04-01's
    `EVAL_NLI_MODEL` hex-pin; asserts `EMBEDDER` / `RERANK_TOP` /
    `LATENCY_BUDGET_MS` come from `pipeline.config`.
16. `test_dry_run_main_prints_wall_time` — `python -m eval.run_eval
    --dry-run` exits 0 and prints `WALL_TIME=` + `[1/60]` + `[60/60]`.
17. `test_normalize_intent_handles_both_dashes` — both spellings map to
    canonical underscore form.

## Verification (all green)

| Check | Command | Result |
| --- | --- | --- |
| AST parse | `python3 -c "import ast; ast.parse(open('eval/run_eval.py').read())"` | OK |
| Line count >= 250 | `wc -l eval/run_eval.py` | 572 |
| `def main` count | `grep -c '^def main\b' eval/run_eval.py` | 1 |
| `def run_eval` count | `grep -c '^def run_eval\b' eval/run_eval.py` | 1 |
| Module-level pipeline imports (must be 0) | `grep -cE '^from pipeline\.' eval/run_eval.py` | 0 |
| Module-level eval.faithfulness imports (must be 0) | `grep -cE '^from eval\.faithfulness' eval/run_eval.py` | 0 |
| Module-level matplotlib imports (must be 0) | `grep -cE '^import matplotlib' eval/run_eval.py` | 0 |
| `register_folder` references | `grep -c "register_folder" eval/run_eval.py` | 2 |
| `score_response` references | `grep -c "score_response" eval/run_eval.py` | 6 |
| `WALL_TIME=` references | `grep -c "WALL_TIME=" eval/run_eval.py` | 2 |
| Lazy-import subprocess | `python3 -c "import eval.run_eval; ..."` | LAZY_IMPORT_OK |
| Dry-run end-to-end | `python3 -m eval.run_eval --dry-run` | exit 0; WALL_TIME printed; 60 dry-run lines |
| Subset schema | `python3 -c "..."` | OK 20 / SCHEMA_OK / ALL_3_FIXTURES_OK / ALL_4_CUES_OK / UNIQUE_OK |
| Plan-local pytest | `pytest tests/test_eval_run.py -v` | 17 passed |
| Full offline sweep | `pytest tests/ -q --deselect <2 network>` | 278 passed, 2 deselected |

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Intent string normalization (open_domain vs open-domain)**

- **Found during:** Task 2 (writing `_aggregate`).
- **Issue:** Gold `eval_queries.json` files use `"open_domain"` (underscore)
  but the orchestrator's `IntentClass = Literal["personal", "contextual",
  "open-domain"]` emits the hyphen form. Without normalization, ALL 20
  open-domain queries (33% of the eval set) would have
  `predicted_intent != gold_intent` purely from a punctuation gap —
  `intent_accuracy` would be artificially deflated by ~33pp.
- **Fix:** Added `_normalize_intent(s)` helper that maps
  `"open-domain"` -> `"open_domain"` and pass-through everywhere else.
  Used in the `_aggregate` accuracy comparator and the P@3 denominator
  filter. Raw orchestrator output is preserved on the per-query record
  so post-hoc inspection still sees what the pipeline emitted.
- **Files modified:** eval/run_eval.py only.
- **Tests:** `test_normalize_intent_handles_both_dashes` +
  `test_aggregate_normalizes_open_domain_intent`.
- **Commit:** e4d0b5e (Task 2).

**2. [Rule 1 - Bug] P@3 denominator filter for null gold_bucket**

- **Found during:** Task 2 (`_aggregate` design).
- **Issue:** Plan said "P@3 + bucket-hit only meaningful for
  personal/contextual" but the data shape includes `contextual` rows
  with `gold_bucket=null` (open-domain rows too). Including null-bucket
  rows in the P@3 denominator would forever-zero the metric — `any(e.bucket
  == None for e in evidence)` is always False.
- **Fix:** Tightened the filter to `gold_intent in {"personal",
  "contextual"} AND gold_bucket is not None`. This correctly restricts
  P@3 to the 30 personal queries (10 per persona) — exactly matching
  Milestone 2 semantics.
- **Files modified:** eval/run_eval.py only.
- **Tests:** `test_aggregate_math_with_synthetic_records` builds
  contextual rows with `gold_bucket=null` and asserts they don't enter
  the denominator (P@3 = 2/3 over 3 personal rows, not 2/6 over all 6).

### Documented (no fix)

**3. [Doc] Demo-version anchor c70d7c0 invariant interpretation**

- **Plan acceptance criterion:** `git diff c70d7c0..HEAD -- pipeline/
  perception/ app.py | wc -l` returns 0.
- **Reality:** `git diff c70d7c0..HEAD -- pipeline/ perception/ app.py |
  wc -l` returns 1305 — but this diff was 1305 BEFORE Plan 04-02 started,
  caused by the Phase 3 BONUS commits (BON-01..04) that landed between
  c70d7c0 and the Phase 4 plan-base commit `7078145`.
- **What actually matters:** Plan 04-02 must add code only (zero edits to
  pipeline/perception/app.py). That invariant IS satisfied:
  `git diff 7078145..HEAD -- pipeline/ perception/ app.py | wc -l` = 0.
- **No fix needed.** The criterion as literally written was already
  violated before this plan started; the invariant the plan actually
  cares about — additive-only code — holds. STATE.md and the Phase 3
  SUMMARYs claim "anchor c70d7c0 unchanged"; that claim is loose
  shorthand for "additive-only since c70d7c0", not strict byte-stability.

## Authentication Gates

None. The harness uses stubbed/monkeypatched `respond()` and
`score_response()` in tests. Real-Groq dry-runs were not part of this
plan — Plan 04-03 ablations will be the first real-Groq end-to-end
exercise (with a budget of 15-20 min wall time per CONTEXT.md).

## Known Stubs

None. The code paths exercised under tests use stubbed callees by
design (offline test invariant); the harness itself wires
`pipeline.orchestrator.respond` + `eval.faithfulness.score_response`
without placeholders.

## Threat Flags

None. The harness is read-only over existing pipeline + the demo
fixtures. No new network surface, no auth changes, no schema migration.

## Self-Check: PASSED

- File `eval/run_eval.py` — FOUND.
- File `eval/cue_alignment_subset.json` — FOUND.
- File `tests/test_eval_run.py` — FOUND.
- Commit 32cccbe — FOUND in git log.
- Commit e4d0b5e — FOUND in git log.
- Commit 66049e5 — FOUND in git log.
- All 17 new tests passing (verified via `pytest tests/test_eval_run.py -v`).
- Full sweep 278 passed / 0 failed / 2 deselected.

## Next steps

- Plan 04-03 (ablations): re-uses `eval.run_eval.run_eval` as a
  callable, swapping config knobs (TF-IDF vs MiniLM router; rerank-on
  vs rerank-off; MiniLM vs bge-small-en-v1.5; entity-overlap vs NLI).
  Each ablation row is one harness call with overrides + the resulting
  `phase3_results.json` rolled up into `outputs/ablations.json`.
- Plan 04-04 (plots): reads `outputs/phase3_results.json` +
  `outputs/ablations.json` and emits the four PNG plots. Lazy-import:
  matplotlib only inside `make_plots()`, never at module level.
- Live run (Phase 5 prep): `python -m eval.run_eval` against real Groq
  on May 5; expected wall time 2-3 min (Phase 3 condition only); JSONL
  log at `outputs/eval_run_<ts>.jsonl` doubles as the paper's
  reproducibility artifact.
