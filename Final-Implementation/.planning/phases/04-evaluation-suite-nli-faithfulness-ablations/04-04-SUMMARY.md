---
phase: 04-evaluation-suite-nli-faithfulness-ablations
plan: 04
subsystem: eval-plots-orchestrator
tags: [eval, plots, matplotlib, lazy-import, orchestrator, paper-figures, EVAL-05, phase-4-closure]
requirements_closed: [EVAL-05]
dependency_graph:
  requires:
    - eval/run_eval.py (Plan 04-02 — outputs/phase3_results.json shape)
    - eval/ablations.py (Plan 04-03 — outputs/ablations.json shape)
    - eval/__init__.py (Plan 04-01 — cheap package marker)
    - .planning/STATE.md "Carried Forward" baseline numbers (intent_acc=0.733, P@3=0.289, bucket_hit=0.700, faithfulness=0.441, p95_latency=3676 ms)
  provides:
    - eval.plots.plot_baseline_vs_phase3(results_path, out_path) -> Path  (grouped bars, M2 vs Phase 3)
    - eval.plots.plot_latency_cdf(results_path, out_path) -> Path  (CDF + P95 axvline + 6 s budget marker)
    - eval.plots.plot_ablation_p3(ablations_path, out_path) -> Path  (P@3 bars across A2-P3 / A3 / any other P_at_3 row)
    - eval.plots.plot_intent_per_class(results_path, out_path) -> Path  (stacked correct/misclassified per gold intent)
    - eval.plots.main() CLI entry — `python -m eval.plots [--results --ablations --out-dir --only]`
    - eval.plots.M2_BASELINE — single source of truth for paper baseline numbers
    - eval.__main__.main() — single-command sweep `python -m eval [--skip ...]`
    - outputs/baseline_vs_phase3.png  (paper Figure 1 — when run end-to-end)
    - outputs/latency_cdf.png         (paper Figure 2)
    - outputs/ablation_p3.png         (paper Figure 3)
    - outputs/intent_per_class.png    (paper Figure 4)
  affects:
    - Phase 5 paper rendering: every figure the ACL paper cites is now produced by `python -m eval`.
    - May 5 dry-run script: a single `python -m eval` line replaces the prior 3-step run_eval -> ablations -> plots manual chain.
tech_stack:
  added:
    - matplotlib (already installed at 3.10.7; lazy-loaded inside _import_pyplot; NOT added to requirements.txt — pinning deferred to Phase 5 freeze)
  patterns:
    - "Lazy-import discipline: matplotlib imported INSIDE _import_pyplot helper, NEVER at module top — `import eval.plots` leaves matplotlib OUT of sys.modules."
    - "Lazy step dispatch: eval.run_eval / eval.ablations / eval.plots imported INSIDE the orchestrator's loop body — `--skip run_eval,ablations,plots` runs no step and pulls no heavy module."
    - "Headless backend: matplotlib.use('Agg') called BEFORE pyplot import so plotting works in CI / tmux / headless Linux."
    - "Vacuous-error contracts: plot_latency_cdf raises ValueError on empty per_query; plot_ablation_p3 raises ValueError on no P_at_3 rows. Both error messages name the upstream step (Plan 04-03) so an operator knows where to look."
    - "PNG header magic test invariant: every plot writer is verified to produce a file whose first 8 bytes match the canonical PNG signature."
key_files:
  created:
    - eval/plots.py (390 lines)
    - eval/__main__.py (105 lines)
    - tests/test_eval_plots.py (424 lines / 11 tests)
  modified: []
decisions:
  - "matplotlib NOT added to requirements.txt for Phase 4. Reason: it is already installed locally at 3.10.7 and pinning is a Phase 5 freeze concern. The plot helpers raise a clean ImportError with `pip install 'matplotlib>=3.5,<4'` instructions if it is ever absent — discoverable failure mode."
  - "Style locked to seaborn-v0_8-whitegrid with graceful try/except fallback to matplotlib default (older matplotlib lacks the seaborn-v0_8 family). This honours CONTEXT.md <decisions> Plots verbatim."
  - "Latency P95 rendered in seconds (not ms) on baseline_vs_phase3.png so the bar visually slots into the 0..few range alongside the four 0..1 score bars. Each bar is annotated with its raw numeric value above the bar so the reader gets exact numbers without squinting at the y-axis."
  - "plot_ablation_p3 tolerates BOTH `condition_a: {'name': '...'}` (dict) and `condition_a: '...'` (string) shapes. Plan 04-03's ablations.json may serialize either; this defensive shape-check protects the plot from a serialization gotcha."
  - "plot_intent_per_class normalizes predicted_intent 'open-domain' -> 'open_domain' inline (without re-importing eval.run_eval._normalize_intent) so the plotter stays self-contained over plain JSON files — Plan 04-04 can render plots from a phase3_results.json that was hand-edited or produced by a different harness rev."
  - "Orchestrator's per-step main is dispatched with explicit if/elif rather than dynamic importlib so static-analysis tools (and the lazy-import grep checks) can verify the import sites with eyes."
metrics:
  duration_minutes: 7
  total_tasks: 3
  total_commits: 3   # 383a933 + b752d89 + c7efebe
  total_tests_added: 11
  total_tests_passing: 300         # 289 prior baseline + 11 new (full sweep with 2 deselects)
  total_tests_failing: 0
  total_tests_deselected: 2        # DEF-3-01 + DEF-4-01 pre-existing network flakes (documented in 04-02 + 04-03 SUMMARYs)
  completed_date: 2026-05-04
---

# Phase 4 Plan 04: EVAL-05 Plots + Single-Command Orchestrator — Summary

EVAL-05 closure (and full Phase 4 closure) — `eval/plots.py` ships 4 paper-figure
helpers behind a lazy matplotlib import; `eval/__main__.py` ships a single-command
`python -m eval` orchestrator that chains run_eval -> ablations -> plots; 11 unit
tests cover lazy-import discipline, PNG header magic, vacuous-error contracts,
the M2_BASELINE pin, and the orchestrator chain order.

## Tasks Completed

| Task | Name                                                          | Commit  | Files                          |
| ---- | ------------------------------------------------------------- | ------- | ------------------------------ |
| 1    | Create `eval/plots.py` (4 helpers + main + M2_BASELINE pin)   | 383a933 | `eval/plots.py`                |
| 2    | Create `eval/__main__.py` (run_eval -> ablations -> plots)    | b752d89 | `eval/__main__.py`             |
| 3    | Add `tests/test_eval_plots.py` (11 tests)                     | c7efebe | `tests/test_eval_plots.py`     |

## What Shipped

### `eval/plots.py` (390 lines)

Four plot helpers + `main()` CLI entry. matplotlib is imported INSIDE
`_import_pyplot()` (with `matplotlib.use("Agg")` set BEFORE `pyplot` is
imported, for headless safety) — module-level imports are stdlib only.

| Helper                       | Reads                                                        | Writes                              | Key features                                                                                          |
| ---------------------------- | ------------------------------------------------------------ | ----------------------------------- | ----------------------------------------------------------------------------------------------------- |
| `plot_baseline_vs_phase3`    | `outputs/phase3_results.json::aggregate`                     | `outputs/baseline_vs_phase3.png`    | Grouped bars: M2 baseline (anchor numbers from `M2_BASELINE`) vs Phase 3 across 5 metrics. Per-bar value annotation. |
| `plot_latency_cdf`           | `outputs/phase3_results.json::per_query[].total_latency_ms`  | `outputs/latency_cdf.png`           | CDF + axvline at P95 (red dashed) + axvline at 6 s course-spec budget (grey dotted). Excludes ERROR records. |
| `plot_ablation_p3`           | `outputs/ablations.json::rows` (filter `metric_name=='P_at_3'`) | `outputs/ablation_p3.png`           | Bars per condition (a + b for each ablation_id); condition-A tinted grey, condition-B tinted blue. Tolerates dict-or-string condition serializations. |
| `plot_intent_per_class`      | `outputs/phase3_results.json::per_query[].{gold_intent,predicted_intent}` | `outputs/intent_per_class.png`      | Stacked correct/misclassified bars per gold class (personal / contextual / open_domain). Per-bar accuracy + n-count annotation. |

The `M2_BASELINE` constant is the single source of truth for the
Milestone-2 anchor numbers used by `plot_baseline_vs_phase3`. Locked to
`{intent_accuracy=0.733, P_at_3=0.289, bucket_hit_rate=0.700,
faithfulness=0.441, p95_latency_ms=3676.0}` per `.planning/STATE.md`
"Carried Forward". A unit test
(`test_m2_baseline_constants_match_state_md`) guards numeric equality
so silent drift can't sneak through code review.

CLI entry: `python -m eval.plots [--results PATH] [--ablations PATH]
[--out-dir DIR] [--only baseline,latency,ablation_p3,intent]`. The
`--only` flag is the paper-iteration ergonomics knob — re-render a
single plot without redoing the others.

### `eval/__main__.py` (105 lines)

Single-command orchestrator. `python -m eval` runs `run_eval -> ablations
-> plots` in sequence; non-zero exit short-circuits the chain. Each
step's `main()` is imported lazily INSIDE the dispatch loop body so
`--skip run_eval,ablations,plots` runs no step and pulls no heavy
module. `SystemExit` is caught and converted to a return-code check
(necessary because `run_eval.main` and friends use `sys.exit(main())`
in their `__main__` blocks).

Final summary line: `WALL_TIME=<s> s` so the operator (or CI) can
confirm the 15-20 min budget from CONTEXT.md. A soft warning fires if
the wall time exceeds 20 min — does NOT fail the run, just notes it.

### `tests/test_eval_plots.py` (424 lines / 11 tests)

All offline. The plot-helper tests legitimately import matplotlib at
call time (that's the whole point), but the lazy-import tests run in
fresh subprocesses to verify module-load behavior in isolation.

| #  | Test                                                       | Asserts                                                                                          |
| -- | ---------------------------------------------------------- | ------------------------------------------------------------------------------------------------ |
| 1  | `test_lazy_import_discipline_plots`                        | `import eval` and `import eval.plots` leave matplotlib + pipeline.orchestrator + sentence_transformers + torch OUT of sys.modules |
| 2  | `test_lazy_import_discipline_main_module`                  | `import eval.__main__` leaves the same set OUT of sys.modules                                    |
| 3  | `test_plot_baseline_vs_phase3_writes_png_with_valid_header`| Synthetic phase3_results.json -> PNG file exists + 8-byte magic header matches                   |
| 4  | `test_plot_latency_cdf_writes_png_with_p95_axvline`        | 30 records + custom P95 -> valid PNG (axvline coverage exercised)                                |
| 5  | `test_plot_ablation_p3_with_2_p3_rows`                     | A2-P3 + A3 rows -> 4-bar PNG, valid header                                                       |
| 6  | `test_plot_intent_per_class_with_3_classes`                | 12 records balanced 4/4/4 -> stacked-bar PNG, valid header                                       |
| 7  | `test_plot_latency_cdf_raises_on_empty_records`            | All-ERROR records -> raises ValueError("no non-ERROR latencies"); PNG NOT written                |
| 8  | `test_plot_ablation_p3_raises_when_no_p3_rows`             | Only intent_accuracy rows -> raises ValueError("no P_at_3 rows"); PNG NOT written                |
| 9  | `test_m2_baseline_constants_match_state_md`                | `M2_BASELINE` numerically equals STATE.md "Carried Forward"                                       |
| 10 | `test_main_orchestrator_chain_exits_0_with_skips`          | `python -m eval --skip run_eval,ablations,plots` exit 0 + WALL_TIME= in stdout                   |
| 11 | `test_main_orchestrator_chain_invokes_steps_in_order`      | `python -m eval --skip run_eval,ablations` prints SKIP run_eval -> SKIP ablations -> STEP plots in order |

## Verification Results

| Check                                    | Command                                                         | Result                          |
| ---------------------------------------- | --------------------------------------------------------------- | ------------------------------- |
| AST parse plots.py                       | `python3 -c "import ast; ast.parse(open('eval/plots.py').read())"` | OK                              |
| AST parse __main__.py                    | `python3 -c "import ast; ast.parse(open('eval/__main__.py').read())"` | OK                              |
| Line count plots.py >= 250               | `wc -l eval/plots.py`                                           | 390                             |
| 6 expected def signatures present        | `grep -cE "^def (main\|plot_baseline_vs_phase3\|plot_latency_cdf\|plot_ablation_p3\|plot_intent_per_class\|_import_pyplot)\b" eval/plots.py` | 6                               |
| `__main__` block in plots.py             | `grep -c 'if __name__ == "__main__"' eval/plots.py`             | 1                               |
| Module-level matplotlib imports          | `grep -cE "^import matplotlib\|^from matplotlib" eval/plots.py` | 0                               |
| Lazy import inside `_import_pyplot`      | `awk '/def _import_pyplot/,/^def [a-z]/' eval/plots.py \| grep -c "import matplotlib"` | 2 (matplotlib + pyplot)         |
| Agg backend selection                    | `grep -c 'matplotlib.use("Agg")' eval/plots.py`                  | 1                               |
| `axvline` count                          | `grep -c "axvline" eval/plots.py`                                | 2 (P95 + 6 s budget)            |
| `M2_BASELINE` references                 | `grep -c "M2_BASELINE" eval/plots.py`                            | 7                               |
| `p95_latency_ms` references              | `grep -c "p95_latency_ms" eval/plots.py`                         | 4                               |
| `python -m eval.plots --help`            | argparse smoke                                                   | exit 0; usage printed           |
| Module-level eval.* imports in __main__  | `grep -cE "^from eval\." eval/__main__.py`                       | 0 (lazy-only)                   |
| Lazy step dispatch in __main__           | `awk` slice + grep for each `from eval.X import main`            | 1 each (run_eval, ablations, plots) |
| `python -m eval --help`                  | argparse smoke                                                   | exit 0                          |
| Lazy-package import (eval+plots+__main__)| `python3 -c "import sys; import eval, eval.plots, eval.__main__; assert ..."` | ALL_LAZY_OK                     |
| Plan-local pytest                        | `pytest tests/test_eval_plots.py -v`                            | 11 passed in 0.97 s             |
| Full offline sweep                        | `pytest tests/ -q --deselect <2 network>`                        | **300 passed, 0 failed**, 2 deselected, 88.68 s |
| Anchor stability vs BON-04               | `git diff af37107..HEAD -- pipeline/ perception/ app.py --stat` | empty (zero production drift)   |
| requirements.txt unchanged vs c70d7c0    | `git diff c70d7c0..HEAD -- requirements.txt`                     | empty                           |

The 11 new tests run in 0.97 s — all offline, all deterministic. The
full sweep delta vs Plan 04-03's 289-passing baseline is exactly +11
(289 + 11 = 300), which means no regressions.

## Demo-Version Anchor Stability

Plan 04-04 added zero changes to `pipeline/`, `perception/`, or `app.py`:

```
$ git diff 9ab21ac..HEAD -- pipeline/ perception/ app.py --stat
(empty — zero production-code drift since Plan 04-03 closure)

$ git diff 9ab21ac..HEAD --stat
 Final-Implementation/eval/__main__.py         | 105 +++++++
 Final-Implementation/eval/plots.py            | 390 +++++++++++++++++++++++
 Final-Implementation/tests/test_eval_plots.py | 424 ++++++++++++++++++++++++++
 3 files changed, 919 insertions(+)
```

Per the documented invariant correction in 04-02 SUMMARY (anchor `c70d7c0` is
"additive-only since" not byte-stable since), the strict invariant — Plan 04-04
adds zero edits to production paths — is fully satisfied.

## Phase 4 Closure Snapshot

With Plan 04-04 shipped, all 5 EVAL requirements are closed and the Phase 5
paper has every artifact it cites:

| Requirement | Closed by | Artifact                                                          |
| ----------- | --------- | ----------------------------------------------------------------- |
| EVAL-01     | 04-01     | `eval/faithfulness.py` (NLI scorer)                               |
| EVAL-02     | 04-02     | `eval/run_eval.py` (60-query harness, JSONL crash-resume)         |
| EVAL-03     | 04-02     | `outputs/phase3_results.json` shape locked                        |
| EVAL-04     | 04-03     | `eval/ablations.py` + `outputs/ablations.json` (5 rows)           |
| EVAL-05     | **04-04** | `eval/plots.py` (4 PNG helpers) + `eval/__main__.py` orchestrator |

The single command `python -m eval` reproduces the full sweep on a Groq-healthy
machine in 15-20 min. (The actual end-to-end Groq-touching run is deferred to
the May 5 dry-run per Plan 04-03's followups; all infrastructure is ready.)

## Deviations from Plan

### Auto-fixed Issues

None — plan executed as written.

### Documentation Nits Encountered (no code change needed)

**1. matplotlib not actually pinned in requirements.txt (referenced as "already pinned" in CONTEXT.md cross-cutting)**

- **Found during:** Task 1 read-first.
- **Issue:** The plan's `<files_to_read>` notes the discrepancy and the planner already decided: matplotlib pinning is a Phase 5 freeze concern. The plot helpers raise `ImportError` with `pip install 'matplotlib>=3.5,<4'` instructions on missing module — discoverable failure mode.
- **Resolution:** Verified matplotlib 3.10.7 is already installed locally; no action needed. The failure mode is correctly documented in `_import_pyplot`.
- **Action:** No code change. The decision is recorded in the frontmatter `decisions` block above so Phase 5 freeze knows to add the pin.

**2. Plan acceptance criterion "git diff c70d7c0..HEAD -- pipeline/ perception/ app.py | wc -l == 0" is overly literal**

- **Found during:** Verification block.
- **Issue:** Same gotcha that Plans 04-01, 04-02, 04-03 SUMMARYs documented — the diff vs `c70d7c0` is non-empty before this plan started because BON-01..04 (Phase 3 closure) legitimately edited those production files.
- **Resolution:** Demonstrated the actual invariant — additive-only since Plan 04-03 closure (`9ab21ac`). `git diff 9ab21ac..HEAD -- pipeline/ perception/ app.py --stat` is empty, confirming this plan changed zero production code.
- **Action:** No code change. The Phase 4 invariant ("eval-only additive code") is fully satisfied.

## Authentication Gates

None. All tests are offline; no Groq, no NLI download, no MediaPipe. The
only network-touching step in the orchestrator chain is
`eval.run_eval.main()` (when not skipped) — that's the existing Plan 04-02
surface, not new in this plan.

## Known Stubs

None. Every code path shipped by this plan is fully wired:

- `M2_BASELINE` is a populated dict with the 5 paper anchor numbers.
- All 4 plot helpers read real JSON shapes (verified against the
  schemas in 04-02 + 04-03 SUMMARYs) and produce valid PNG output.
- The orchestrator's `--skip` flag and chain-order printing are exercised
  end-to-end by tests 10 + 11.
- No placeholder strings, no empty data sources, no UI rendering
  downstream of this plan (eval is a non-UI path).

## Threat Flags

None. `eval/plots.py` is a pure JSON-reader -> filesystem-PNG-writer
with no network surface. `eval/__main__.py` dispatches existing step
main()s; it does not introduce a new auth path. No schema changes at
trust boundaries. matplotlib's lazy import does pull from the local
Python environment on first call (existing trust boundary; same as
sentence-transformers in `pipeline/reranker.py`); no NEW threat surface.

## Wave 3 Coordination

Plan 04-04 ran solo in Wave 3 (no peer plan). It depends on Wave 1 (04-01)
and Wave 2 (04-02 + 04-03) outputs:

- Reads `outputs/phase3_results.json` schema produced by Plan 04-02 (`run_eval.py`)
- Reads `outputs/ablations.json` schema produced by Plan 04-03 (`ablations.py`)
- Imports `eval.faithfulness.score_response` is NOT needed at this layer
  (the faithfulness numbers live inside `phase3_results.json::per_query[]`
  already; plots read them as plain JSON values).

Files were non-overlapping with prior waves:

- 04-01 owns: `eval/__init__.py`, `eval/faithfulness.py`, `tests/test_eval_faithfulness.py`
- 04-02 owns: `eval/cue_alignment_subset.json`, `eval/run_eval.py`, `tests/test_eval_run.py`
- 04-03 owns: `eval/entity_overlap.py`, `eval/ablations.py`, `tests/test_eval_ablations.py`
- 04-04 owns: `eval/plots.py`, `eval/__main__.py`, `tests/test_eval_plots.py`

## Self-Check: PASSED

All claimed artifacts and commits verified present:

- `eval/plots.py` — FOUND (390 lines)
- `eval/__main__.py` — FOUND (105 lines)
- `tests/test_eval_plots.py` — FOUND (424 lines, 11 tests)
- Commit `383a933` (feat 04-04 plots.py) — FOUND in `git log`
- Commit `b752d89` (feat 04-04 __main__.py) — FOUND in `git log`
- Commit `c7efebe` (test 04-04 tests) — FOUND in `git log`
- Plan-local pytest: 11/11 passed in 0.97 s
- Full sweep: 300 passed, 0 failed, 2 deselected (DEF-3-01 + DEF-4-01 pre-existing flakes)
- Lazy-import / PNG-magic / ValueError-contract / M2_BASELINE-pin / orchestrator-order invariants all green
- Anchor stability: zero production drift since Plan 04-03 closure (`9ab21ac`)
- requirements.txt unchanged since `c70d7c0` (zero new pinned deps)
