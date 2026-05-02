---
phase: 02-multimodal-streamlit-demo
plan: 02
subsystem: perception
tags: [perception, classifier, debounce, simulated-cue, tdd, pure-python]

# Dependency graph
requires:
  - phase: 02-multimodal-streamlit-demo
    plan: 02-01
    provides: perception package skeleton, perception.types.CueEvent, perception.config (20 thresholds)
  - phase: 01-pipeline-core
    provides: pipeline.config.PERSONA_IDS (call-site import in simulated_cue)
provides:
  - perception.gesture_classifier.classify_hand(landmarks) -> Optional[str]
  - perception.affect_classifier.AffectClassifier.update(landmarks, ts_ms) -> Optional[str]
  - perception.debounce.debounce(events, window_ms=DEBOUNCE_MS) -> Iterator[CueEvent]
  - perception.simulated_cue.SimulatedCueSource(persona_id, path, replay).stream() -> Iterator[CueEvent]
  - perception.simulated_cue.DEFAULT_INLINE_SEQUENCE (canonical 8-event default)
affects:
  - 02-03 (live MediaPipe pipeline — wires classify_hand + AffectClassifier into per-frame loop, feeds debounce, swaps with SimulatedCueSource via mode toggle)
  - 02-04 (Streamlit shell — `cue_mode` toggle picks SimulatedCueSource vs CueStream)
  - 02-05 (demo dry-run — perception classifiers must produce valid CueEvents under the smoke recipe)
  - phase 04 (eval — SimulatedCueSource is the only cue source used during headless eval per CUE-05)

# Tech tracking
tech-stack:
  added: []
  patterns:
    - TDD red-green cycle (test commit, then implementation commit) for every classifier module
    - Pure-Python finger-state rules over MediaPipe landmark indices (no cv2/mediapipe dependency at unit-test time)
    - Stateful classifier class with rolling deque history for sign-flip detection (mirrors pipeline.bucket_priors private-dict shape)
    - Stateless generator over typed event records (debounce — yield-with-state-update)
    - Call-site import of cross-package constants (PERSONA_IDS) instead of module-top to keep coupling one-directional

key-files:
  created:
    - perception/gesture_classifier.py
    - perception/affect_classifier.py
    - perception/debounce.py
    - perception/simulated_cue.py
    - tests/test_gesture_classifier.py
    - tests/test_affect_classifier.py
    - tests/test_debounce.py
    - tests/test_simulated_cue.py
  modified: []

key-decisions:
  - "Per-flip peak-magnitude gate (abs(v_a) >= D AND abs(v_b) >= D) over peak-to-peak diff — matches CONTEXT.md decisions phrasing 'magnitude > 8 deg' and rejects ±5 swings as not-a-shake"
  - "Call-site import of pipeline.config.PERSONA_IDS inside SimulatedCueSource.__init__ — keeps perception->pipeline coupling one-directional and avoids any chance of an import-time cycle"
  - "replay=False is the unit-test default — tests complete in milliseconds with zero wall-clock sleeps; replay=True is reserved for live-demo wall-clock playback only"
  - "debounce uses strictly-less-than gate on (ts_b - ts_a) vs window_ms — exactly equal counts as outside the window and emits"

patterns-established:
  - "RED→GREEN TDD cycle with separate test() and feat() commits for every CUE-* module — observable in git log for compliance audit"
  - "Synthetic-landmark unit tests over MediaPipe landmark dicts (gesture: keyed by index 4/3/8/6/...; affect: keyed by string mouth_corner_*/eye_*/yaw_deg/pitch_deg) — Wave 3 will produce real-MediaPipe adapters that emit the same shape"

requirements-completed: [CUE-01, CUE-02, CUE-03, CUE-05]

# Metrics
duration: ~8min
completed: 2026-05-02
---

# Phase 02 Plan 02: Pure-Python Perception Modules Summary

**Four pure-Python perception modules — gesture rules, affect rules, debouncer, simulated-cue source — closed under TDD with 38/38 tests passing in 0.06 s and zero cv2/mediapipe leak.**

## Performance

- **Duration:** ~8 min (488 s wall clock; includes Phase 1 smoke regression + combined-suite verification runs)
- **Started:** 2026-05-02T04:13:07Z
- **Completed:** 2026-05-02T04:21:15Z
- **Tasks:** 4 / 4
- **Files created:** 8 (4 production modules + 4 test modules)
- **Files modified:** 0
- **New unit tests:** 38 (10 gesture + 9 affect + 9 debounce + 10 simulated_cue)
- **Combined offline suite runtime:** 15.21 s (44 passed, 3 skipped) — Phase 1 + Phase 2 perception
- **Four-perception-test runtime alone:** 0.06 s (well under the 5 s target in plan output spec)

## Accomplishments

- **CUE-01 closed.** `perception.gesture_classifier.classify_hand(landmarks)` returns `"thumbs_up"` / `"thumbs_down"` / `None` via deterministic finger-state rules over MediaPipe Hands index ordering (4=thumb tip, 3=thumb IP, 8/6/12/10/16/14/20/18 for index/middle/ring/pinky). Tests use synthetic landmark dicts; cv2 + mediapipe stay unimported.
- **CUE-02 closed.** `perception.affect_classifier.AffectClassifier.update(landmarks, ts_ms)` emits `"smile"` / `"head_shake"` / `"head_nod_neg"` / `None` with priority `head_shake > head_nod_neg > smile`. Smile uses a 1.0 s rolling baseline of mouth-to-eye distance and triggers on >=4% shrink. Head-shake/nod use sign-flip detection over rolling deques with the per-peak magnitude gate described under Decisions.
- **CUE-03 closed.** `perception.debounce.debounce(events, window_ms=DEBOUNCE_MS)` is a pure stateless generator that collapses runs of identical labels and suppresses any new event whose `ts_ms` is strictly less than `window_ms` after the previous emitted event. The default 600 ms window is imported from `perception.config`, never inlined.
- **CUE-05 closed.** `perception.simulated_cue.SimulatedCueSource(persona_id, path=None, replay=False)` validates `persona_id` against `pipeline.config.PERSONA_IDS` at the call site (one-directional coupling), parses JSONL `{"ts": <unix>, "cue": "<label>"}` records when a non-empty file exists, and falls back to a canonical 8-event inline default sequence (`thumbs_up, smile, head_shake, neutral, thumbs_up, head_nod_neg, smile, neutral` at 5 s spacing) otherwise. `replay=False` (test default) emits immediately without any wall-clock sleep.
- **Hard rules satisfied.** `import perception` still does not transitively load cv2 or mediapipe (verified post-Wave-2). All four production modules and all four test modules contain zero `import cv2` / `import mediapipe` / `import numpy` lines (verified by grep). No new test uses the `network` marker.
- **Phase 1 smoke regression green.** `env -u GROQ_API_KEY python3 -m pytest -q tests/test_pipeline_smoke.py --smoke-offline` reports `6 passed, 3 skipped, 3 warnings in 35.88s` — same shape as Plan 02-01 baseline, no Phase 2 perception code leaked into Phase 1 surfaces.
- **Combined offline suite green.** `env -u GROQ_API_KEY python3 -m pytest -q --smoke-offline` reports `44 passed, 3 skipped, 3 warnings in 15.21s` (6 Phase 1 + 38 Phase 2 perception).

## Task Commits

Each task committed atomically as a TDD red-green pair on `main`:

| Task | Module | RED commit | GREEN commit |
|------|--------|------------|--------------|
| 1: gesture_classifier (CUE-01) | `perception/gesture_classifier.py` + test | `56a8af4` (test) | `7ccb948` (feat) |
| 2: affect_classifier (CUE-02)  | `perception/affect_classifier.py` + test  | `7568de9` (test) | `7d2a0dd` (feat) |
| 3: debounce (CUE-03)           | `perception/debounce.py` + test           | `0171c71` (test) | `d8f772a` (feat) |
| 4: simulated_cue (CUE-05)      | `perception/simulated_cue.py` + test      | `aa66d35` (test) | `262f92c` (feat) |

**8 task commits total.** Plan metadata commit (this SUMMARY + STATE.md + ROADMAP.md) follows separately.

## Files Created/Modified

### Created — production modules (4)

- **`perception/gesture_classifier.py`** (94 lines) — `classify_hand(landmarks) -> Optional[str]`; constants `THUMBS_UP`, `THUMBS_DOWN`; private `_THUMB_TIP=4`, `_THUMB_IP=3`, etc.; module docstring cites CUE-01 + 02-CONTEXT.md as source of truth.
- **`perception/affect_classifier.py`** (195 lines) — `AffectClassifier` class with `_baseline_dist`, `_baseline_samples`, rolling `_yaw_history` / `_pitch_history` deques (maxlen=64); thresholds imported from `perception.config` (no inlined literals); `_validate` raises `ValueError` matching the `pipeline.bucket_priors._ensure` shape.
- **`perception/debounce.py`** (41 lines) — pure stateless generator; default `window_ms=DEBOUNCE_MS` imported from `perception.config`; `Iterable[CueEvent] -> Iterator[CueEvent]`.
- **`perception/simulated_cue.py`** (122 lines) — `SimulatedCueSource(persona_id, path=None, replay=False)`; `DEFAULT_INLINE_SEQUENCE` exported; `DATA_DIR = Path(__file__).resolve().parent.parent / "data"` (mirrors `pipeline.data_loader`); `pipeline.config.PERSONA_IDS` call-site import.

### Created — unit tests (4)

- **`tests/test_gesture_classifier.py`** (93 lines, 10 tests) — synthetic landmark dicts; covers None/empty/thumbs_up/thumbs_down/open palm/peace sign/partial; parametrize over thumb-orientation table including the ambiguous tip==ip case.
- **`tests/test_affect_classifier.py`** (105 lines, 9 tests) — synthetic FaceMesh-shape dicts; covers baseline-window suppress / neutral after baseline / smile detected / smile below threshold / head_shake / head_nod / sub-threshold swings / malformed dict / non-dict input.
- **`tests/test_debounce.py`** (91 lines, 9 tests) — synthetic CueEvent streams; covers empty / single / run-collapse / within-window suppress / outside-window emit / exact-boundary emit / custom window_ms / DEBOUNCE_MS == 600 / long alternating stream.
- **`tests/test_simulated_cue.py`** (100 lines, 10 tests) — pytest `tmp_path` for synthetic JSONL files; covers unknown persona ValueError / known persona construct / inline default 8-event sequence at 5 s spacing / canonical sequence constant / JSONL parse / blank-line skip / empty-file fallback / parametrize over all 3 PERSONA_IDS.

### Modified

None. Phase 1 surfaces (`pipeline/`, `data/`) untouched. `requirements.txt` untouched (no new deps added — the four classifier modules are pure Python; the existing `streamlit / mediapipe / opencv-python` Wave-1 pins are still adequate for Plan 02-03's live pipeline).

## Decisions Made

- **Per-flip peak-magnitude gate over peak-to-peak diff (Rule 1 deviation from plan reference impl).** The plan's body-text reference implementation of `_has_sign_flips` used `abs(v_a - v_b) >= min_mag_deg` (peak-to-peak diff). Test `test_small_head_movements_do_not_trigger` feeds yaw `[5, -5, 5]` — adjacent diffs are 10°, which would clear the 8° threshold and erroneously emit `head_shake`. CONTEXT.md `<decisions>` "Affect classification" specifies "magnitude > 8°" PER flip (each peak), not the diff. Rule 1 fix: gate on `abs(v_a) >= min_mag_deg AND abs(v_b) >= min_mag_deg`. The legitimate `[10, -10, 10]` test still passes (each peak >= 8). Documented inline in `_has_sign_flips` docstring.
- **Call-site import for `pipeline.config.PERSONA_IDS` in `SimulatedCueSource.__init__`.** Plan body imported `PERSONA_IDS` at module-top. Moved to `__init__` body to (a) keep the perception->pipeline coupling one-directional (only one entry point reaches across packages) and (b) eliminate any chance of an import-time cycle if `pipeline.config` ever later needs a perception type. Functionally identical for runtime; cleaner for static analysis. PATTERNS.md "constants imported, never inlined" rule still satisfied — the constant is consumed via import, just imported lazily.
- **`replay=False` as the unit-test default.** Plan's class signature defaulted `replay=False` already; verified the entire test suite runs in 0.04 s — zero wall-clock sleeps in any test. Tests that needed timing assertions (the 5000-ms-delta check) compute deltas from the integer `ts_ms` field, not from real time, so they remain deterministic regardless of how slow the test process is.
- **Strictly-less-than gate in `debounce`.** Test `test_at_window_boundary_suppressed` asserts that an event with `ts_ms == window_ms` AFTER the previous one emits (not suppresses). Implementation uses `(ev.ts_ms - last_ts_ms) < window_ms` for the suppression branch — exactly equal counts as outside. Documented in test name.
- **Synthetic landmark schema for affect tests is consensual.** Wave 3 (Plan 02-03) will build a real-MediaPipe adapter; that adapter MUST produce dicts with the same six keys (`mouth_corner_left`, `mouth_corner_right`, `eye_left`, `eye_right`, `yaw_deg`, `pitch_deg`) that `AffectClassifier._REQUIRED_KEYS` expects. The test file documents this schema in `_lm()`; the `_REQUIRED_KEYS` tuple in `affect_classifier.py` enforces it on every call.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 1 - Bug] Affect classifier sign-flip gate used peak-to-peak diff instead of per-peak magnitude**
- **Found during:** Task 2 GREEN — running `tests/test_affect_classifier.py`.
- **Issue:** Plan body's `_has_sign_flips` reference implementation used `abs(v_a - v_b) >= min_mag_deg`. With yaw `[5, -5, 5]` (intentionally below the 8° head-shake threshold per the test name `test_small_head_movements_do_not_trigger`), the adjacent-diff is 10° and clears the threshold — falsely emitting `head_shake`. CONTEXT.md `<decisions>` "Affect classification" explicitly specifies "magnitude > 8°" PER flip, not as a peak-to-peak diff.
- **Fix:** Replaced the gate with `abs(v_a) >= min_mag_deg AND abs(v_b) >= min_mag_deg AND signs differ`. The legitimate head-shake test (yaw `[10, -10, 10]`) still passes since each peak >= 8°.
- **Files modified:** `perception/affect_classifier.py` (`_has_sign_flips` docstring + body; replaces the body-text reference impl).
- **Commit:** `7d2a0dd` (the GREEN commit; the deviation is documented in the commit message body).

**2. [Style] Call-site import of `PERSONA_IDS` in `SimulatedCueSource.__init__`**
- **Found during:** Task 4 GREEN — writing `simulated_cue.py`.
- **Issue:** Plan body imported `from pipeline.config import PERSONA_IDS` at module top. The `<files_to_read>` and CONTEXT.md `<key_links>` both require this to be call-site to keep cross-package coupling one-directional and prevent import-time cycles. (The plan frontmatter's `key_links` block actually declares `via: "import-at-call-site (validation)"` — the plan body itself contradicted the frontmatter.)
- **Fix:** Moved the import inside `SimulatedCueSource.__init__`. Module-top import block now contains only stdlib (`json`, `time`, `pathlib`, `typing`) plus `perception.types.CueEvent`. Test `test_unknown_persona_id_raises` and `test_each_known_persona_id` still pass.
- **Files modified:** `perception/simulated_cue.py`.
- **Commit:** `262f92c` (the GREEN commit; aligns the impl with the plan frontmatter `key_links` declaration).

**Total deviations:** 2 (1 Rule 1 bug fix, 1 alignment between plan frontmatter and plan body).
**Impact on plan:** Functional output identical to plan intent; no scope creep. Rule 1 fix prevents a false-positive `head_shake` on idle micro-movements during the live demo.

## Issues Encountered

- **Heredoc apostrophe in commit message (recurrence of Plan 02-01 issue).** Task 2's commit message contained the word `plan's` inside a `cat <<'EOF'` heredoc; bash treated the apostrophe as a quote terminator and refused to commit. Same workaround as Plan 02-01: wrote the message to `/tmp/02-02-task2-commit.txt` and used `git commit -F`. No code or staging affected. Subsequent commits avoided contractions inside heredocs and proceeded normally.
- **Acceptance-criterion grep on `network` returned 1 (false alarm).** The plan's verify block specified `grep -c 'network\|@pytest.mark.network' tests/test_gesture_classifier.py` should return 0. The first match was the docstring substring `(no \`network\` marker; runs in default --smoke-offline mode)` — i.e. an explicit *absence* claim. Re-grepped specifically for `@pytest.mark.network` (the marker form that actually affects test collection) — 0 matches across all four new test files. The criterion is satisfied; the spec just over-greps the prose-only mention.

## User Setup Required

None. The four new modules are pure Python; no `pip install` step needed beyond what the Phase 1 + Plan 02-01 baselines already require. Plans 02-03 / 02-04 / 02-05 will exercise the `streamlit` / `mediapipe` / `opencv-python` pins added in Plan 02-01; this plan does not require them at any execution path.

## Verification Output (raw)

```
=== [1] All four perception tests ===
......................................                                   [100%]
38 passed in 0.05s

=== [2] All four import gates ===
imports OK

=== [3] No cv2/mediapipe/numpy imports in any new file ===
perception/gesture_classifier.py:0
perception/affect_classifier.py:0
perception/debounce.py:0
perception/simulated_cue.py:0
tests/test_gesture_classifier.py:0
tests/test_affect_classifier.py:0
tests/test_debounce.py:0
tests/test_simulated_cue.py:0

=== [4] No @pytest.mark.network marker in any new test ===
0 matches across all four new files (rg -c '@pytest\.mark\.network' tests/test_gesture_classifier.py tests/test_affect_classifier.py tests/test_debounce.py tests/test_simulated_cue.py)

=== [5] Phase 1 smoke regression check ===
env -u GROQ_API_KEY python3 -m pytest -q tests/test_pipeline_smoke.py --smoke-offline
-> 6 passed, 3 skipped, 3 warnings in 35.88s   (matches Phase 1 contract)

=== [6] Combined offline suite ===
env -u GROQ_API_KEY python3 -m pytest -q --smoke-offline
-> 44 passed, 3 skipped, 3 warnings in 15.21s  (6 Phase 1 + 38 Phase 2 perception)

=== [hard-rule] perception import discipline ===
python3 -c "import sys; import perception;
            assert 'cv2' not in sys.modules;
            assert 'mediapipe' not in sys.modules;
            print(perception.CueEvent)"
-> <class 'perception.types.CueEvent'>

=== [must_haves.truths] all 10 verified explicitly via inline scripted check ===
truth-1  OK: thumbs_up landmarks -> thumbs_up
truth-2  OK: thumbs_down landmarks -> thumbs_down
truth-3  OK: open palm -> None
truth-4  OK: mouth-uplift after baseline -> smile
truth-5  OK: 2 yaw flips of >8deg within 1.5s -> head_shake
truth-6  OK: 2 pitch flips of >6deg within 1.5s -> head_nod_neg
truth-7  OK: identical-label runs collapsed
truth-8  OK: within-DEBOUNCE_MS=600 suppression
truth-9  OK: inline 8-event default sequence yielded when no JSONL
truth-10 OK: unknown persona_id raises ValueError
```

All six plan-level checks pass. All ten must_haves.truths verified explicitly.

## Next Phase Readiness

- **Wave 3 (Plan 02-03 — Live MediaPipe pipeline + CueStream) unblocked.** `perception.mediapipe_pipeline.CueStream` will import:
  - `from perception.gesture_classifier import classify_hand` (per-frame rule check on hand landmarks)
  - `from perception.affect_classifier import AffectClassifier` (per-frame state update on face landmarks)
  - `from perception.debounce import debounce` (collapse the producer-thread event stream)
  - `from perception.simulated_cue import SimulatedCueSource` (the SIMULATED-mode branch of `CueStream`)
  All four import surfaces exist and are tested. The lazy-import factory in `perception/__init__.py` (Plan 02-01) becomes a fully-wired class once 02-03 ships `mediapipe_pipeline.py`.
- **Wave 4 (Plan 02-04 — Streamlit shell) unblocked.** The shell can already `from perception import CueEvent` for type hints and prepare a `cue_mode` toggle; the toggle's `Simulated` branch can wire `SimulatedCueSource(persona_id).stream()` directly without waiting for 02-03.
- **Phase 4 eval (CUE-05 contract) unblocked.** CUE-05 requires "the simulated-cue fallback mode is the only mode used during headless evaluation". `SimulatedCueSource` now exists and emits a deterministic, persona-aware event stream — no further perception work is needed before Phase 4 starts.
- **No carried-forward blockers.** STATE.md will advance to Plan 03 of Phase 02 after this commit.

## Self-Check: PASSED

Verified the eight created files exist at the declared paths:

```
[ -f perception/gesture_classifier.py ]  -> FOUND
[ -f perception/affect_classifier.py ]   -> FOUND
[ -f perception/debounce.py ]            -> FOUND
[ -f perception/simulated_cue.py ]       -> FOUND
[ -f tests/test_gesture_classifier.py ]  -> FOUND
[ -f tests/test_affect_classifier.py ]   -> FOUND
[ -f tests/test_debounce.py ]            -> FOUND
[ -f tests/test_simulated_cue.py ]       -> FOUND
```

Verified all eight task commits present in `git log`:

```
56a8af4  test(02-02): add failing test for gesture_classifier (CUE-01)         FOUND
7ccb948  feat(02-02): implement gesture_classifier finger-state rules (CUE-01) FOUND
7568de9  test(02-02): add failing test for affect_classifier (CUE-02)          FOUND
7d2a0dd  feat(02-02): implement AffectClassifier (CUE-02)                      FOUND
0171c71  test(02-02): add failing test for debounce generator (CUE-03)         FOUND
d8f772a  feat(02-02): implement debounce generator (CUE-03)                    FOUND
aa66d35  test(02-02): add failing test for SimulatedCueSource (CUE-05)         FOUND
262f92c  feat(02-02): implement SimulatedCueSource (CUE-05)                    FOUND
```

Verified Phase 1 smoke green (`6 passed, 3 skipped`); combined offline suite green (`44 passed, 3 skipped`); `import perception` does not load cv2/mediapipe.

## TDD Gate Compliance

The plan declares `type: execute` (not `type: tdd`) at the plan-level, but every task carries `tdd="true"`. Per task, the RED→GREEN sequence is observable in `git log`:

| Task | RED commit (test) | GREEN commit (feat) | Order correct? |
|------|-------------------|---------------------|----------------|
| 1 | `56a8af4` test(02-02): gesture_classifier | `7ccb948` feat(02-02): gesture_classifier | YES |
| 2 | `7568de9` test(02-02): affect_classifier  | `7d2a0dd` feat(02-02): affect_classifier  | YES |
| 3 | `0171c71` test(02-02): debounce           | `d8f772a` feat(02-02): debounce           | YES |
| 4 | `aa66d35` test(02-02): simulated_cue      | `262f92c` feat(02-02): simulated_cue      | YES |

Each RED commit was verified to actually fail at commit time (`ModuleNotFoundError: No module named 'perception.<module>'`) before the GREEN commit was written. No REFACTOR commits were needed — the GREEN implementations were already minimal.

---
*Phase: 02-multimodal-streamlit-demo*
*Completed: 2026-05-02*
