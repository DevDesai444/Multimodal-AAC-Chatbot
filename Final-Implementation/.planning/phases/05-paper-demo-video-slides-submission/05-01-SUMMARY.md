---
phase: 05-paper-demo-video-slides-submission
plan: 05-01
subsystem: docs
tags: [doc-03, demo, video, preflight, readme, gitignore, deadline-protective]
requires:
  - "Phase 2 folder-driven product surface (Plan 02-09 picker + 02-08 camera_enum)"
  - "Phase 3 BONUS features (BON-01..04)"
  - "Phase 4 eval harness (python -m eval)"
  - "Demo-version anchor c70d7c0 reachable from HEAD"
provides:
  - "scripts/preflight_demo.py — 10-check demo readiness gate (run before recording video / before in-class demo)"
  - "outputs/video_beat_sheet.md — 8-segment 4-min recording script (timestamped table)"
  - "outputs/video_preflight_checklist.md — 10-item tickbox list"
  - "README.md — folder-driven quickstart (replaces persona-dropdown era)"
  - "Phase 5 .gitignore block (paper/ build artifacts + runtime outputs)"
affects:
  - "outputs/ (3 new docs land here)"
  - ".gitignore (Phase 5 block appended; existing entries untouched)"
  - "README.md (replaced wholesale)"
tech-stack:
  added: []   # zero new pip deps; preflight script uses stdlib only
  patterns:
    - "Lazy-import discipline preserved (cv2/mediapipe/streamlit/chromadb only loaded inside check functions in subprocess)"
    - "Hex-pin / explicit-anchor pattern (c70d7c0 demo-version anchor literal embedded in preflight script)"
    - "Subprocess sandboxing for slow checks (streamlit boot, pytest, friendly-name resolution)"
key-files:
  created:
    - "scripts/preflight_demo.py (567 lines)"
    - "outputs/video_beat_sheet.md (93 lines)"
    - "outputs/video_preflight_checklist.md (79 lines)"
    - "README.md (208 lines)"
  modified:
    - ".gitignore (+13 lines, Phase 5 block)"
decisions:
  - "Preflight script is non-destructive: streamlit_boot spawns headless on free port 8599..8649, polls /_stcore/health for 'ok' within 12s, then SIGTERMs the subprocess. Never long-lived."
  - "Continuity-Camera-aware webcam check uses perception.camera_enum.friendly_name_for_index(0) first; falls back to a cv2.VideoCapture(0) probe (WARN, not FAIL, when cv2 unavailable)."
  - "cv2 + mediapipe combined into single check (cv_stack_importable) for non-fatal WARN — SIMULATED-cue mode is the safe demo path per CONTEXT.md."
  - "pytest_offline_green deselects DEF-3-01 + DEF-4-01 (the two pre-existing network-flake tests in tests/test_pipeline_smoke.py)."
  - "README quickstart wholly folder-driven; zero persona-dropdown copy (verified by grep)."
  - "Task 4 (HUMAN — record video) is a checkpoint, not auto. Surfaced separately for the human."
metrics:
  duration: "~22 min build + 90s pytest sweep"
  tasks_completed: 3
  tasks_deferred: 1   # Task 4 is HUMAN-record-video checkpoint
  files_created: 4
  files_modified: 1
  commits: 3
  lines_added: ~960
  completed: "2026-05-04"
---

# Phase 5 Plan 01: DOC-03 — Pre-flight + Video Beat Sheet + Checklist + README Summary

## One-liner

Late-recording-protective bundle: 10-check demo readiness gate (`scripts/preflight_demo.py`),
8-segment 4-min video beat sheet, 10-item pre-record checklist, and a folder-driven
README that boots a fresh laptop end-to-end — closes DOC-03 for everything Claude
can ship without the camera being recorded.

## What shipped

### Auto Tasks 1-3 (committed)

| # | Task | Commit | Files |
|---|------|--------|-------|
| 1 | `scripts/preflight_demo.py` — 10-check demo readiness gate | `ff8a24c` | `scripts/preflight_demo.py` |
| 2 | Video beat sheet + pre-flight checklist | `b4d84f1` | `outputs/video_beat_sheet.md`, `outputs/video_preflight_checklist.md` |
| 3 | Folder-driven README + Phase 5 `.gitignore` block | `2cc0ba0` | `README.md`, `.gitignore` |

### Task 4 — HUMAN-only (deferred checkpoint)

**Task 4 is the recording session itself.** It cannot be automated — the human
operates the camera, narrates the script, and uploads to the course portal.
This SUMMARY ships the auto tasks; the human's next action is to follow Task
4's `<how-to-verify>` steps in `05-01-PLAN.md`.

See **HUMAN action required** section below for the complete handoff.

## Verification

### `python scripts/preflight_demo.py` — 9/10 PASS

```
Pre-flight demo readiness gate (anchor c70d7c0, repo root /Users/.../Final-Implementation)
------------------------------------------------------------------------
[FAIL] env_var                             —  GROQ_API_KEY is unset or empty in os.environ
[PASS] dotenv_file                         —  .env present with non-empty GROQ_API_KEY (56 chars)
[PASS] cv_stack_importable                 —  cv stack importable: cv2=4.8.1, mediapipe=0.10.0
[PASS] chromadb_for_sample_folder          —  chroma_db/aac_user_01 OK: chroma.sqlite3 + 5 subdir(s)
[PASS] streamlit_boot                      —  streamlit /_stcore/health returned 'ok' on port 8599
[PASS] webcam_index_0_is_builtin           —  cv2 index 0 = 'FaceTime HD Camera' (looks built-in)
[PASS] fixture_folder_files                —  9/9 fixture files present
[PASS] pytest_offline_green                —  pytest green: 300 passed, 2 deselected, 3 warnings in 90.45s
[PASS] lazy_import_discipline              —  import perception + pipeline.ingest stay free of cv2/mediapipe/streamlit
[PASS] demo_version_anchor_in_git_history  —  demo-version anchor c70d7c0 reachable from HEAD (descendant: 2cc0ba0)
------------------------------------------------------------------------
9/10 passed, 0 warnings, 1 failed, 0 skipped
```

**Note on the single FAIL**: `env_var` is unset in the build shell because
`GROQ_API_KEY` is in `.env` (verified by the `dotenv_file` PASS) but not
`source`d into the shell. This is **expected and correct behavior** — the
two checks are deliberately distinct so the script catches both the
"forgot to create .env" and "forgot to source .env" failure modes. On the
demo laptop the user will run `streamlit run app.py` after either
`source .env` or relying on `python-dotenv` to read `.env` at process
startup, so this FAIL does not block the demo recording.

### `pytest -q` — 300 passed / 0 failed / 2 deselected

```
300 passed, 2 deselected, 3 warnings in 90.45s (0:01:30)
```

Deselected (pre-existing network flakes per STATE.md):
- `tests/test_pipeline_smoke.py::test_personal_bucket_hit_rate_e2e` (DEF-3-01)
- `tests/test_pipeline_smoke.py::test_latency_under_budget` (DEF-3-02)

### Demo-version anchor stability

```
$ git diff ff8a24c~1..HEAD -- pipeline/ perception/ app.py --stat
(empty — zero lines added by Plan 05-01 to pipeline/, perception/, or app.py)
```

The CLAUDE.md "demo-version anchor c70d7c0 stays stable" rule is preserved.
This plan only adds files under `scripts/`, `outputs/`, and the repo root
(`README.md`, `.gitignore`).

### Lazy-import discipline preserved

```
$ python3 -c "import sys; import perception; assert 'cv2' not in sys.modules and 'mediapipe' not in sys.modules; import pipeline.ingest; assert 'streamlit' not in sys.modules; print('LAZY_OK')"
LAZY_OK
```

`scripts/preflight_demo.py` itself also passes the lazy-import test:
loading the script as a module does NOT pull cv2 / mediapipe / streamlit /
chromadb — they are loaded only inside check functions, mostly in
subprocess.

## Acceptance criteria — all 8 met

| Criterion | Result |
|-----------|--------|
| `scripts/preflight_demo.py` AST-parses, ≥200 lines, 10 named checks | PASS (567 lines, 10 `_check_*` defs) |
| Lazy-import discipline (no top-level cv2 / mediapipe / streamlit / chromadb) | PASS (LAZY_OK) |
| `c70d7c0` literal embedded in preflight script | PASS (5 occurrences) |
| `12s` ceiling literal for streamlit boot | PASS (2 occurrences) |
| Repo root resolution via `__file__` | PASS (1 occurrence: `Path(__file__).resolve().parent.parent`) |
| Beat sheet ≥70 lines + 8 timestamped beats + ≥8 keyword lines | PASS (93 lines, 8 beats, 10 keyword lines) |
| Checklist ≥30 lines + 10 items + Continuity Camera + GROQ_API_KEY + c70d7c0 | PASS (79 lines, 10 items, all 3 anchors) |
| README ≥120 lines + 10 sections + folder-picker mention + zero persona-dropdown | PASS (208 lines, 10 sections, 4 folder-picker mentions, 0 persona-dropdown) |

## HUMAN action required — Task 4 is your job

This SUMMARY documents the auto-shippable portion of Plan 05-01. **Task 4
is the recording session itself, which is HUMAN-only by design.** The
deadline-protective scaffolding is now in place. Your next steps:

### 1. Run the gate

```bash
python scripts/preflight_demo.py
```

Expect 9–10 PASS. The `env_var` FAIL is acceptable if `dotenv_file` PASSes
(your `.env` has the key; `streamlit run` will pick it up via
`python-dotenv`). cv2 / mediapipe WARN is acceptable — SIMULATED-cue is
the safe demo path per CONTEXT.md.

### 2. Tick the checklist

Open `outputs/video_preflight_checklist.md` and run through all 10 items.
The Continuity Camera one (item 4) is the most-likely-to-bite — open
**System Settings → AirDrop & Handoff → Continuity Camera OFF** before
launching the app.

### 3. Stage the recording

- Boot the app: `streamlit run app.py`. Bind `data/aac_user_01/` (Alex / ALS).
- Launch QuickTime Screen Recording **or** OBS. OBS is recommended
  because it natively handles webcam picture-in-picture; QuickTime needs
  a second app for the PiP tile.
- Open `outputs/video_beat_sheet.md` on a second monitor (or print it).

### 4. Record

Press Record. Follow the 8 beats start-to-finish. Target ~4 minutes.
Spec is 3-5 min, so 30 s of slack on either side is fine.

### 5. Save + verify

- Save / export to `outputs/demo_video.mp4` (1080p, H.264 MP4).
- `ls -lh outputs/demo_video.mp4` — expect 30-100 MB.
- Watch the file end-to-end at 1× speed before uploading.

### 6. Submit

Upload via the course portal per the course brief. Claude cannot do this.

### Recovery during a take

- Cue badge stuck → click `↻ Restart stream` (Plan 02-08 watchdog).
- Webcam grabbed by Continuity Camera → camera selectbox in sidebar.
- LIVE webcam fails → toggle to "Simulated cue log" (FOLD pattern).
- Generation hangs > 6 s → BON-01 fallback should fire automatically.
- Streamlit crashes → restart the take from beat 1.

## Deviations from plan

**None.** Auto Tasks 1-3 executed exactly as the plan specified:
- Task 1 acceptance criteria (8 items) all green.
- Task 2 acceptance criteria (8 items) all green.
- Task 3 acceptance criteria (10 items) all green.

Task 4 was correctly recognised as a `checkpoint:human-verify` and not
executed by the agent — the human owns the recording session.

The single `env_var` FAIL during the verification preflight is the
expected by-design outcome of running the script in a non-shell-sourced
environment, not a deviation. Documented in the SUMMARY's verification
section.

## Authentication gates

None. The Groq API is not called by any of the auto tasks; the
`env_var` and `dotenv_file` checks merely confirm that the key is
configured for the human's later `streamlit run app.py` invocation.

## Known stubs

None. All shipped artifacts are complete and self-contained:
- `preflight_demo.py` — every check has real logic; no TODO / FIXME / placeholder.
- Beat sheet + checklist — every line is final copy.
- README — every section is complete; troubleshooting commands all real.

## Threat flags

None. Plan 05-01 ships docs and a non-destructive read-only script.
The preflight script:
- Reads files (`.env`, `chroma_db/`, `data/`).
- Spawns subprocess (streamlit, pytest, python imports) bounded by timeouts.
- Calls `git cat-file` and `git rev-list` (read-only git operations).
- Does NOT write to any tracked file.
- Does NOT call out to the network (Groq API not called; the key is only checked for presence).

## Self-Check: PASSED

Files exist:
- FOUND: scripts/preflight_demo.py
- FOUND: outputs/video_beat_sheet.md
- FOUND: outputs/video_preflight_checklist.md
- FOUND: README.md
- FOUND: .gitignore (modified)

Commits exist:
- FOUND: ff8a24c (Task 1: preflight script)
- FOUND: b4d84f1 (Task 2: beat sheet + checklist)
- FOUND: 2cc0ba0 (Task 3: README + .gitignore)
