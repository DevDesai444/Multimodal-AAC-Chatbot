---
phase: 02-multimodal-streamlit-demo
plan: 01
subsystem: perception
tags: [perception, mediapipe, streamlit, dataclass, lazy-import, package-skeleton]

# Dependency graph
requires:
  - phase: 01-pipeline-core
    provides: pipeline.config.CUE_LABELS (closed cue vocabulary, sealed)
  - phase: 01-pipeline-core
    provides: pipeline/__init__.py lazy-import factory shape (mirrored)
provides:
  - perception package importable on stock Python 3.11 (cv2 / mediapipe NOT loaded)
  - CueEvent dataclass (frozen, two fields: label str, ts_ms int)
  - perception.config single source of truth for 20 thresholds
  - CueStream lazy-factory placeholder (raises ModuleNotFoundError until 02-03)
  - requirements.txt extended with streamlit / mediapipe / opencv-python pins
affects:
  - 02-02 (gesture + affect classifier — imports perception.config thresholds)
  - 02-03 (mediapipe pipeline + simulated cue + debounce — supplies CueStream class, consumes CueEvent)
  - 02-04 (Streamlit shell — imports CueEvent for type hints, CueStream factory)
  - 02-05 (demo dry-run — needs perception package importable)
  - phase 03 (gaze trigger BON-03 will add IRIS_* constants to perception.config)

# Tech tracking
tech-stack:
  added:
    - streamlit>=1.30,<2.0
    - mediapipe>=0.10,<1.0
    - opencv-python>=4.8,<5.0
  patterns:
    - Lazy-import factory function (mirrored from pipeline/__init__.py respond)
    - Frozen dataclass for hashable event records
    - Single-source-of-truth flat-namespace config module
    - Call-site import for cross-package constants (no re-export of CUE_LABELS)

key-files:
  created:
    - perception/__init__.py
    - perception/types.py
    - perception/config.py
  modified:
    - requirements.txt

key-decisions:
  - "Frozen dataclass over TypedDict for CueEvent — needs hashability for debounce comparisons"
  - "Lazy-factory function over class import — keeps cv2/mediapipe out of sys.modules on `import perception`"
  - "Two CueEvent fields only (label, ts_ms) — matches UI-SPEC session-state contract; no confidence/source"
  - "Do NOT re-export pipeline.config.CUE_LABELS — call-site import discipline keeps Phase 1 sealed"
  - "20 thresholds flat-namespaced in perception.config — every value pinned from 02-CONTEXT.md table"

patterns-established:
  - "Lazy-import package surface: heavy dep imports deferred to factory body, not module top"
  - "Threshold module: docstring cites CONTEXT.md as source of truth + REQ-IDs in comments"
  - "Frozen dataclass for event records emitted by streaming generators"

requirements-completed: [CUE-01, CUE-02, CUE-03, CUE-05, CUE-06]

# Metrics
duration: ~3.5min
completed: 2026-05-02
---

# Phase 02 Plan 01: Perception Scaffold Summary

**Perception package skeleton with frozen CueEvent dataclass, 20 single-source-of-truth thresholds, and lazy-import factory keeping cv2/mediapipe out of sys.modules — Phase 2 Wave 1 unblocked for parallel waves.**

## Performance

- **Duration:** ~3.5 min (210 s wall clock, including Phase 1 smoke regression run)
- **Started:** 2026-05-02T04:04:41Z
- **Completed:** 2026-05-02T04:08:11Z
- **Tasks:** 4 / 4
- **Files modified:** 4 (1 modified, 3 created)

## Accomplishments

- `perception/` package importable on a stock Python 3.11 install with NO cv2 or mediapipe loaded into `sys.modules` (verified). Heavy CV deps stay deferred until `CueStream(...)` is actually called — the entire premise of the lazy-import scaffold per PATTERNS.md.
- `CueEvent` is a frozen, hashable dataclass with exactly two fields (`label: str`, `ts_ms: int`) — matches the streaming-generator contract for `perception.debounce` (Plan 02-03) and the UI-SPEC session-state keys `last_cue_label` / `last_cue_age_s` (Plan 02-04).
- `perception.config` exposes 20 numeric thresholds — every concrete value from 02-CONTEXT.md `<specifics>` is pinned (`FRAME_HZ=10`, `DEBOUNCE_MS=600`, `CUE_FRESHNESS_MS=2000`, smile / shake / nod constants, webcam frame size, queue cap, latency badge bands).
- `requirements.txt` extended with `streamlit>=1.30,<2.0`, `mediapipe>=0.10,<1.0`, `opencv-python>=4.8,<5.0` — all 8 Phase 1 pins preserved verbatim, no third-party Streamlit components added (UI-SPEC Registry Safety enforced).
- Phase 1 smoke regression: `6 passed, 3 skipped` (`tests/test_pipeline_smoke.py --smoke-offline`) — green, no Phase 2 perception scaffolding leaked into the Phase 1 surface.

## Task Commits

Each task committed atomically on `main`:

1. **Task 1: Append Phase 2 dependencies to requirements.txt** — `d6397b4` (chore)
2. **Task 2: Create perception/types.py with CueEvent dataclass** — `a965c89` (feat)
3. **Task 3: Create perception/config.py with all thresholds** — `f7f518e` (feat)
4. **Task 4: Create perception/__init__.py with lazy-import package surface** — `ed27844` (feat)

**Plan metadata commit:** to be created with this SUMMARY + STATE.md + ROADMAP.md updates.

## Files Created/Modified

- `requirements.txt` — appended 3 Phase 2 pins; preserves 8 Phase 1 pins verbatim
- `perception/__init__.py` — package init; eager `from perception.types import CueEvent`; deferred-import `CueStream(*args, **kwargs)` factory mirroring `pipeline.__init__.respond`; `__all__ = ["CueStream", "CueEvent"]`
- `perception/types.py` — `@dataclass(frozen=True) class CueEvent` with `label: str` + `ts_ms: int`; module docstring names CUE-01/02/03/05/06
- `perception/config.py` — 20 thresholds across 6 sections (frame capture, debounce, freshness, gesture, affect, queue/streamlit); docstring explicitly directs callers to `pipeline.config.CUE_LABELS` for the closed cue vocabulary

## Decisions Made

- **Frozen dataclass over TypedDict for `CueEvent`.** `pipeline/types.py` uses TypedDict for protocol-style structural shapes, but `perception` events flow through `debounce` generators that compare `last_label == ev.label` and pass events around as values. Frozen dataclass gives hashability (`@st.cache_resource` keys, `set` membership) and immutability (no copy-on-mutation surprises in the producer thread) without buying a serialization story we don't yet need.
- **Lazy-factory function for `CueStream` rather than class re-export.** The whole point of the scaffold is that `import perception` works on a machine without the CV stack — re-exporting the class via `from perception.mediapipe_pipeline import CueStream` at the top of `__init__.py` would defeat that. The factory shape mirrors `pipeline.__init__.respond` precisely (PATTERNS.md "exact" match).
- **Refused to re-export `pipeline.config.CUE_LABELS` in `perception.config`.** PATTERNS.md "Constants imported, never inlined" rule + 02-CONTEXT.md hard rule that Phase 1 stays the single source of truth for the closed cue vocabulary. Downstream perception modules will use `from pipeline.config import CUE_LABELS` at the call site (e.g. `gesture_classifier` translating `thumbs_down` → `head_nod_neg`).
- **Two `CueEvent` fields only — no `confidence`, no `source`.** UI-SPEC session-state contract pins `last_cue_label` (str) and `last_cue_age_s` (float) as the only cue-related session-state keys; adding `confidence` / `source` would either bloat the session-state shape or get dropped on the way to the badge — pure dead weight at this phase boundary.

## Deviations from Plan

None — plan executed exactly as written.

The plan file specified the exact content for all three new files; the executor wrote each verbatim. The verification block specified five phase-level checks; all five passed on first run. No Rule 1 (bug fix), Rule 2 (missing critical functionality), or Rule 3 (blocking issue) deviations were triggered. CLAUDE.md hard rules (training-free, latency budget, OOS folder) were not violated by any task action.

**Total deviations:** 0
**Impact on plan:** Plan executed exactly as written; no scope creep or auto-fixes needed.

## Issues Encountered

- **Heredoc shell quoting on Task 4 commit.** The first attempt at `git commit -m "$(cat <<'EOF' ... EOF)"` for Task 4 hit a bash parser error because the body contained an apostrophe inside a single-quoted heredoc. Resolved by writing the message to `/tmp/02-01-task4-commit.txt` and using `git commit -F /tmp/02-01-task4-commit.txt`. Working tree was untouched (the failed commit didn't stage or partially stage anything — `git status` confirmed pre-commit state). No code change; commit succeeded on second attempt with identical message content.

## User Setup Required

None — no external service configuration required for this plan. The new dependencies (`streamlit`, `mediapipe`, `opencv-python`) only need to be installed (`pip install -r requirements.txt`) when Plans 02-03 / 02-04 / 02-05 are executed. Plan 02-01 deliberately does NOT require them at import time — that is the entire point of the lazy-import scaffold.

## Verification Output (raw)

```
=== Plan-level verification per <verification> block ===
[1] perception + config import gate
    python3 -c "import perception; from perception import CueEvent, CueStream;
                from perception import config; assert config.FRAME_HZ == 10; print('OK')"
    -> OK

[2] lazy-import discipline (cv2/mediapipe not loaded)
    python3 -c "import sys; import perception;
                assert 'cv2' not in sys.modules;
                assert 'mediapipe' not in sys.modules; print('OK')"
    -> OK

[3] requirements pin
    grep -c '^streamlit>=1.30,<2.0$' requirements.txt -> 1
    -> OK

[4] no CUE_LABELS duplication in perception/config.py
    python3 -c "from perception import config;
                assert not hasattr(config, 'CUE_LABELS');
                assert 'pipeline.config.CUE_LABELS' in config.__doc__; print('OK')"
    -> OK

[5] Phase 1 smoke regression check
    env -u GROQ_API_KEY python3 -m pytest -q tests/test_pipeline_smoke.py --smoke-offline
    -> 6 passed, 3 skipped, 3 warnings in 18.29s  (matches Phase 1 contract)
```

All five phase-level checks pass. Mandatory hard-rule check `python3 -c "import perception; print(perception.CueEvent)"` returns `<class 'perception.types.CueEvent'>`.

## Next Phase Readiness

- **Wave 2 (Plan 02-02 — Gesture + Affect classifiers) unblocked.** Both classifiers can `from perception.config import SMILE_UPLIFT_PCT, HEAD_SHAKE_*, HEAD_NOD_*, THUMBS_UP_CONSECUTIVE_FRAMES` and emit `from perception.types import CueEvent` records. No file from this plan needs revision before 02-02 executes.
- **Wave 3 (Plan 02-03 — Debounce + Simulated cue + MediaPipe pipeline) unblocked.** The lazy-factory in `perception/__init__.py` references `perception.mediapipe_pipeline.CueStream` — Plan 02-03 supplies that module and the `CueStream(*args, **kwargs)` placeholder becomes a fully-wired class.
- **Wave 4 (Plan 02-04 — Streamlit shell) unblocked.** The shell can `from perception import CueEvent, CueStream` for type hints and `@st.cache_resource` factory wiring; the cue-mode FOLD acceptance criterion in 02-04 only requires the import to succeed (it does not call `CueStream()` directly until Plan 02-03 has shipped).
- **No carried-forward blockers.** STATE.md will advance to Plan 02 of Phase 02 after this commit.

## Self-Check: PASSED

Verified `requirements.txt`, `perception/__init__.py`, `perception/types.py`, `perception/config.py` all exist and contain expected content. Verified all four task commits (`d6397b4`, `a965c89`, `f7f518e`, `ed27844`) present in `git log`. Verified Phase 1 smoke green. Verified `import perception` does not load cv2/mediapipe.

---
*Phase: 02-multimodal-streamlit-demo*
*Completed: 2026-05-02*
