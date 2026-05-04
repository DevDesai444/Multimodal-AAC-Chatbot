# Phase 3 Bonus Features — Deferred Items

Pre-existing issues discovered during plan execution that are OUT OF SCOPE
for the active plan (per executor scope-boundary rule). Tracked here for
visibility; resolution belongs to a future plan.

---

## DEF-3-01 — `test_pipeline_smoke.py::test_latency_under_budget` flaky in full-suite mode

**Discovered during:** Plan 03-01 (BON-01 latency-optimised fallback) execution.
**Symptom:** Passes when run in isolation (`pytest test_pipeline_smoke.py
::test_latency_under_budget` → 1 passed in ~16 s). Fails when run as part
of the full non-network sweep (`pytest -m "not network"`) with
`AssertionError: total latency 6XXX ms exceeds 6000 ms ceiling`.

**Pre-existing:** Verified by checking out `demo-version` anchor `c70d7c0`
(before any Phase 3 work) and re-running the full suite — same failure
mode reproduces. Therefore NOT caused by the BON-01 changes; the test is
sensitive to wall-clock pressure when 200+ other tests precede it (warm
cross-encoder + warm chroma client are fine, but Groq round-trip latency
itself spikes when the test machine is busy with other test loads).

**Impact:** Cosmetic in CI; the demo-day workflow runs `respond()` after
streamlit boot has fully warmed and is well under the 6 s ceiling.

**Fix candidates** (none in scope for Plan 03-01):
1. Mark `test_latency_under_budget` with `@pytest.mark.flaky(reruns=1)`
   so a single retry absorbs the noise.
2. Move the test under the `network` marker so it only runs in the
   dedicated network-slot CI job.
3. Bump the ceiling check to 6500 ms (still under the spec's 6 s
   end-to-end demo budget; the extra 500 ms covers stop-the-world
   pauses from the test runner).

Owner: future Phase-4 work, OR the May 5 dry-run window.

---

## DEF-3-02 — `test_pipeline_smoke.py::test_personal_bucket_hit_rate_e2e` LLM-flaky on the 80% bucket-hit threshold

**Discovered during:** Plan 03-03 (BON-03 gaze-based retrieval activation)
regression sweep.
**Symptom:** The test loops over all 60 eval queries × 3 personas via the
full `respond()` path including the live Groq intent router; expects the
top-1 evidence bucket to match the gold bucket on ≥ 80% of personal-intent
queries. Fails when the Groq router's intermittent misroutes (e.g. a
"personal" query getting tagged "open-domain") drag the overall rate just
under 80%.

**Marked `@pytest.mark.network`:** The test only runs when the suite is
invoked WITHOUT `-m "not network"`. Most regression sweeps SKIP it, so
this is a noise-floor issue in network-included sweeps only.

**NOT caused by BON-03:** The test passes `"neutral"` as the cue label,
which does NOT trigger the BON-03 gaze_hit path. The orchestrator's new
`gaze_decay_step` call is a no-op on freshly-init priors (no buckets are
above 1.0). Verified by reading the relevant orchestrator change:

```python
if isinstance(cue_event, str) and cue_event.startswith("gaze_hit:"):
    ...  # only fires on gaze_hit:* prefix
```

For a `"neutral"` cue this branch is skipped entirely. The test failure
is therefore a pre-existing LLM-flakiness signal at the 80% threshold,
NOT a BON-03 regression.

**Impact:** Network-only suite noise; demo-day workflow is unaffected
because the demo doesn't run this assertion (it's an offline eval gate).

**Fix candidates** (none in scope for Plan 03-03):
1. Lower the threshold to 0.75 to absorb 1-2 misroute outliers per run.
2. Mark with `@pytest.mark.flaky(reruns=2)` so transient Groq misroutes
   don't pin the suite red.
3. Pre-seed the Groq router with a deterministic temperature=0 path
   (currently it's at the temperature in `pipeline.intent_router`; flip
   to 0 for the test-only path via a fixture).

Owner: future Phase-4 work (eval harness lives in `eval/`, which may
provide a more controlled fixture for this assertion).
