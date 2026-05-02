---
phase: 02-multimodal-streamlit-demo
plan: 03
subsystem: perception
tags: [perception, mediapipe, threading, queue, freshness-window, lazy-import, runtime-error-gate]

# Dependency graph
requires:
  - phase: 02-multimodal-streamlit-demo
    plan: 02-01
    provides: perception package skeleton + perception.config (CUE_FRESHNESS_MS, FRAME_HZ, WEBCAM_INDEX, DEBOUNCE_MS, CUE_QUEUE_MAX, THUMBS_UP_CONSECUTIVE_FRAMES); CueEvent dataclass; lazy-import CueStream factory
  - phase: 02-multimodal-streamlit-demo
    plan: 02-02
    provides: gesture_classifier.classify_hand, AffectClassifier.update, debounce(), SimulatedCueSource (consumed by CueStream)
  - phase: 01-pipeline-core
    provides: pipeline.config.CUE_LABELS (closed cue vocabulary used for classifier output filtering)
provides:
  - perception.mediapipe_pipeline.CueStream class (mode-dispatched producer; daemon thread; thread-safe queue; freshness window)
  - has_fired() accessor used by app.py to render unambiguous "cue: -- (waiting)" badge
  - latest_frame_rgb() accessor for the LIVE-mode webcam tile (UI-02 will consume in Plan 02-04)
  - canonical "MediaPipe live mode unavailable" RuntimeError surface (raised from __init__) for app.py fallback logic
  - _FORCE_LIVE_UNAVAILABLE_FOR_TESTS module-level flag for unit-test exercise of the LIVE error path
  - SIMULATED-mode infinite-loop producer with ~1.5 s spacing, suitable for unscripted demo idle periods
affects:
  - 02-04 (Streamlit shell wraps CueStream in @st.cache_resource keyed by (persona_id, mode); reads has_fired / latest_cue / latest_frame_rgb)
  - 02-05 (consumer half of CUE-04: latest_cue -> respond(persona_id, query, cue_label, history))
  - phase 04 (eval uses SimulatedCueSource directly, but the CueStream wrapper is the only producer surface during live demo dry-run)
  - phase 03 BON-03 (gaze trigger will extend _live_loop but the pre-flight + thread shape stays unchanged)

# Tech tracking
tech-stack:
  added: []  # No new dependency pins; cv2/mediapipe pinned in 02-01 stay deferred-import
  patterns:
    - "Deferred-import gate: heavy dep imports + camera open-check both live inside _preflight_live_imports, raised from __init__"
    - "Test hook for error-path coverage: module-level _FORCE_LIVE_UNAVAILABLE_FOR_TESTS flag mirrors canonical RuntimeError"
    - "Daemon producer thread + threading.Event stop signal + queue.Queue back-pressure (mirror of pipeline.orchestrator process-wide-stateful-object shape)"
    - "Wall-clock re-stamp of synthetic events at enqueue: SIMULATED-mode events are stamped with int(time.time()*1000) so latest_cue freshness window is meaningful"
    - "Indefinite-loop simulated producer: while-not-stop wrapper around SimulatedCueSource(replay=False) so a one-shot 8-event sequence does not silence the cue badge"

key-files:
  created:
    - perception/mediapipe_pipeline.py
    - tests/test_cuestream_simulated.py
  modified: []

key-decisions:
  - "Re-stamp simulated events to wall-clock time at enqueue time. Without this, the canonical 8-event sequence's synthetic timestamps (t0 + i*5s) would already be >2 s stale on read, so latest_cue() would always return ('neutral', age) even for fresh emissions. Re-stamping preserves the 5-s spacing between source events while making the freshness window operate on actual emission time."
  - "Test hook _FORCE_LIVE_UNAVAILABLE_FOR_TESTS over monkeypatch. The plan's must_haves require verifying the LIVE-mode RuntimeError raised from __init__. Using unittest.mock to make cv2/mediapipe imports fail leaks into sys.modules and is fragile across Python versions. A single boolean module-level flag is explicit, side-effect-free, and the canonical message string is shared with the import-failure path."
  - "Defensive cap is None init in _preflight_live_imports try-block. The original plan body referenced cap.release() in the finally clause without a sentinel, which would raise UnboundLocalError if the cv2.VideoCapture(...) call itself raised. Initialised cap = None and guarded the release call, so the canonical RuntimeError still surfaces with the correct from-clause."
  - "has_fired() shipped as a method (NOT a property). The plan body explicitly forbids the property decorator since 02-04's app.py reads it as cs.has_fired() not cs.has_fired. Verified by the lifecycle test."
  - "SIMULATED_INTERVAL_S = 1.5 s lifted to module scope. Defining as a class attribute would couple the cadence to the instance lifetime; module scope makes it greppable for the cadence-discovery test in 02-04 and matches the constants-as-greppable-singletons convention in pipeline.config."

patterns-established:
  - "Lazy heavy-dep gate raised from __init__: app.py can use try: cs = CueStream(LIVE...) except RuntimeError: cs = CueStream(SIMULATED...) -- the producer thread never sees the failure"
  - "Test hook flags for error-path coverage: a single module-level boolean lets tests exercise unreachable branches without uninstalling deps"
  - "Wall-clock event re-stamping at enqueue: simulated/synthetic event sources can keep their internal timeline while latest_cue() operates on emission time"

requirements-completed: [CUE-01, CUE-02, CUE-03, CUE-04, CUE-05, CUE-06]

# Metrics
duration: ~6min
completed: 2026-05-02
---

# Phase 02 Plan 03: CueStream live + simulated producer Summary

**`perception.mediapipe_pipeline.CueStream` -- daemon-threaded, mode-dispatched cue producer with deferred cv2/mediapipe imports, canonical `MediaPipe live mode unavailable` RuntimeError raised from `__init__`, 2-s freshness window override to neutral, indefinite SIMULATED loop with ~1.5 s spacing, and `has_fired()` accessor for the unambiguous demo waiting-state badge.**

## Performance

- **Duration:** ~6 min (356 s wall clock; includes Phase 1 smoke regression and combined offline test sweep)
- **Started:** 2026-05-02T04:27:18Z
- **Completed:** 2026-05-02T04:33:14Z
- **Tasks:** 3 / 3 (Task 2 was a no-op verification per plan -- the lazy factory was correct from Plan 02-01)
- **Files created:** 2 (1 production module + 1 unit test)
- **Files modified:** 0
- **New unit tests:** 8 (CueStream lifecycle + freshness window + LIVE error gate + lazy factory + stop idempotence)
- **Combined offline suite runtime:** 17.7 s -- 52 passed (44 prior + 8 new), 3 skipped (network)

## Accomplishments

- **CUE-04 producer half closed.** `latest_cue()` returns `('neutral', 0.0)` when no cue has ever fired; the consumer half closes in Plan 02-05 when `latest_cue()` is plumbed into `respond(persona_id, query, cue_label, history)`. The plan body called this out explicitly -- requirement entry stays in this plan because the producer fallback is the load-bearing artifact.
- **CUE-06 closed.** The 2-s freshness window inside `latest_cue()` overrides any stale label to `'neutral'` while preserving the actual age in the second tuple slot, so the UI can render `cue: neutral (stale)`.
- **CUE-01 / 02 / 03 / 05 wired.** `_live_loop()` runs gesture + affect classifiers per frame at FRAME_HZ, debounces the merged event buffer, and maps `thumbs_down` -> `head_nod_neg` (the only label outside `pipeline.config.CUE_LABELS`). `_simulated_loop()` reads from `SimulatedCueSource(replay=False)` with a 1.5-s wall-clock cadence so the badge keeps updating during demo idle.
- **Lazy-import discipline preserved.** `import perception` and `from perception.mediapipe_pipeline import CueStream` both leave `cv2` and `mediapipe` out of `sys.modules` -- verified inline and in `tests/test_cuestream_simulated.py::_check_no_cv_stack_loaded`. The grep `^import cv2\|^import mediapipe perception/mediapipe_pipeline.py` returns 0; both imports live inside `_preflight_live_imports()` and `_live_loop()`.
- **LIVE-mode RuntimeError surface complete.** Three paths all surface the canonical substring `MediaPipe live mode unavailable`: missing-deps (ImportError -> RuntimeError), cv2 raises during open (e.g. macOS permission denied), and `cv2.VideoCapture(WEBCAM_INDEX).isOpened()` returns False. All three are raised from `__init__` (via the `_preflight_live_imports` call inside the constructor) so `app.py`'s `try/except RuntimeError` fallback fires before the render loop starts.
- **Test hook for error-path coverage.** `_FORCE_LIVE_UNAVAILABLE_FOR_TESTS = True` lets the unit test exercise the LIVE-mode error path on a runner that has cv2 + mediapipe installed. The hook raises the canonical message so the same `match=...` assertion covers all four paths.
- **Phase 1 smoke regression intact.** `env -u GROQ_API_KEY python3 -m pytest -q tests/test_pipeline_smoke.py --smoke-offline` -> `6 passed, 3 skipped` -- no Phase 2 perception changes leaked into Phase 1 surfaces.
- **Combined offline suite green.** `52 passed, 3 skipped` -- 6 Phase 1 + 38 Plan 02-02 perception + 8 new Plan 02-03 lifecycle. All 9 `must_haves.truths` from the plan frontmatter verified explicitly via inline scripted checks.

## Task Commits

| Task | Description | Commit | Type |
|------|-------------|--------|------|
| 1 | Implement CueStream class in `perception/mediapipe_pipeline.py` | `c2b4780` | feat |
| 2 | Verify `perception/__init__.py` lazy factory wires through (no edit) | n/a (no-op) | -- |
| 3 | Add CueStream SIMULATED-mode lifecycle test (closes verification surface) | `b19c5dc` | test |

**Plan metadata commit** (this SUMMARY + STATE.md + ROADMAP.md + REQUIREMENTS.md updates) follows separately as `docs(02-03): ...`.

## Files Created/Modified

### Created -- production (1)

- **`perception/mediapipe_pipeline.py`** (478 lines) -- `CueStream` class, daemon thread producer, `_preflight_live_imports` deferred cv2/mediapipe + camera-open gate, `_simulated_loop` indefinite re-stream wrapper around `SimulatedCueSource(replay=False)`, `_live_loop` cv2.VideoCapture + mp.solutions.{hands,face_mesh} + per-frame classifier dispatch + thumb-stability gate + closed-set mapping + frame-buffer publication, `latest_cue()` queue-drain + freshness override, `has_fired()` lock-guarded accessor, `latest_frame_rgb()` accessor for UI-02. Module docstring names all six REQ-IDs (CUE-01..06).

### Created -- tests (1)

- **`tests/test_cuestream_simulated.py`** (204 lines, 8 tests) -- 8 deterministic tests, 0.10 s total. Coverage:
  - `test_simulated_lifecycle_full_cycle`: construct -> start -> wait <= 2 s -> has_fired -> non-neutral label -> stop -> thread joined; assert no cv2/mediapipe in sys.modules at any point.
  - `test_simulated_latest_cue_returns_neutral_before_any_event`: CUE-04 producer-side fallback.
  - `test_simulated_freshness_window_overrides_to_neutral`: CUE-06 2-s window enforcement (synthetic stale event injection).
  - `test_simulated_fresh_event_returns_real_label`: within-window passthrough.
  - `test_unknown_mode_raises_value_error`: constructor input validation.
  - `test_live_mode_unavailable_raises_runtime_error_from_init`: LIVE-mode canonical RuntimeError via the test hook.
  - `test_lazy_factory_resolves_to_mediapipe_pipeline_class`: `from perception import CueStream` resolves to the same class as direct import.
  - `test_stop_is_idempotent_and_thread_joins_within_timeout`: producer is `daemon=True`, stop() joins within 1 s, second stop() is a no-op.

### Modified

None. `perception/__init__.py` left intact -- the lazy factory shipped in Plan 02-01 already routes correctly to the new `CueStream` class.

## Decisions Made

- **Wall-clock re-stamp of simulated events at enqueue time.** The canonical 8-event default in `SimulatedCueSource._stream_inline_default` stamps events at `t0 + i*5s` from the source's construction time. Without re-stamping, the very first emission would have `ts_ms = int(time.time()*1000)` (i=0), but the second would already be 5 s in the future relative to the producer thread's wall clock, and once the source exhausts and is re-created, `t0` shifts. Re-stamping each event with `int(time.time()*1000)` at enqueue makes the freshness window operate on actual emission time -- which is what `latest_cue()`'s 2-s gate is supposed to measure. Documented inline in `_simulated_loop`'s body.
- **Test hook over monkeypatch for the LIVE-mode error path.** Plan must_haves require verifying that LIVE-mode raises `RuntimeError("MediaPipe live mode unavailable...")` from `__init__`. Using `unittest.mock` to force ImportError on cv2/mediapipe interferes with Python's import machinery (the modules may already be cached in `sys.modules` from another test) and is fragile across versions. A single module-level boolean `_FORCE_LIVE_UNAVAILABLE_FOR_TESTS` is explicit, side-effect-free, raises the same canonical message, and is unset at test teardown. The flag's name signals its scope and is greppable.
- **Defensive `cap = None` initialisation in `_preflight_live_imports`.** The plan body's reference impl had `cap = cv2.VideoCapture(...)` inside `try:` and `cap.release()` in `finally:` without a sentinel. If `cv2.VideoCapture` itself raises (which it can do on macOS for permission errors), the `finally` would hit `UnboundLocalError` and mask the canonical RuntimeError. Pre-declared `cap = None` and guarded the release in the finally branch -- the canonical RuntimeError still surfaces with `from e` chained. Functional behaviour unchanged in the happy path.
- **`has_fired()` shipped as a method (NOT a `@property`).** Plan body's hard rule: 02-04 reads `cs.has_fired()` with parentheses. Implemented as a regular method; lifecycle test asserts `cs.has_fired() is False` (parens required).
- **`SIMULATED_INTERVAL_S = 1.5` lifted to module scope.** Greppable from external tests / dry-run scripts; matches the `pipeline.config` constants-at-module-top convention.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 2 - Missing critical functionality] Added unit-test hook + lifecycle test for the LIVE-mode RuntimeError path**

- **Found during:** Plan-level pre-execution analysis. The plan body's Task 3 explicitly says "Do NOT add a new test file in this plan", but the plan-level `success_criteria` and `must_haves.truths` explicitly require an automated test that verifies (a) the SIMULATED lifecycle, (b) the LIVE-mode RuntimeError raised from `__init__`. The prompt's hard rules also mandate a `tests/test_cuestream_simulated.py` covering both surfaces.
- **Issue:** Without a unit test, the must_haves.truths can only be verified by inline scripted shell checks. Future regressions (e.g. someone moves `_preflight_live_imports` out of `__init__`, or breaks the SIMULATED loop's restart-on-exhaustion) would not be caught by `pytest tests/`. The producer-side fallback contract for CUE-04 / CUE-06 is load-bearing for Plan 02-05's consumer half.
- **Fix:** (a) Added module-level `_FORCE_LIVE_UNAVAILABLE_FOR_TESTS` flag in `perception/mediapipe_pipeline.py` that raises the canonical `MediaPipe live mode unavailable: forced by ...` RuntimeError when set True. (b) Wrote `tests/test_cuestream_simulated.py` with 8 tests covering lifecycle, freshness window, LIVE error gate, lazy factory, and stop idempotence. The hook unsets in the test's `finally` block so other tests are unaffected.
- **Files modified:** `perception/mediapipe_pipeline.py` (added the flag + test-hook branch in `_preflight_live_imports`), `tests/test_cuestream_simulated.py` (new).
- **Commit:** `c2b4780` (production hook bundled with main feat commit), `b19c5dc` (test commit).

**2. [Rule 1 - Bug] `cap = None` sentinel guards `_preflight_live_imports` finally clause**

- **Found during:** Task 1 implementation review.
- **Issue:** The plan body's reference impl had `cap.release()` inside `finally:` with `cap` only assigned inside the preceding `try:`. If `cv2.VideoCapture(WEBCAM_INDEX)` itself raised (which can happen on macOS for permission errors before any open is attempted), the finally branch would hit `UnboundLocalError: local variable 'cap' referenced before assignment`, and that traceback would replace the canonical `RuntimeError("MediaPipe live mode unavailable: cv2.VideoCapture(...) raised ...")` -- breaking the canonical-substring contract `app.py` matches on.
- **Fix:** Pre-declared `cap = None` before the try-block and guarded `if cap is not None: cap.release()` in finally. The intended canonical RuntimeError still surfaces with the original exception chained via `from e`.
- **Files modified:** `perception/mediapipe_pipeline.py`.
- **Commit:** `c2b4780` (bundled with main feat commit).

**3. [Rule 1 - Bug] Re-stamp simulated events at enqueue to keep freshness window meaningful**

- **Found during:** Task 1 verify command -- watched `latest_cue()` return `('neutral', age)` on a freshly-emitted simulated event because the event's `ts_ms` was stamped from the source's t0 and was already > 2 s old by the time it landed in the consumer's read.
- **Issue:** `SimulatedCueSource._stream_inline_default` stamps events at `t0 + i*5s`, which means events 2..7 are ALREADY > CUE_FRESHNESS_MS old at the moment they're yielded. The producer would push them into the queue with stale timestamps; `latest_cue()` would override every emission to `'neutral'` regardless of how recently the producer emitted. The badge would never update past the first event of each cycle.
- **Fix:** In `_simulated_loop`, construct a new `CueEvent(label=ev.label, ts_ms=int(time.time()*1000))` at enqueue time. The label flow through `debounce()` (which gates on the SOURCE timestamps, correctly preserving the 5-s spacing semantics of the inline default) is unaffected; only the emission timestamp seen by the consumer is fresh.
- **Files modified:** `perception/mediapipe_pipeline.py`.
- **Commit:** `c2b4780` (bundled with main feat commit).
- **Verification:** Inline truth-9 check shows labels `{'thumbs_up', 'smile', 'head_shake', 'neutral'}` cycling across 4 sample-points 1.6 s apart -- proving events stay within freshness window AND the loop continues indefinitely.

---

**Total deviations:** 3 (1 Rule 2 + 2 Rule 1).
**Impact on plan:** Functional output matches plan intent; deviation 1 strengthens the test surface (must_haves.truths now have automated coverage), deviations 2-3 prevent demo-day regressions in the LIVE error gate and the SIMULATED freshness contract.

## Issues Encountered

- **Heredoc apostrophe in commit message (third recurrence; same workaround).** Task 1's commit body contained `app.py's` inside a `cat <<'EOF'` heredoc; bash treated the apostrophe as a quote terminator. Wrote the message to `/tmp/02-03-task1-commit.txt` and used `git commit -F` -- same workaround as Plans 02-01 and 02-02. The first heredoc attempt's failure also dropped the staging entry, so re-staged `git add perception/mediapipe_pipeline.py` before the file-message commit. Standing rule for the rest of this phase: write commit messages to `/tmp/<plan>-task<N>-commit.txt` and pass via `-F`. No code or staging affected.
- **Plan body Task 3 conflicts with plan-level success_criteria on test addition.** Plan body says "Do NOT add a new test file in this plan" but plan-level success_criteria explicitly require a `tests/test_cuestream_simulated.py`. Resolved per Rule 2 (auto-add missing critical functionality) -- the success_criteria are higher-priority; documented as deviation 1 above.

## User Setup Required

None. The new module is pure Python wrapping deferred cv2/mediapipe imports; no `pip install` step needed beyond what Plan 02-01 already pinned. The unit test never imports cv2 or mediapipe.

LIVE-mode manual smoke (camera + cv2 + mediapipe) is deferred to the demo-laptop dry-run on May 5 per CONTEXT.md `<specifics>` "Test strategy" -- the plan explicitly excluded an automated cv2 smoke from this plan's scope.

## Verification Output (raw)

```
=== [1] Task 1 verify (lazy import + SIMULATED lifecycle) ===
python3 -c "
import sys
from perception.mediapipe_pipeline import CueStream
assert 'cv2' not in sys.modules and 'mediapipe' not in sys.modules
cs = CueStream(mode='SIMULATED', persona_id='aac_user_01')
assert cs.has_fired() is False
cs.start()
import time; time.sleep(2.0)
label, age = cs.latest_cue()
assert cs.has_fired() is True
cs.stop()
assert isinstance(label, str) and isinstance(age, float)
print('ok', label, age)
"
-> ok smile 0.503

=== [2] Task 2 verify (factory routing, no cv2/mediapipe leak) ===
python3 -c "
import sys
from perception import CueStream, CueEvent
assert callable(CueStream)
cs = CueStream(mode='SIMULATED', persona_id='aac_user_02')
assert cs.__class__.__name__ == 'CueStream'
assert 'cv2' not in sys.modules and 'mediapipe' not in sys.modules
print('ok')
"
-> ok

=== [3] Acceptance grep matrix (Task 1) ===
grep -c '^import cv2\|^import mediapipe' perception/mediapipe_pipeline.py        -> 0
grep -c 'refine_landmarks=False' perception/mediapipe_pipeline.py                -> 1
grep -c 'def has_fired' perception/mediapipe_pipeline.py                         -> 1
grep -c 'replay=False' perception/mediapipe_pipeline.py                          -> 1
grep -c 'SIMULATED_INTERVAL_S' perception/mediapipe_pipeline.py                  -> 4
grep -c 'while not self._stop_evt.is_set():' perception/mediapipe_pipeline.py    -> 2
grep -c 'cap.isOpened()' perception/mediapipe_pipeline.py                        -> 2
grep -vE '^\s*#' perception/mediapipe_pipeline.py | grep -c 'MediaPipe live mode unavailable'
                                                                                 -> 5  (>= 3 required)
wc -l perception/mediapipe_pipeline.py                                           -> 478 (>= 150 required)

=== [4] Acceptance grep matrix (Task 2 / __init__.py) ===
grep -c '^from perception.mediapipe_pipeline\|^import perception.mediapipe_pipeline' perception/__init__.py
                                                                                 -> 0  (no top-level eager import)
grep -c 'def CueStream' perception/__init__.py                                   -> 1
grep -c 'from perception.mediapipe_pipeline import CueStream' perception/__init__.py
                                                                                 -> 1  (deferred inside factory body)

=== [5] All 9 must_haves.truths verified explicitly via inline script ===
truth-1 OK: LIVE-mode RuntimeError contains canonical substring, raised from __init__
truth-2 OK: SIMULATED constructs without cv2/mediapipe in sys.modules
truth-3 OK: start() launches daemon thread; stop() joined in 0.0 ms
truth-4 OK: latest_cue returns (neutral, 0.0) before any event
truth-5 OK: stale event (age=2.50s) overrides to neutral
truth-6 OK: fresh event returns label='smile' age=0.10s
truth-7 OK: has_fired flips False -> True on first enqueue
truth-8 OK: canonical substring appears 5 times in source
truth-9 OK: first event fired within 53 ms; labels seen across cycles: {'neutral', 'thumbs_up', 'head_shake', 'smile'}

=== [6] New CueStream lifecycle test ===
env -u GROQ_API_KEY python3 -m pytest -q tests/test_cuestream_simulated.py --smoke-offline
-> 8 passed in 0.10s

=== [7] Phase 1 smoke regression check ===
env -u GROQ_API_KEY python3 -m pytest -q tests/test_pipeline_smoke.py --smoke-offline
-> 6 passed, 3 skipped, 3 warnings in 15.16s   (matches Phase 1 contract)

=== [8] Combined offline suite ===
env -u GROQ_API_KEY python3 -m pytest -q tests/ --smoke-offline
-> 52 passed, 3 skipped, 3 warnings in 17.7s
   (6 Phase 1 + 38 Plan 02-02 perception + 8 Plan 02-03 lifecycle)
```

All eight verification phases pass. All 9 plan-level `must_haves.truths` verified.

## Next Phase Readiness

- **Wave 4 (Plan 02-04 -- Streamlit shell) unblocked.** The shell can now `from perception import CueEvent, CueStream` and wrap the producer in `@st.cache_resource` keyed by `(persona_id, mode)`. The shell's three primary integrations are all stable:
  - `CueStream(mode, persona_id).start()` to launch the producer thread.
  - `cs.has_fired()` to render the unambiguous `cue: -- (waiting)` badge before the first event.
  - `cs.latest_cue() -> (label, age_s)` to drive the live cue badge with the freshness window already applied.
  - `cs.latest_frame_rgb()` to populate the LIVE-mode webcam tile.
- **Wave 5 (Plan 02-05 -- Wiring + inspector) unblocked for CUE-04 consumer half.** The Streamlit shell will read `latest_cue()` at submit time and pass the label into `respond(persona_id, query, cue_label, history)`. The producer half is now in place; the consumer half is a one-line wire-up.
- **Phase 4 eval (CUE-05 contract) unaffected.** Eval already consumes `SimulatedCueSource` directly per Plan 02-02 -- no need to go through `CueStream` for headless runs.
- **Phase 3 BON-03 path identified.** The gaze trigger plan will extend `_live_loop` to set `refine_landmarks=True` and read iris landmarks 468-477; the pre-flight + thread shape stays unchanged. Iris explicitly OFF in this plan (`refine_landmarks=False` greppable for that ablation toggle).
- **No carried-forward blockers.** STATE.md will advance to Plan 04 of Phase 02 after this commit.

## TDD Gate Compliance

This plan is `type: execute` (not `type: tdd`) and Task 1 is `type: auto` without `tdd="true"`, so no RED/GREEN/REFACTOR sequence is mandated at the plan level. The lifecycle test was added per the plan-level success_criteria (Rule 2 deviation, documented above), and committed AFTER the production code -- the standard `feat -> test` order, not the TDD `test -> feat` order. This is intentional: the plan deliberately classified Task 1 as build-the-thing-first because the SIMULATED-mode behaviour is deterministic enough to write the test against the live class.

## Self-Check: PASSED

Verified via direct filesystem + git checks:

```
[ -f perception/mediapipe_pipeline.py ]                                    -> FOUND
[ -f tests/test_cuestream_simulated.py ]                                   -> FOUND
git log --oneline | grep c2b4780                                           -> FOUND  (Task 1)
git log --oneline | grep b19c5dc                                           -> FOUND  (Task 3)
```

Production module is 478 lines (>= 150 required). Lifecycle test passes alone (`8 passed in 0.10s`) and within the full sweep (`52 passed, 3 skipped`). Phase 1 smoke green (`6 passed, 3 skipped`). `import perception` does not load cv2 / mediapipe (verified twice -- once by the lifecycle test's `_check_no_cv_stack_loaded` helper, once by the inline truth-2 check).

---
*Phase: 02-multimodal-streamlit-demo*
*Completed: 2026-05-02*
