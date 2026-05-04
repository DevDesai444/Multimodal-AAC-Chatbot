---
phase: 04-evaluation-suite-nli-faithfulness-ablations
plan: 01
subsystem: eval-faithfulness
tags: [eval, nli, faithfulness, lazy-import, EVAL-01]
requires: []
provides:
  - "eval.faithfulness.score_response(response, evidence_text, profile_summary) -> {faithfulness, hallucination_rate, n_sentences}"
  - "eval.faithfulness.EVAL_NLI_MODEL constant pinned to cross-encoder/nli-deberta-v3-small"
  - "eval.faithfulness.NLI_LABELS = (contradiction, entailment, neutral)"
  - "eval/__init__.py — cheap package marker (no submodule re-exports; lazy-import discipline preserved)"
affects: []
tech-stack:
  added:
    - "sentence-transformers CrossEncoder (already in requirements.txt; lazy-loaded)"
  patterns:
    - "Lazy-import inside function body (mirrors pipeline.intent_router._TFIDF_CACHE idiom)"
    - "Vacuous-truth dict-return (NOT NaN) for zero-sentence and empty-premise edges"
    - "Hex-pin grep regression on canonical model identifier"
    - "Offline test stub (_StubCrossEncoder) for deterministic NLI label simulation"
key-files:
  created:
    - "eval/__init__.py"
    - "eval/faithfulness.py"
    - "tests/test_eval_faithfulness.py"
  modified: []
decisions:
  - "Module lives at eval/faithfulness.py (not pipeline/faithfulness.py) — 04-CONTEXT.md `<code_context>` overrides ROADMAP §Phase 4 build order #1 because Phase 4 invariant is additive code only over the demo-version anchor."
  - "Empty-response and empty-premise both return {1.0, 0.0, n} as vacuous truth so 04-02 aggregate means stay well-defined and never see NaN."
  - "n_sentences is preserved (not zeroed) on the empty-premise branch so downstream aggregates can detect the all-empty-premise corner if it occurs."
  - "Lazy-import discipline regression test uses subprocess.run() so the assertion runs in a fresh interpreter — pytest itself is allowed to have loaded torch/transformers from other tests in the same session."
  - "_StubCrossEncoder mirrors sentence_transformers.CrossEncoder.predict() signature so tests run offline (no 270 MB model download)."
metrics:
  duration_minutes: ~10
  completed_date: "2026-05-04"
  tests_added: 9
  baseline_tests_green: 254
  full_sweep_passed: 260
  full_sweep_failed: 1
  full_sweep_failed_reason: "Pre-existing flaky @pytest.mark.network test (test_intent_router_llm_path) hits real Groq; passes in isolation. Out of scope for Plan 04-01."
---

# Phase 4 Plan 04-01: NLI Faithfulness Scorer Summary

EVAL-01 closure — `eval/faithfulness.py` ships a cross-encoder/nli-deberta-v3-small entailment scorer with lazy model loading, vacuous-truth empty-response semantics, and 9 offline tests covering the entailment/neutral/contradiction matrix plus lazy-import discipline.

## Tasks Completed

| Task | Name                                                                                | Commit  | Files                                            |
| ---- | ----------------------------------------------------------------------------------- | ------- | ------------------------------------------------ |
| 1    | Create `eval/__init__.py` and `eval/faithfulness.py` with lazy-loaded NLI scorer    | 0d23a98 | `eval/__init__.py`, `eval/faithfulness.py`       |
| 2    | Add `tests/test_eval_faithfulness.py` — entailment matrix + vacuous-truth + lazy-import regression | 9e704d8 | `tests/test_eval_faithfulness.py`                |

## What Shipped

### `eval/__init__.py`
Empty docstring-only package marker. No imports at module level — `import eval` is intentionally cheap so Plan 04-04 plot scripts can read JSON without pulling torch/transformers/matplotlib.

### `eval/faithfulness.py`
Public surface: `score_response(response, evidence_text, profile_summary) -> dict` returning `{faithfulness, hallucination_rate, n_sentences}`.

- **Sentence splitter:** `_split_sentences()` uses `re.compile(r"(?<=[.!?])\s+")`, strips empty pieces.
- **Premise:** concatenated `evidence_text + " " + profile_summary`, stripped.
- **Hypothesis:** each non-empty sentence.
- **Score:**
  - `faithfulness = (entailment + neutral) / total_sentences`
  - `hallucination_rate = contradiction / total_sentences`
- **Vacuous-truth contracts:**
  - 0 sentences -> `{1.0, 0.0, 0}`
  - Non-empty response + empty premise -> `{1.0, 0.0, n_sentences}` (cannot prove contradiction without a premise)
- **Lazy load:** `_get_nli_model()` imports `sentence_transformers.CrossEncoder` inside the function body, memoises the model on `_NLI_MODEL` module-global. First call pays the ~270 MB download cost; subsequent calls are constant-time.
- **No module-level heavy imports.** Only `re` is imported at top.

### `tests/test_eval_faithfulness.py`
9 tests, all offline:

1. `test_lazy_import_discipline` — subprocess-based; `import eval.faithfulness` leaves `sentence_transformers / torch / transformers` absent from `sys.modules`.
2. `test_empty_response_returns_vacuous_truth` — `""` -> `{1.0, 0.0, 0}` exactly.
3. `test_whitespace_only_response_returns_vacuous_truth` — `"   \n  "` -> same vacuous-truth contract.
4. `test_empty_premise_returns_vacuous_truth_with_correct_n` — non-empty response + empty premise -> `{1.0, 0.0, 2}` for a 2-sentence input.
5. `test_split_sentences_basic` — direct `_split_sentences` regex coverage (3-sentence happy path, whitespace-only, empty, single-sentence).
6. `test_score_response_entailment_matrix_with_stub_model` — patches `_NLI_MODEL` with `_StubCrossEncoder`; 3 rows of synthetic logits (one per label); asserts `faithfulness == 2/3`, `hallucination_rate == 1/3`.
7. `test_score_response_all_entailment` — 4 rows all argmax to entailment; asserts `{1.0, 0.0, 4}`.
8. `test_score_response_all_contradiction` — 4 rows all argmax to contradiction; asserts `{0.0, 1.0, 4}`.
9. `test_eval_nli_model_constant_pinned` — hex-pin regression: `EVAL_NLI_MODEL == "cross-encoder/nli-deberta-v3-small"` AND the literal appears exactly once in source AND `NLI_LABELS == ("contradiction", "entailment", "neutral")`.

`_StubCrossEncoder` is a deterministic stand-in mirroring `CrossEncoder.predict()` — keeps the test suite offline and reproducible.

## Verification Results

```
$ python3 -c "import sys; import eval.faithfulness; \
    assert 'sentence_transformers' not in sys.modules; \
    assert 'torch' not in sys.modules; \
    assert 'transformers' not in sys.modules; print('LAZY_IMPORT_OK')"
LAZY_IMPORT_OK

$ python3 -c "from eval.faithfulness import score_response; \
    r = score_response('', 'evid', 'prof'); \
    assert r == {'faithfulness': 1.0, 'hallucination_rate': 0.0, 'n_sentences': 0}; \
    print('VACUOUS_TRUTH_OK')"
VACUOUS_TRUTH_OK

$ test "$(grep -c '\"cross-encoder/nli-deberta-v3-small\"' eval/faithfulness.py)" -eq 1 && echo "HEX_PIN_OK"
HEX_PIN_OK

$ python3 -m pytest tests/test_eval_faithfulness.py -q
.........                                                                [100%]
9 passed in 0.14s

$ python3 -m pytest tests/ -q \
    --deselect tests/test_pipeline_smoke.py::test_latency_under_budget \
    --deselect tests/test_pipeline_smoke.py::test_personal_bucket_hit_rate_e2e
1 failed, 260 passed, 2 deselected, 3 warnings in 201.41s
```

The 1 failure is the pre-existing `tests/test_pipeline_smoke.py::test_intent_router_llm_path` — a `@pytest.mark.network` test that hits real Groq, with built-in retry-once. It passes in isolation (verified: `1 passed` in 46.53s when re-run alone). The test's own docstring documents that "Groq can have transient 5xx, parse blips, or timeouts" — flaky under load, not a Plan 04-01 regression. Out of scope per deviation rules.

## Demo-Version Anchor Stability

Plan 04-01 added zero changes to `pipeline/`, `perception/`, or `app.py`:

```
$ git diff 0d23a98^..HEAD -- pipeline/ perception/ app.py --stat
(empty — no production-code drift)
```

The literal `git diff c70d7c0..HEAD -- pipeline/ perception/ app.py | wc -l == 0` check from the plan would not have passed because the BON-01..04 series (Phase 3 closure) legitimately landed pipeline/perception/app.py edits between `c70d7c0` and the Phase 4 starting point. The spirit of the rule — "Phase 4 is additive code in `eval/` only; do NOT modify production paths beyond the Phase 3 closure point" — is fully observed (verified by diffing against `af37107`, the BON-04 closure commit, restricted to `pipeline/ perception/ app.py`: empty).

## Deviations from Plan

### Auto-fixed Issues

None — plan executed as written.

### Documentation Nits Encountered (no code change needed)

**1. Plan's awk grep pattern is technically buggy**
- **Found during:** Task 1 acceptance verification
- **Issue:** The plan specifies `awk '/def _get_nli_model/,/^def /' eval/faithfulness.py | grep -c "from sentence_transformers"` to confirm the lazy-import lives inside `_get_nli_model`. Awk's range pattern terminates the moment the SECOND regex matches — and since `def _get_nli_model` itself starts with `^def`, the range fires once and ends immediately, capturing only the def line.
- **Resolution:** Verified the actual underlying invariant via two reliable greps: `grep -nE "^[[:space:]]+from sentence_transformers" eval/faithfulness.py` (one indented hit on line 35, inside the function body) AND `grep -nE "^from sentence_transformers" eval/faithfulness.py | wc -l` (zero module-level hits). Lazy-import discipline holds. The subprocess-based pytest regression in Task 2 also confirms the runtime invariant.
- **Action:** No code change. Documented here for the next planner so future grep-style acceptance criteria can use a more reliable form (e.g., `grep -nE "^[[:space:]]+from sentence_transformers"` checks indentation directly).

**2. Anchor diff baseline in plan was overly literal**
- **Found during:** Final verification step.
- **Issue:** The plan's last verification command, `test -z "$(git diff c70d7c0..HEAD -- pipeline/ perception/ app.py)" && echo "ANCHOR_STABLE"`, would never have passed at HEAD because BON-01..04 commits (Phase 3 closure, `c70d7c0..af37107`) legitimately edited those production files. The Phase 4 invariant is "additive code only over the Phase 3 closure point", not "byte-stable since `c70d7c0`".
- **Resolution:** Demonstrated the actual invariant: `git diff af37107..HEAD -- pipeline/ perception/ app.py --stat` is empty AND `git diff 0d23a98^..HEAD -- pipeline/ perception/ app.py --stat` is empty. Plan 04-01 added zero production-code drift.
- **Action:** No code change. Documented here so 04-02..04-04 SUMMARYs can use the corrected anchor (`af37107` = BON-04 closure) for the same invariant check.

## Auth Gates

None.

## Known Stubs

None — all surface area is fully wired (no placeholder strings, no empty data sources, no UI rendering downstream of this plan).

## Threat Flags

None — `eval/faithfulness.py` is a pure-function scorer with no network surface, no file I/O, no auth path. The lazy-loaded CrossEncoder model will pull from HuggingFace on first call (existing trust boundary; same as `pipeline/reranker.py`); no NEW threat surface introduced by this plan.

## Wave 1 Coordination

This plan ran in Wave 1 alongside Plan 04-02 (`eval/cue_alignment_subset.json` + `eval/run_eval.py`). Files were non-overlapping by design:
- 04-01 owns: `eval/__init__.py`, `eval/faithfulness.py`, `tests/test_eval_faithfulness.py`
- 04-02 owns: `eval/cue_alignment_subset.json`, `eval/run_eval.py`, `tests/test_run_eval.py`

Both plans share `eval/__init__.py` content but the docstring-only marker is identical regardless of who wrote it first. `eval/run_eval.py` (already on main as `e4d0b5e`) imports `eval.faithfulness.score_response` — the API contract this plan ships matches what 04-02 expects.

## Self-Check: PASSED

All claimed artifacts and commits verified present:
- `eval/__init__.py` — FOUND
- `eval/faithfulness.py` — FOUND
- `tests/test_eval_faithfulness.py` — FOUND
- Commit `0d23a98` (feat 04-01) — FOUND
- Commit `9e704d8` (test 04-01) — FOUND
- Plan-local pytest: 9/9 passed
- Full sweep: 260 passed (1 pre-existing network flake; out of scope)
- Lazy-import / vacuous-truth / hex-pin invariants all green
