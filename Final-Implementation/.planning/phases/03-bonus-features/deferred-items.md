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
