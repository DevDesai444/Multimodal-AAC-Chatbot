---
slug: live-stalled-ui-stripped
status: verifying
trigger: |
  URGENT — multiple regressions surfaced after recent fixes
  (commits 5fb8894 + 0497ef3). Live demo on 2026-05-06.

  REG-1 — Right column gone. The "Multimodal AAC Demo" pane is no longer
  rendered. Partner-says text input, Submit button, "Three candidate
  responses will appear here" chart placeholder — ALL missing. Only the
  left column renders.

  REG-2 — Several left-column controls missing too. Camera dropdown,
  "↻ Restart stream" button, Cue source radio (Live MediaPipe / Simulated
  cue log), Reset session button — all absent. Only "AAC user:", folder
  picker, "I said yes/no" buttons, Webcam header, frame placeholder, and a
  "Live stream stalled" warning remain.

  REG-3 — Live stream stalled. Webcam tile shows "Starting webcam..." with
  the cue badge stuck on "(waiting)". Yellow banner: "Live stream stalled
  — click ↻ Restart stream." But the restart-stream button itself isn't
  on the page (REG-2). Camera light is on.

  REG-4 — ChromaDB ingestion taking 10+ minutes (still running). Earlier
  in the session, "Persisting to ChromaDB..." completed in seconds. Now it
  never completes.
created: 2026-05-04
updated: 2026-05-04
---

# Debug Session: live-stalled-ui-stripped

## Symptoms

- **Expected**: Full Streamlit page renders — left column with all controls
  (folder picker, camera dropdown, restart-stream, cue-source radio, reset
  session, "I said yes/no", live webcam tile updating at 10 Hz with cue
  badge), AND right column with the "Multimodal AAC Demo" pane (Partner
  says input, Submit button, three-candidate-response chart). ChromaDB
  ingestion completes in seconds when a folder is selected.
- **Actual**: Page renders only PARTIAL left column. Right column is
  entirely absent. Several left-column controls are absent. Webcam tile
  stays on "Starting webcam..." with cue stuck on "(waiting)" and a
  yellow "Live stream stalled — click ↻ Restart stream" banner — except
  the restart-stream button is itself missing. ChromaDB ingestion has
  been running for 10+ minutes without completing.
- **Errors**: No traceback in terminal logs (per user). Only the standard
  protobuf SymbolDatabase deprecation warnings.
- **Timeline**: This works fine before commit 5fb8894 (the user previously
  saw the full UI in earlier screenshots — folder picker + camera dropdown
  + cue source radio + restart-stream + reset session + I-said-yes/no +
  webcam tile + Multimodal AAC Demo right pane all rendered). After
  commit 5fb8894, several things began to fail. After commit 0497ef3 (the
  most recent), the regressions are confirmed and the user explicitly
  reported them while attempting to verify gaze/frown fix.
- **Reproduction**:
  1. `python3 -m streamlit run app.py`
  2. Open `http://localhost:8501`
  3. Click "Browse for folder...", pick the persona folder.
  4. "Persisting to ChromaDB..." starts and never completes (10+ min so far).
  5. The right column never appears.
  6. The webcam tile shows "Starting webcam..." then "Live stream stalled".

## Constraints (from CLAUDE.md, hard rules)

- Preserve camera-index UI selector AND "↻ Restart stream" button
  (CURRENTLY MISSING — most urgent fix; explicitly required by CLAUDE.md
  for the macOS Continuity-Camera concern).
- Restore the right-column "Multimodal AAC Demo" pane (Partner says,
  Submit, three-candidate chart). This is the actual product surface.
- Don't import from or reference `../Multimodal AAC Implementation/`.
- Training-free only.
- Latency budget < 6 s end-to-end (course spec). BON-01 is the safety net.
- Live demo on 2026-05-06 must run unscripted on the presenter's laptop
  with a webcam — reliability over cleverness.
- Pipeline shape preserved: 3-class intent → 5-bucket retrieval → rerank
  → prompt composer → Groq llama-3.1.

## Strongly-held hypothesis (orchestrator's reasoning — verify, don't trust)

The `_render_live_preview_fragment` introduced in commit 5fb8894 contains
a `while True:` loop with `time.sleep(0.1)` inside the function body of an
`@st.fragment`-decorated function. Streamlit fragments are NOT designed
to contain infinite loops — they are scheduled to run as part of the
script's normal top-to-bottom flow. An infinite loop inside the fragment
will:

  (a) Block the Streamlit script thread → the rest of the script
      (right column, late-rendered left widgets) never executes after
      the fragment is invoked. This explains REG-1 (right column gone)
      AND REG-2 (left widgets after the fragment call missing).

  (b) Hold the GIL → the perception producer thread (which writes
      `_latest_frame_rgb` and `_latest_frame_data_uri()` to the CueStream)
      starves and either never gets a frame OR gets one but the script
      thread never reads it back. This explains REG-3 (Live stream
      stalled, "Starting webcam..." persists).

  (c) ChromaDB ingestion code presumably runs on the script thread when
      the user picks a folder — but the script thread is wedged in the
      while-loop. So ingestion either never starts OR is paused while the
      fragment owns the thread. This explains REG-4 (ChromaDB ingestion
      never completes).

## Hypotheses to Verify

### H1 — Blocking infinite loop (orchestrator's primary hypothesis) — CONFIRMED
The fragment's `while True:` body holds the script thread, preventing all
downstream rendering and starving other code paths.

### H2 — Widget-order regression — CONFIRMED (subset of H1)
All "missing" widgets are positioned AFTER the fragment call in `_render_left`.
They are not painted because control never returns from the fragment.

### H3 — Right-column rendering removed by commit — FALSIFIED
`_render_right` (line 1578 in current app.py) is intact. `main()` still
calls it at line 1647. The function is never reached because `_render_left`
(called at line 1646) never returns.

### H4 — ChromaDB ingestion regressed independently — FALSIFIED (subset of H1)
Streamlit serializes script runs per session. A prior auto-restored boot
script run wedged in the fragment loop blocks any subsequent script run
(including the bind-folder rerun whose first painted text is "Persisting
to ChromaDB…"). The ingest call itself is fine; it's just queued behind
a script thread that will never release.

### Shared root cause — CONFIRMED
H1 alone explains REG-1, REG-2, REG-3, AND REG-4 in a single coherent story.

## Evidence

- timestamp: 2026-05-04T17:30:00Z
  finding: "git show 5fb8894 -- app.py confirms the fragment was changed from `@st.fragment(run_every=_PREVIEW_REFRESH_S)` (paint-once-per-tick, returns immediately) to `@st.fragment` (no auto-rerun) plus an internal `while True: _render_webcam_tile(...); time.sleep(_PREVIEW_REFRESH_S)` loop. The commit's stated intent ('canonical Streamlit live-video pattern') is a misreading: a bare `@st.fragment` does NOT run on a separate thread — it executes inline as part of the parent script's top-to-bottom pass. An infinite loop inside it never returns control to the parent."

- timestamp: 2026-05-04T17:30:30Z
  finding: "Current app.py line 781-783 contains the offending `while True: _render_webcam_tile(cs, frame_slot, cue_slot); time.sleep(_PREVIEW_REFRESH_S)` loop. Comment at line 777-780 states 'The loop exits naturally when Streamlit tears the fragment down on a script rerun' — this is FALSE for a `@st.fragment` without `run_every`. There is no separate fragment thread; the loop runs in the main script thread and never exits."

- timestamp: 2026-05-04T17:31:00Z
  finding: "Widget order in _render_left (current app.py): line 793 _render_folder_picker (BEFORE fragment, OK); line 822-832 'I said yes/no' buttons (BEFORE fragment, OK — explains why these still paint per REG-2); line 839 _render_live_preview_fragment() — control enters here and never returns; lines 841-856 ↻ Restart stream button (DEAD CODE at runtime, REG-2); lines 860-891 Camera selectbox (DEAD CODE, REG-2); lines 898-908 Cue source radio (DEAD CODE, REG-2); lines 913-917 Reset session button (DEAD CODE, REG-2)."

- timestamp: 2026-05-04T17:31:30Z
  finding: "main() at line 1645-1647 calls _render_left(left) THEN _render_right(right) sequentially. _render_left never returns due to the wedged fragment loop, so _render_right is never invoked — REG-1 explained."

- timestamp: 2026-05-04T17:32:00Z
  finding: "Pre-5fb8894 baseline (a1d2b97) used `@st.fragment(run_every=_PREVIEW_REFRESH_S)` with NO while-loop. The function called `_render_webcam_tile(cs, frame_slot, cue_slot)` exactly once per fragment tick and RETURNED IMMEDIATELY, allowing the rest of _render_left + _render_right to paint. The known issue was Streamlit 1.53.1's `run_every` not actually re-firing the fragment, so the live preview was static — NOT a UI-destruction bug."

- timestamp: 2026-05-04T17:32:30Z
  finding: "0497ef3 only touched perception/config.py and perception/mediapipe_pipeline.py — verified by `git show --stat 0497ef3`. It cannot be the cause of the UI regressions. Falsifies the alternative hypothesis that 0497ef3 contributed to REG-1/2/3."

- timestamp: 2026-05-04T18:00:00Z
  finding: "Fix applied. Replaced the `while True:` loop at app.py:781-783 with a single-iteration `_render_webcam_tile(...) → time.sleep(_PREVIEW_REFRESH_S) → st.rerun(scope='fragment')` chain (try/except TypeError → st.rerun() fallback for older Streamlit). The function signature, @st.fragment decorator, docstring, warm-up loop, CueStream lookup, mode guard, frame_slot/cue_slot creation, and stall/unavailable banners are all preserved. `python3 -c 'import ast; ast.parse(open(\"app.py\").read())'` returns clean. Awaiting browser verification by user."

## Eliminated

- "0497ef3 caused the UI regressions" — falsified by `git show --stat 0497ef3` (no app.py changes).
- "_render_right deleted from source" — falsified by current app.py line 1578-1627 (intact).
- "ChromaDB ingestion path itself regressed" — explained as a downstream consequence of the wedged script thread (Streamlit serializes script runs per session).

## Resolution

- root_cause: "while True: time.sleep inside @st.fragment (no run_every) wedged the script thread. Bare @st.fragment runs inline in the parent script's top-to-bottom pass; the loop never returned, so _render_left's tail widgets, _render_right, AND queued ChromaDB ingest scripts all stalled behind it."
- fix: "Replaced the infinite loop with a single-iteration time.sleep + st.rerun(scope='fragment') chain. Falls back to plain st.rerun() if scope kwarg unsupported."
- verification: "(pending — user must verify in browser that camera dropdown, ↻ Restart stream, Cue source radio, Reset session, right-column Multimodal AAC Demo pane all render; ChromaDB ingest completes in seconds; live webcam tile updates at ~10 Hz)"
- files_changed: app.py
