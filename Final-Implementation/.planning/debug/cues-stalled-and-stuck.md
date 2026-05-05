---
slug: cues-stalled-and-stuck
status: verifying
trigger: |
  Two bugs surfaced after commit 3c998f8 (streamlit-webrtc browser display).
  Live demo on 2026-05-06 (in 36 hours).

  BUG-A — Simulated cue mode stuck on "smile". User: "Simulated cues
  should change after some time like real simulated thing currently it
  is only stuck to smile."

  BUG-B — Live MediaPipe completely dead. User: "Live MediaPipe cues are
  not working in real time, also not working at all. 'cue: — (waiting)
  Live stream stalled — click ↻ Restart stream.' is being shown."
   - Cue badge "(waiting)" → cs.has_fired() False → no event ever emitted.
   - Stalled banner → cs.is_healthy() False.

  User explicit constraint: "While you are solving the bug, I need you
  to do changes to solve the bug, but not break anything else."
created: 2026-05-04
updated: 2026-05-04
---

# Debug Session: cues-stalled-and-stuck

## Symptoms

- **Expected**:
  - Simulated cue mode: cue badge cycles through smile/neutral/frown/gaze/
    thumbs_up over time (pre-canned JSONL replay).
  - Live MediaPipe mode: cue badge updates from real-time webcam analysis;
    cs.is_healthy() True after a few seconds.
- **Actual**:
  - Simulated mode: badge stuck on "smile", never advances.
  - Live MediaPipe mode: badge stuck on "(waiting)", yellow banner says
    "Live stream stalled — click ↻ Restart stream."

## Hypotheses

### H-A1 (Simulated): cue badge re-read cadence
After the architectural pivot deleted `@st.fragment` from the live
preview, the cue badge only re-reads `cs.latest_cue()` when the script
naturally reruns (Submit, button clicks). Even if the simulated thread
is faithfully cycling cues every few seconds, the UI won't reflect them
until the next user interaction. So "stuck on smile" might mean "the
LAST snapshot was smile" — not actually stuck.

### H-A2 (Simulated): producer thread not cycling
The simulated source might be emitting one cue then halting (no time
loop, no JSONL rotation). Verify by reading `_simulated_loop` /
`_SimulatedSource` in perception/mediapipe_pipeline.py.

### H-B1 (Live): macOS dual-camera-tap conflict
streamlit-webrtc (added in 3c998f8) taps the camera via the browser's
WebRTC stack. cv2.VideoCapture(0) in the Python perception thread may
fail to open or read empty frames because the browser holds an
exclusive AVFoundation session.

### H-B2 (Live): silent error swallowing in _live_loop
Even before streamlit-webrtc, the producer thread has try/except blocks
that may silently swallow camera-open failures. cs.is_healthy() False
+ no log message = silent failure.

### H-B3 (Live): camera permission issue at the OS level
macOS may have only granted camera permission to the browser (Streamlit
runs in browser → asks for permission → granted), not to the Python
process. cv2.VideoCapture(0) returns a "camera not available" silently.

## Constraints (CLAUDE.md)

- Camera-index UI selector + ↻ Restart stream button MUST exist (kept).
- Right column Demo pane MUST render (works).
- Training-free.
- No imports from `../Multimodal AAC Implementation/`.
- Live demo on 2026-05-06.
- DO NOT BREAK working features: streamlit-webrtc display, ChromaDB
  ingest, retrieval/rerank/generation, ingest-time pre-warm, gaze/frown
  threshold tune, layout, Submit pipeline.

## Current Focus

```
hypothesis: BUG-A is H-A1 confirmed (no fragment / no auto-rerun in app.py — simulated thread DOES cycle correctly at 1.5s, UI just never re-reads). BUG-B is H-B1 confirmed at the symptom level (cv2 standalone probe SUCCEEDS, so failure is during streamlit-webrtc activity = dual-tap conflict).
test: 1) Read perception/simulated_cue.py + mediapipe_pipeline.py:_simulated_loop — DONE. Confirmed cycling. 2) Grep app.py for @st.fragment / run_every — DONE. Confirmed both are absent. 3) cv2 probe with Streamlit OFF — DONE. Returns opened=True, read=True, frame shape (720, 1280, 3).
expecting: surface checkpoint to user with safe options for each bug, get explicit per-bug approval before applying any edit (per session urgency).
next_action: AskUserQuestion checkpoint with options for BUG-A and BUG-B.
reasoning_checkpoint: User must approve each fix before applying. They said "do changes to solve the bug but not break anything else" — high bar for not regressing.
```

## Evidence

- timestamp: 2026-05-04 (investigator pass 1)
  source: perception/simulated_cue.py
  finding: SimulatedCueSource yields a 16-event DEFAULT_INLINE_SEQUENCE
    (thumbs_up, smile, neutral, head_shake, head_nod_neg, thumbs_down, ...).
    Each line stamps a synthetic ts_ms + yields immediately when replay=False.
- timestamp: 2026-05-04 (investigator pass 1)
  source: perception/mediapipe_pipeline.py:_simulated_loop (lines 340-385)
  finding: Producer thread loops correctly. SIMULATED_INTERVAL_S = 1.5 s
    between events, re-creates the source on iterator exhaustion, re-stamps
    ts_ms to time.time() on each enqueue, calls self._enqueue(fresh_ev).
    No bug here — the producer IS cycling cues every 1.5 s in the background.
- timestamp: 2026-05-04 (investigator pass 1)
  source: app.py — ARCHITECTURAL PIVOT block (lines 730-746) + _render_browser_video_tile
  finding: Comment explicitly says "Cue badge below the video stays Python-rendered
    (reads cs.latest_cue() + cs.has_fired()) and updates on natural script reruns
    (form submit, button click)". This is H-A1 confirmed BY DESIGN of the pivot —
    no fragment, no run_every, no rerun loop. Cue badge is rendered ONCE per
    script execution. Confirmed by grep: zero @st.fragment / run_every in app.py.
- timestamp: 2026-05-04 (investigator pass 1)
  source: cv2 probe with Streamlit NOT running
  finding: `python3 -c "import cv2; cap = cv2.VideoCapture(0); print('opened:', cap.isOpened()); ret, frame = cap.read(); print('read:', ret, None if frame is None else frame.shape); cap.release()"`
    output:
        opened: True
        read: True (720, 1280, 3)
    Camera works perfectly when nothing else is holding it. macOS camera
    permission is fine for the Python process.
- timestamp: 2026-05-04 (investigator pass 1)
  source: app.py:_render_browser_video_tile (lines 780-785)
  finding: webrtc_streamer is invoked with mode=SENDONLY and async_processing=True.
    streamlit-webrtc opens the browser's getUserMedia stream — which on macOS
    is the SAME physical camera that cv2.VideoCapture would tap. The comment
    on lines 738-741 claims "macOS allows two simultaneous consumers of the
    same physical camera; each gets its own frame stream." This is FALSE for
    the live preview path — AVFoundation grants exclusive access; the second
    tap either fails to open or reads empty frames.
- timestamp: 2026-05-04 (investigator pass 1)
  source: perception/mediapipe_pipeline.py:_preflight_live_imports (lines 140-196)
  finding: Preflight opens AND releases cv2.VideoCapture from the main thread,
    then _live_loop re-opens from the producer thread. If preflight runs BEFORE
    streamlit-webrtc has activated its browser stream (timing dependent), it
    succeeds; the producer thread then opens cv2.VideoCapture again, but by then
    the browser WebRTC stream may have started and grabbed the device. Either
    cap.isOpened() returns False (handled cleanly: log + return) OR cap.read()
    returns ok=False each frame (handled: time.sleep + continue forever).
    In the second case, _last_activity_ts_ms is NEVER updated → is_healthy()
    returns False after STREAM_HEALTH_WINDOW_S = 2 s → "Live stream stalled"
    banner. Producer thread is alive but spinning silently. No event fires
    → has_fired() False → "(waiting)" badge. Both symptoms match exactly.

## Eliminated

- H-A2: Producer thread IS cycling. Verified by code read of
  _simulated_loop. Not the cause of BUG-A.
- H-B3: macOS camera permission is fine for the Python process —
  proven by the standalone cv2 probe returning a real frame.

## Resolution

(awaiting user PASS/FAIL on hot-reload smoke test)

- root_cause:
  - BUG-A: app.py's cue badge has NO auto-rerun mechanism. Commit 3c998f8 (streamlit-webrtc pivot) deleted the @st.fragment that previously drove periodic re-reads of cs.latest_cue(). The simulated producer thread cycles correctly at 1.5s; the UI just doesn't re-read the value until the user interacts.
  - BUG-B: macOS dual-camera-tap conflict. streamlit-webrtc (browser-side getUserMedia) and cv2.VideoCapture (Python-side) compete for the same physical camera. The browser grabs the AVFoundation session first; the Python producer thread opens the device but cap.read() returns empty frames forever, never updating _last_activity_ts_ms or firing a cue event.
- fix: A1 + B2 — narrow auto-rerun fragment + WebRTC → MediaPipe bridge.
  - perception/mediapipe_pipeline.py:
    * Added third Mode value `BRIDGE` (alongside `LIVE`/`SIMULATED`).
      BRIDGE skips _preflight_live_imports (no cv2 / no camera open in
      the constructor) and spawns NO daemon thread.
    * `start()` for BRIDGE just records `_start_ts_ms` so is_healthy()
      has a startup-grace anchor; `stop()` closes lazily-built
      MediaPipe handles.
    * `is_healthy()` for BRIDGE relies on push_frame_rgb bumping
      `_last_activity_ts_ms`, with the same STREAM_HEALTH_WINDOW_S
      semantics as LIVE.
    * NEW public method `push_frame_rgb(frame_rgb, ts_ms=None)` —
      consumes a single RGB frame, bumps activity, throttles to every
      Nth frame (default N=3 ⇒ ~10 Hz at 30fps WebRTC delivery) before
      running MediaPipe; per-frame work is serialised via
      `_bridge_lock.acquire(blocking=False)` so concurrent callbacks
      drop rather than queue.
    * Hoisted per-frame classification logic out of `_live_loop` into
      a shared helper `_process_one_frame_rgb(...)`. Both LIVE and
      BRIDGE call it. `_live_loop` itself is PRESERVED — same outer
      capture loop, same cv2.VideoCapture, same fallback for tests /
      eval harness / non-WebRTC environments.
    * Added `_LiveLoopState` shim + `last_hand_emit_ts_ms` property on
      CueStream so the helper's mutable per-frame state slot works
      uniformly for both modes.
  - app.py:
    * Added `import av` (lazy try/except) and `_AV_AVAILABLE` flag.
    * `_cue_stream` factory now picks BRIDGE for "Live MediaPipe"
      when `_AV_AVAILABLE`, else falls back to LIVE.
    * `_render_browser_video_tile` builds a `video_frame_callback`
      that converts `av.VideoFrame` → ndarray RGB via
      `frame.to_ndarray(format="rgb24")` and calls
      `cs.push_frame_rgb(rgb)`. The callback is silent on exceptions
      (logs are owned by CueStream) and never re-raises.
    * `webrtc_streamer` now uses `WebRtcMode.SENDRECV` whenever the
      callback is wired (so frames are decoded for our handler);
      `SENDONLY` otherwise (preserves the simulated-mode display path).
    * NEW `@st.fragment(run_every=2.0)` helper
      `_render_cue_badge_fragment(cs)` wraps the cue pill render so
      `cs.latest_cue()` is re-read every 2 s without rerunning the
      whole script. Fragment scope is intentionally minimal (just the
      pill) to avoid layout-blocking.
- verification: (pending user smoke test — restart Streamlit and verify
  per Step 7 below)
- files_changed:
  - app.py
  - perception/mediapipe_pipeline.py
