---
slug: browser-video-python-classify
status: verifying
trigger: |
  User-approved architectural pivot. Display layer is moving to browser-side
  HTML5 <video> + getUserMedia; Python OpenCV/MediaPipe pipeline keeps an
  INDEPENDENT cv2.VideoCapture tap for cue classification. The two layers
  share the same physical camera but consume frames separately.

  Prior fix (uncommitted) added two buttons that don't actually work:
  - "↻ Restart stream" — clicks but does nothing visible.
  - "↻ Refresh preview" — clicks but does nothing visible.

  Both buttons will be REMOVED by the architectural pivot. The bug is
  worth recording but the fix is the architecture change.

  User explicitly: "I do not want such buttons. See In the window show
  live video, but do not process frames of there. But take another input
  from camera in background but do not use them to classify cues."

  Translation: live video shown in UI for VISUAL polish only (no Python
  involvement). Background OpenCV/MediaPipe pipeline does ALL the cue
  classification on its own, independent camera frames.
created: 2026-05-04
updated: 2026-05-04
---

# Debug Session: browser-video-python-classify

## Symptoms

- **Expected**:
  - User picks a persona folder.
  - Live webcam feed shown in UI (browser-native, no Python).
  - Cue classification runs continuously in the background using cv2 +
    MediaPipe (already working, verified by prior debug session).
  - When user submits a partner utterance, cue badge reflects the
    most-recent classification from the background pipeline.
- **Actual** (current state with uncommitted prior fix):
  - "↻ Restart stream" button clicks have no visible effect.
  - "↻ Refresh preview" button clicks have no visible effect.
  - Live video tile is missing or stuck on first frame.
  - Cue classification still works in the background (verified prior),
    just isn't reflected reliably in the UI.
- **Errors**: None reported.
- **Timeline**:
  - dc231c6 — fix(app): use native @st.fragment(run_every=...) for live preview
  - UNCOMMITTED — prior session-manager added bare @st.fragment + Refresh
    preview button + ingest pre-warm. Buttons are broken; pre-warm works.
- **Reproduction**:
  1. `python3 -m streamlit run app.py`
  2. Pick persona folder (Vansh / Jeet).
  3. Click ↻ Restart stream → nothing visible happens.
  4. Click ↻ Refresh preview → nothing visible happens.

## Architectural target

### DISPLAY layer (NEW — browser-side)
- HTML5 `<video>` element embedded via
  `st.markdown(html_string, unsafe_allow_html=True)`.
- Inline JavaScript calls `navigator.mediaDevices.getUserMedia({video: true})`
  and assigns `stream` to `video.srcObject`.
- Browser handles the entire display loop. No Python involvement, no
  Streamlit reruns.
- Fixed width (e.g. 320px) to roughly match the previous Python-painted
  tile size.
- The DISPLAY frames are NEVER seen by Python — they live entirely in the
  browser's video element.

### CLASSIFICATION layer (UNCHANGED — Python-side)
- Existing `perception/mediapipe_pipeline.py` keeps running EXACTLY AS IS
  in its background thread.
- It taps the camera via `cv2.VideoCapture(camera_index)` independently.
- macOS allows multiple consumers of the same camera (browser via
  getUserMedia + Python via AVFoundation/cv2). Each consumer gets its
  own frame stream.
- The cue badge in the Streamlit UI reads `cs.latest_cue()` /
  `cs.is_healthy()` and updates whenever the script naturally reruns
  (form submit, button click).

### What gets DELETED
- `@st.fragment(run_every=...)` decorator — gone.
- `@st.fragment` (bare, with refresh button) — gone.
- Frame placeholder via `st.empty()` + Python-painted `<img src="data:...">` — gone.
- Warm-up poll for first frame — gone (no longer needed; browser handles its own video).
- "↻ Refresh preview" button — gone.
- Possibly the entire `_render_live_preview_fragment` function — replaced by a
  small `_render_browser_video_tile` helper that emits HTML/JS.

### What gets KEPT
- Camera-index selectbox (CLAUDE.md hard rule). Wired to a JS variable
  that selects deviceId via `navigator.mediaDevices.enumerateDevices()`.
- "↻ Restart stream" button (CLAUDE.md hard rule). Now restarts the
  Python-side `cs.stop()` + `cs.start()` only. The browser <video> is
  unaffected (it just keeps playing).
- Cue badge under the video. Updates only on natural script reruns —
  good enough for demo because the partner-says Submit is the trigger.
- Ingest-time pre-warm in `_on_folder_open_clicked` — KEEP (solves
  the 80s cold-load).
- Stall warning + LIVE-unavailable banner — keep (these read
  `cs.is_healthy()` from the Python pipeline, unrelated to display).

## Constraints (CLAUDE.md)

- Camera-index UI selector MUST exist (kept).
- "↻ Restart stream" button MUST exist (kept; restarts Python cv2 only).
- Right column Demo pane MUST render (already works).
- Training-free.
- No imports from `../Multimodal AAC Implementation/`.
- Live demo on 2026-05-06.

## Hypotheses to verify

### H-1 — BUG-1: buttons don't work because they only call st.rerun()
The buttons in the uncommitted fix likely just call `st.rerun()` on
click. That works for triggering a script rerun, but if the fragment
is what was supposed to repaint (and the fragment isn't running), the
visible UI doesn't change. Investigator should confirm.

### H-2 — Two-tap camera access works on macOS
macOS *usually* allows browser getUserMedia and cv2.VideoCapture to
both access the camera simultaneously. There are edge cases (Continuity
Camera, certain macOS versions) where it doesn't. The investigator
should NOT block on this — the user has accepted this risk by choosing
the dual-tap architecture. If it fails at demo, fall back to disabling
the browser display.

### H-3 — getUserMedia requires HTTPS or localhost
`navigator.mediaDevices.getUserMedia` is restricted to secure contexts.
`http://localhost:8501` IS considered a secure context by browsers, so
it will work. `http://10.84.86.11:8501` (the network URL) WILL NOT work.
Investigator should ensure the user accesses the app via localhost.

## Current Focus

```
hypothesis: Pivot display layer to browser-native HTML5 <video> + getUserMedia. Keep Python perception pipeline unchanged. Buttons broken but will be removed/repurposed by the pivot.
test: Read app.py current state (especially uncommitted fragment + button code), draft the HTML/JS snippet, draft the app.py edit map. Surface plan at checkpoint BEFORE editing.
expecting: A concrete patch plan: (1) HTML/JS for the <video> element, (2) line-range edits in app.py removing the fragment/button code, (3) wiring of camera selectbox to browser deviceId, (4) Restart-stream button repurposed to Python cs.stop()+cs.start() only.
next_action: investigator drafts patch plan, surfaces at checkpoint, awaits user approval.
reasoning_checkpoint: User must approve the exact HTML/JS snippet + the file edits BEFORE patching. This is a significant architectural change 2 days before demo — user needs to see what's about to land.
```

## Evidence

- timestamp: 2026-05-04 — Confirmed file layout in app.py:
  - L60: `_PREVIEW_REFRESH_S = 0.1` (preview refresh constant — will become unused after pivot, can remove or leave).
  - L735–786: `@st.fragment` + `_render_live_preview_fragment()` function body. This is the entire Python-painted display path. Needs to be REPLACED by a browser-native helper.
  - L808–840: BON-04 "I said yes / I said no" buttons + caption. KEEP — orthogonal to display.
  - L842: `_render_live_preview_fragment()` call site. Will become a call to the new browser-video helper.
  - L843–873: "Click ↻ Refresh preview" caption + the col_restart / col_refresh layout. The "↻ Refresh preview" button must be DELETED. The "↻ Restart stream" button is already correctly wired (it calls `cs.stop()` then `_cue_stream.clear()` + `st.rerun()` — that resets the Python cv2 pipeline cleanly). Layout collapses from 3-column `[1,1,2]` to a simple single-button row.
  - L877–908: Camera-index selectbox (LIVE mode) + manual fallback. UNCHANGED — controls Python cv2 tap.
  - L912–925: Cue source radio. UNCHANGED.
  - L969–1056: `_render_webcam_tile()` — paints the data-URI <img> + cue badge. The FRAME painting half (L985–1030) becomes dead code once the browser tile owns display. The CUE BADGE half (L1037–1046) must SURVIVE — the cue badge is still Python-rendered. Cleanest cut: refactor `_render_webcam_tile` to render only the cue badge, and rename the parameter (drop `frame_slot`).

- timestamp: 2026-05-04 — Confirmed H-1: the "↻ Refresh preview" button at L868–873 is purely `st.rerun()` — no real side effect beyond re-entering the bare fragment. With the fragment removed by the pivot, this button has zero purpose and gets deleted.

- timestamp: 2026-05-04 — Confirmed H-3 mitigation: helper will include a fallback `<div>` swap on getUserMedia failure pointing the user to use `http://localhost:8501` (vs the network URL).

- timestamp: 2026-05-04 — `_render_webcam_tile` is also called from `_on_submit` indirectly? NO — checked; `_on_submit` uses `_cue_stream(...)` to read `latest_cue()` but does NOT call `_render_webcam_tile`. Only `_render_live_preview_fragment` calls it. Safe to refactor.

- timestamp: 2026-05-04 — `_PREVIEW_REFRESH_S` (L60) is only referenced in the comment at L740 and L762 (both inside the doomed fragment). Constant becomes dead code after the pivot — safe to delete its definition too, but leaving it as a no-op is also fine. Cleaner to delete.

- timestamp: 2026-05-04 — PATCH APPLIED. 5 edits in app.py via atomic Python script (anchored multi-line replacements; would have raised on any mismatch). `python3 -c "import ast; ast.parse(open('app.py').read())"` succeeded. Verified via grep: `_PREVIEW_REFRESH_S` and `_render_live_preview_fragment` are gone; `_render_browser_video_tile` exists at L727; call site at L880 calls the new helper; only the `↻ Restart stream` button remains in the button row at L888 (no `↻ Refresh preview`); `_render_webcam_tile` signature dropped `frame_slot` and now renders only the cue badge with the read→compute→write→emit ordering preserved.

## Eliminated

- We are NOT removing the camera-index selectbox.
- We are NOT removing the "↻ Restart stream" button (it stays, but its purpose narrows to Python cv2 restart).
- We are NOT touching `perception/` or `pipeline/`.
- We are NOT wiring the camera-index selectbox to browser deviceId in this first cut (a TODO comment will note the follow-up).
- We are NOT removing the BON-04 "I said yes / no" buttons — they live above the video tile and are orthogonal.

## Resolution

- **root_cause**: Streamlit 1.53.1's `@st.fragment(run_every=...)` is unreliable inside this app's two-column layout — the fragment only repaints when an unrelated widget event triggers a script rerun, leaving the live tile frozen. Compounded: the manual `↻ Refresh preview` workaround, while functional, was an awkward demo UX. User-approved pivot: decouple display from classification entirely. Display becomes browser-native HTML5 `<video>` + `getUserMedia` (browser owns its own loop, zero Python/Streamlit involvement); Python `cv2.VideoCapture` keeps tapping the camera independently for cue classification. macOS supports two simultaneous camera consumers.
- **fix** (5 edits, all in `app.py`):
  1. Deleted the `_PREVIEW_REFRESH_S = 0.1` constant block (and its comment).
  2. Replaced `@st.fragment` + `_render_live_preview_fragment` with a new `_render_browser_video_tile` helper. The helper emits an HTML5 `<video>` + inline JS `getUserMedia` block via `st.markdown(unsafe_allow_html=True)`. Sized via `p_config.WEBCAM_FRAME_W/H`; mirrored via `transform: scaleX(-1)`. Fallback `<div>` shown on permission denial / non-secure context, pointing the user to `http://localhost:8501`. Cue-badge slot retained — `_render_webcam_tile(cs, cue_slot)` still called at the bottom.
  3. Updated call site `_render_live_preview_fragment()` → `_render_browser_video_tile()`.
  4. Replaced the 3-column button row with a single `↻ Restart stream` button. The `↻ Refresh preview` button + the "Click ↻ Refresh preview…" caption are deleted. The restart-stream click handler (cs.stop, clear cache, toast, rerun) is preserved with narrowed purpose: it now ONLY restarts the Python cv2/MediaPipe pipeline; the browser `<video>` is untouched.
  5. Refactored `_render_webcam_tile`: dropped the `frame_slot` parameter from the signature; deleted the ~50-line frame-painting block (data-URI `<img>` + "Starting webcam..." + simulated-mode placeholder). Kept only the cue-badge half with the original read→compute→write→emit ordering preserved (issue #2 fix).
- **verification**: PENDING — user to verify per checklist:
  (a) live `<video>` plays in Webcam section, mirrored, smooth;
  (b) camera-index selectbox + ↻ Restart stream still visible;
  (c) ↻ Restart stream click → no Python error in terminal;
  (d) Submit "What time is therapy?" → grounded persona response in <6s;
  (e) cue badge reflects most-recent classification at submit time.
  Pre-checks done: `python3 -c "import ast; ast.parse(open('app.py').read())"` clean; grep confirms expected symbols present/absent.
- **files_changed**: `app.py`
