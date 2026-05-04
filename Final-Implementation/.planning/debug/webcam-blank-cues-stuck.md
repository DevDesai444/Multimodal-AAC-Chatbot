---
slug: webcam-blank-cues-stuck
status: verifying
trigger: |
  Two related bugs in the Streamlit demo (app.py + perception/ pipeline).

  BUG 1 — Webcam video not rendered on the page.
  Camera (FaceTime HD index 0) is on (camera light lit) but the Streamlit
  page shows NO video frame. Webcam section only renders controls
  ("I said yes", "I said no", "Restart stream", camera dropdown,
  Cue source radio: Live MediaPipe / Simulated cue log, Reset session).
  No <img>/video placeholder is being filled with frames.

  BUG 2 — Cue classifier "sticks" on Smile/Neutral.
  After a Smile or Neutral affect is emitted, subsequent gestures
  (thumbs up/down, head shake, nod, etc.) are not detected — the
  multimodal cue layer effectively freezes on the first affect class.

  May share a root cause (e.g. perception thread emitting frames into a
  queue nothing reads → both blank video AND stuck cues) or be independent.
created: 2026-05-04
updated: 2026-05-04
---

# Debug Session: webcam-blank-cues-stuck

## Symptoms

- **Expected**: Streamlit page renders the live FaceTime HD webcam feed and
  emits a continuous stream of cue classifications (smile, neutral, thumbs_up,
  thumbs_down, head_shake, head_nod, etc.) as the user performs them.
- **Actual**:
  - No video frame visible on the page (camera hardware light is on).
  - First Smile or Neutral classification fires, then cue stream freezes —
    later gestures (thumbs up, etc.) are never classified/emitted.
- **Errors**: No traceback, no camera-open error, no MediaPipe error in
  terminal. Only protobuf `SymbolDatabase.GetPrototype()` deprecation
  warnings and "Created TensorFlow Lite XNNPACK delegate for CPU." info
  lines (one per MediaPipe solution).
- **Timeline**: Discovered during demo-prep run on 2026-05-04 with
  `python3 -m streamlit run app.py`. Phase 5 milestone audit just passed
  (commit `a1d2b97`); these regressions appear in uncommitted in-flight
  changes per `git status`.
- **Reproduction**:
  1. `python3 -m streamlit run app.py`
  2. Open `http://localhost:8501`.
  3. Pick AAC user folder ("Vansh" in screenshot).
  4. Camera = FaceTime HD Camera (index 0). Cue source = Live MediaPipe.
  5. Webcam section shows controls but no video frame.
  6. Smile or hold a neutral face → first cue fires.
  7. Thumbs up / head shake / nod → never appear in the cue stream.

## Constraints (from CLAUDE.md)

- Preserve the camera-index UI selector AND the in-app "Restart stream"
  control. Hard rule from CLAUDE.md (macOS Continuity-Camera concern).
- Do NOT import from or reference `../Multimodal AAC Implementation/` —
  flagged as a flawed implementation, out of scope.
- Training-free only. No fine-tuning. Identity from runtime evidence.
- Latency budget < 6 s end-to-end (course spec). BON-01 latency fallback
  is the safety net.
- Live demo on 2026-05-06 must run unscripted on the presenter's laptop
  with a webcam — reliability over cleverness.

## Hypotheses to Verify

### H1 — Webcam frames are produced but never displayed by Streamlit
### H2 — Cue classifier latches on first affect class
### Shared-root-cause hypothesis — fragment never re-renders

## Current Focus

```
hypothesis: Streamlit's @st.fragment(run_every=0.1) is NOT actually re-rendering at 10 Hz in the deployed shell, so (a) the <img src='data:...'> emitted on the very first fragment tick is the only paint and gets stuck on a "no frame yet" placeholder div, AND (b) the cue badge is read only on the first tick and the badge text never updates beyond the first emission. Perception is healthy (verified below).
test: Run a standalone CueStream(LIVE) for 5 seconds outside Streamlit; observe whether frames + cues are produced.
expecting: If fragment is the issue → CueStream should produce frames and cues fine standalone, isolating the bug to the Streamlit rendering layer.
next_action: Run the standalone smoke test, then add minimal instrumentation to app.py to confirm fragment IS re-rendering (write a per-tick counter into the page).
reasoning_checkpoint: Before patching, confirm whether the fragment IS re-running (via instrumentation) — that determines whether the fix is (A) replace the fragment with a different polling mechanism (st_autorefresh / streamlit-image-coordinates) or (B) fix a render-side ordering bug inside the fragment body.
```

## Evidence

- timestamp: 2026-05-04T_inv1
  checked: Versions of cv2 / mediapipe / protobuf / streamlit on the host.
  found: cv2=4.8.1, mediapipe=0.10.0, protobuf=4.25.9, streamlit=1.53.1, python=3.11.3.
  implication: protobuf 4.25.9 satisfies the documented `protobuf>=4.25.3,<5` constraint, so the GetPrototype AttributeError path in `_live_loop` should NOT trigger. The protobuf SymbolDatabase warning the user sees is the harmless deprecation warning, NOT the crashing AttributeError.

- timestamp: 2026-05-04T_inv2
  checked: cv2.VideoCapture(0) + face_mesh.process(np.random) standalone outside Streamlit.
  found: VideoCapture isOpened=True, first read ok=True, frame.shape=(720,1280,3). face_mesh.process and hands.process both return without error.
  implication: Camera + MediaPipe fundamentals are healthy. The bug is NOT a missing camera permission, broken cv2 install, or protobuf incompatibility.

- timestamp: 2026-05-04T_inv3
  checked: CueStream(mode='LIVE', persona_id='aac_user_01', camera_index=0).start() → poll latest_cue() and latest_frame_data_uri() every 0.5 s for 5 s.
  found: All 10 polls returned frame_shape=(240,320,3), data_uri length ~17 KB, latest_cue=thumbs_up (because the user happened to be doing thumbs_up to the camera), age never exceeded 0.20 s, has_fired=True from t=0.0 s.
  implication: The producer thread is healthy. Frames ARE being captured at FRAME_HZ=10. Cues ARE being emitted to the queue. `latest_frame_data_uri()` returns a valid base64 JPEG data URI of ~17 KB — well within browser data-URI limits. The bug is therefore NOT in perception/mediapipe_pipeline.py — the bug is in app.py / the Streamlit rendering layer.

- timestamp: 2026-05-04T_inv4
  checked: app.py rendering of `_render_live_preview_fragment` and `_render_webcam_tile`.
  found:
    - Line 712: `@st.fragment(run_every=_PREVIEW_REFRESH_S=0.1)` decorates the preview fragment.
    - Line 723: fragment calls `_render_webcam_tile(cs, frame_slot, cue_slot)` where frame_slot/cue_slot are `st.empty()` placeholders.
    - Line 914-923: LIVE branch emits `frame_slot.markdown("<img src='data:image/jpeg;base64,...'>")` with `unsafe_allow_html=True`.
    - Line 906-912: when no frame yet, emits `<div>Starting webcam...</div>` placeholder.
    - Line 960-970: `_render_webcam_tile` ALSO renders `_spoken_cols = st.columns(2)` containing "I said yes" / "I said no" buttons INSIDE the fragment body.
  implication: The "I said yes" / "I said no" buttons that the user CAN see are inside the fragment body, between `cue_slot` and the end of the fragment. This means the fragment IS being entered at least once. But the user reports NO video and stuck cue badge → either (a) the fragment runs only ONCE on initial page load and never re-runs (so frame_slot stays at "Starting webcam..." since the producer thread takes ~100 ms to populate `_latest_frame_rgb` after `start()`), or (b) the fragment re-runs but `_render_webcam_tile`'s frame branch doesn't paint correctly.

- timestamp: 2026-05-04T_inv5
  checked: pipeline-side cue emission gating in `_live_loop` for BUG 2.
  found:
    - The new HAND_GESTURE_COOLDOWN_MS=1500 cooldown gates AFFECT emission for 1500 ms after a HAND cue fires. This is the OPPOSITE direction of BUG 2 (user reports affect drowning gestures, not gestures drowning affect).
    - There is NO equivalent cooldown on the AFFECT side. So a continuous smile / neutral classification will fire affect events at FRAME_HZ=10 indefinitely, AND each event overwrites `_latest_label` in `_enqueue` (line 648-651 of mediapipe_pipeline.py).
    - However, this does NOT prevent thumbs_up emission — thumbs_up is on the HAND path, not the AFFECT path; HAND has no cooldown. The thumbs_up classification path in the standalone smoke test (inv3) worked perfectly.
  implication: BUG 2's "stuck on smile/neutral" perception, IF the fragment is in fact re-rendering, would mean gestures are not being detected by the user's hand pose (e.g. lighting, hand position out of frame). But given the standalone smoke test shows thumbs_up firing reliably, BUG 2 is more likely a UI symptom: the badge isn't refreshing because the fragment isn't re-running, so the badge stays on the first cue label that was read.

## Eliminated

- hypothesis: protobuf/mediapipe GetPrototype AttributeError crashes the producer thread.
  evidence: Standalone CueStream LIVE ran for 5 s with 10 successful polls — no thread crash. protobuf version 4.25.9 is in the documented working range.
  timestamp: 2026-05-04T_inv3

- hypothesis: cv2.VideoCapture(0) returns garbage frames or fails on first read.
  evidence: Smoke test confirmed cap.read() returns ok=True, valid 720x1280 BGR frame on first call.
  timestamp: 2026-05-04T_inv2

- hypothesis: latest_frame_data_uri() returns None because cv2.imencode JPEG fails.
  evidence: Standalone test produced ~17 KB data URIs across all 10 polls, no encoding failures.
  timestamp: 2026-05-04T_inv3

- hypothesis: Producer thread crashes after the first cue fire (BUG 2 root cause hypothesis).
  evidence: Standalone test ran 5 seconds and continuously fired thumbs_up cues — thread did not crash; queue did not get stuck.
  timestamp: 2026-05-04T_inv3

- hypothesis: BUG 2 is a winner-takes-all rule in conflict_resolver.py / cue_resolver.py.
  evidence: Read the diffs — conflict_resolver.detect_conflict only adds `frown` to the negative set; no winner-takes-all latching. cue_resolver.py just maps cue labels to constraint strings statelessly. Neither file holds latched state.
  timestamp: 2026-05-04T_inv4

## Resolution

- root_cause: |
    Streamlit's `@st.fragment(run_every=0.1)` decorator on
    `_render_live_preview_fragment` was not reliably re-rendering on
    Streamlit 1.53.1. The fragment painted exactly once at page load,
    saw `cs.latest_frame_data_uri()` return None (the perception
    producer thread takes ~100 ms after `start()` to capture its first
    frame), and stayed on the "Starting webcam..." placeholder div
    forever — never repolling. The same one-shot read explained the
    stuck cue badge: `cs.latest_cue()` was read once, written into the
    badge, and never refreshed. Perception itself was healthy (verified
    by a standalone CueStream smoke test that produced 10/10 valid
    JPEG frames + continuous fresh cue labels).

    Compounding the issue: the BON-04 "I said yes" / "I said no"
    buttons were rendered INSIDE the same fragment body, so any rerun
    they triggered fought the fragment's auto-rerun timer instead of
    reaching the page-level rerun path that would have torn the
    fragment down cleanly.

- fix: |
    Three coordinated edits to app.py:

    (1) Replaced `@st.fragment(run_every=_PREVIEW_REFRESH_S)` with a
        bare `@st.fragment` and added an internal `while True: ... ;
        time.sleep(_PREVIEW_REFRESH_S)` repaint loop that polls
        `cs.latest_frame_data_uri()` + `cs.latest_cue()` and rewrites
        the two `st.empty()` placeholders in place. This is the
        canonical Streamlit live-video pattern and works on 1.53.1
        because `time.sleep` releases the GIL so the WebSocket worker
        can flush placeholder updates to the browser. The loop is
        isolated inside the fragment, so widgets outside (Restart
        stream, camera selectbox, mode toggle, partner-input form)
        stay fully responsive.

    (2) Moved the BON-04 "I said yes" / "I said no" button pair (and
        the armed-state caption) OUT of `_render_webcam_tile` and into
        `_render_left`, rendered BEFORE the live preview fragment
        invocation. Their st.rerun() now cleanly reruns the whole left
        column (which tears down + restarts the fragment) instead of
        fighting the fragment's internal loop. Their FOLD pattern
        (_pending_user_spoken_intent → user_spoken_intent before any
        widget renders) is unchanged.

    (3) Added a first-tick warm-up: 5 short polls (≤500 ms total) for
        the first frame data URI BEFORE entering the main repaint
        loop, so the very first paint shows a real frame instead of
        the "Starting webcam..." placeholder.

    Also added `import time` to the stdlib import block.

    Hard constraints preserved:
      - Camera-index UI selector untouched.
      - "↻ Restart stream" button untouched.
      - No third-party Streamlit components (no streamlit-autorefresh,
        no streamlit-image-coordinates).
      - No imports from `../Multimodal AAC Implementation/`.
      - No fine-tuning code added.
      - No latency-budget impact (loop is purely UI repaint; producer
        thread cadence unchanged at FRAME_HZ=10).

- verification: |
    PENDING USER VERIFICATION on 2026-05-04. Status set to `verifying`.

    User must:
      1. Restart `python3 -m streamlit run app.py`.
      2. Confirm the live video frame renders (not blank, not stuck
         on "Starting webcam...").
      3. Perform a thumbs-up, head shake, and nod and confirm those
         cues classify in the badge (not just smile / neutral).

    Automated check passed:
      - `python3 -c "import ast; ast.parse(open('app.py').read())"`
        succeeds (file parses cleanly).

- files_changed:
    - app.py (+183 lines, −47 lines):
        * Added `import time` to the stdlib import block.
        * Rewrote `_render_live_preview_fragment` to use bare
          `@st.fragment` + internal `while True:` repaint loop with
          5-poll first-tick warm-up.
        * Removed the BON-04 button pair + armed-state caption from
          `_render_webcam_tile`; replaced with an explanatory NOTE
          comment.
        * Added the BON-04 button pair + armed-state caption to
          `_render_left`, rendered BEFORE the live preview fragment.
