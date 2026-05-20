# Demo Video Pre-Flight Checklist

> Tick each box BEFORE pressing Record. Run `python scripts/preflight_demo.py` first.
> See the beat sheet at `outputs/video_beat_sheet.md` for the recording script.

## The 10 items — tick each one

1. `[ ] .env populated with GROQ_API_KEY` — paste a real key from
   <https://console.groq.com/keys>. The pre-flight `env_var` and
   `dotenv_file` checks both probe this.
2. `[ ] ChromaDB pre-warmed for sample folder (./chroma_db/aac_user_01/ exists with collections)` —
   the pre-flight `chromadb_for_sample_folder` check verifies this. If
   missing, run `python -m pipeline.ingest --folder data/aac_user_01`
   to ingest before recording.
3. `[ ] Webcam permission granted to terminal/iTerm/Cursor (System Settings → Privacy → Camera)` —
   macOS will silently feed black frames if permission is denied.
   Check the box for whichever terminal you're launching `streamlit run`
   from.
4. `[ ] macOS Continuity Camera toggled OFF (System Settings → AirDrop & Handoff → Continuity Camera off)` —
   CLAUDE.md hard rule. With Continuity Camera ON, cv2 silently picks
   the iPhone over the FaceTime HD Camera. Plan 02-08's
   `perception/camera_enum.py` mitigates by re-sorting; this checklist
   item belt-and-braces it.
5. `[ ] streamlit run app.py boots in <10s on the demo laptop (test with python scripts/preflight_demo.py)` —
   the pre-flight `streamlit_boot` check spawns a headless Streamlit on
   port 8599 and polls /_stcore/health for "ok" within 12 s.
6. `[ ] Smoke: pytest -q green on a fresh shell (or python scripts/preflight_demo.py --skip streamlit_boot)` —
   the pre-flight `pytest_offline_green` check runs the full offline
   sweep with the 2 known-flake deselects (DEF-3-01 + DEF-4-01). Expect
   300 passed / 0 failed / 2 deselected.
7. `[ ] Audio mic ON for narration; system audio MUTED to avoid feedback` —
   the cue-event sound (if any) shouldn't be recorded as system audio
   because the mic will pick it up via the speakers and create a loop.
8. `[ ] QuickTime / OBS screen recording window has the Streamlit app + a small webcam picture-in-picture tile` —
   the cue-badge flipping during the BON-03 / BON-04 beats is the
   visual evidence that the multimodal layer is live, so the recording
   must include the webcam tile, not just the Streamlit pane.
9. `[ ] Beat sheet (outputs/video_beat_sheet.md) open on a second monitor or printed` —
   the 8 beats sum to 240 s = 4:00. Read while recording.
10. `[ ] Demo-version anchor c70d7c0 reachable from HEAD (git rev-list c70d7c0..HEAD exits 0)` —
    the pre-flight `demo_version_anchor_in_git_history` check verifies
    this. If FAIL, you've drifted off the demo branch; `git log
    --oneline | grep c70d7c0` and recover.

## When a check fails

- **env_var / dotenv_file FAIL** — missing or placeholder GROQ_API_KEY in
  `.env`. Fix and re-run `python scripts/preflight_demo.py`.
- **chromadb_for_sample_folder FAIL** — `python -m pipeline.ingest --folder data/aac_user_01`
  to rebuild. Takes ~2 min on a healthy laptop.
- **streamlit_boot FAIL** — check `outputs/streamlit_*.log` for traceback.
  The most common cause is a Python version mismatch or missing
  dependency; `pip install -r requirements.txt` to re-sync.
- **webcam_index_0_is_builtin FAIL** — Continuity Camera is hijacking
  index 0. Toggle it OFF (item 4 above) OR pick the FaceTime HD camera
  from the app sidebar's camera selectbox (Plan 02-09).
- **fixture_folder_files FAIL** — the `data/aac_user_0{1,2,3}/` fixtures
  are missing. They're committed to the repo; `git status` and
  `git checkout data/` to recover.
- **pytest_offline_green FAIL** — read the failing test name in the
  detail line; this is the canary that something on `main` regressed
  since the last green sweep. Do NOT record the demo until pytest is
  green again — bad demos lose points.
- **cv_stack_importable WARN** — protobuf / cv2 / mediapipe version
  mismatch. NON-FATAL: SIMULATED-cue mode is the safe demo path
  (Plan 02-04 FOLD). The protobuf fix per Plan 02-04 demo-day caveat
  is `pip install 'protobuf>=4.25.3,<5'`.

For deeper failure-mode diagnosis, see `CLAUDE.md` hard rules (Continuity
Camera, training-free, no `Multimodal AAC Implementation/` import) and the
`02-HUMAN-UAT.md` Gaps section in
`.planning/phases/02-multimodal-streamlit-demo/`.

## Reminder: May 5 dry-run

The May 5 dry-run on the actual demo laptop is the catch-all rehearsal
before the May 6 in-class demo. This pre-flight checklist + beat sheet
should pass cleanly on the demo laptop in a fresh shell, so the dry-run
is a confirmation, not a debugging session.
