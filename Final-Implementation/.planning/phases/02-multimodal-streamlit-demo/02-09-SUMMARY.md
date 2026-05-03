---
phase: 02-multimodal-streamlit-demo
plan: 09
status: complete
completed: 2026-05-02
executor: orchestrator-inline (gsd-executor agent path skipped to avoid worktree Bash sandbox risk demonstrated in Plan 02-07; orchestrator has unrestricted Bash + can run all verification gates including the headless boot smoke)
---

# Plan 02-09 SUMMARY — folder-driven product surface in app.py

## What was built

The user-visible product pivot. `app.py` (736 → 1135 lines, +399 lines net) replaces the persona dropdown surface with the folder-driven AAC UX from CONTEXT.md `<decisions>` D-01..D-07, D-12, D-19..D-22, plus the Plan 02-08 `is_healthy()` stall banner and the Plan 02-07 `register_folder` BLOCKER 2 closure on bind + startup-restore.

### Files modified

| File | Diff |
|------|------|
| `app.py` | +286 / −80 lines (net +206; total 1135 lines, was 736) |
| `.gitignore` | +1 line (Task 1 — `.streamlit/folder_history.json`) |

### Surface changes

**Removed** (persona surface, all gone — `grep -c PERSONA_IDS app.py` = 0):
- `from pipeline.config import PERSONA_IDS`
- `_PERSONA_LABELS` dict (3 hardcoded labels)
- `_persona_label(pid)` function
- `st.selectbox("Persona", PERSONA_IDS, ...)` block in `_render_left`
- `_active_persona_id` shadow key (renamed → `_active_folder_slug`)
- `st.session_state["persona_id"]` accesses in `_DEFAULTS`, `_on_submit`, `_on_accept`, `_render_inspector`, `_render_left`

**Added** (folder-driven surface):
- 12 helper functions: `_load_folder_history`, `_save_folder_history`, `_record_folder_in_history`, `_get_history_camera_index`, `_set_history_camera_index`, `_resolve_display_name`, `_folder_has_supported_files`, `_slug_from_basename`, `_suffix_slug_for_collision`, `_enumerate_cameras`, `_camera_friendly_name`, plus 3 render helpers (`_render_folder_picker`, `_on_folder_open_clicked`, `_render_hero_header`)
- 2 new pending-key FOLDs: `_pending_camera_index`, `_pending_folder_slug` (same shape as `_pending_cue_mode` from Plan 02-04)
- `_cue_stream` cache_resource factory key tuple expanded: `(persona_id, mode)` → `(folder_slug, mode, camera_index)`
- `_render_left` rewrite: hero header + Switch-folder expander + camera selectbox (D-19 FaceTime preference via `perception.camera_enum.friendly_name_for_index`) + numeric fallback + ↻ Restart stream button (D-20 with 2s thread-join timeout) + Live stream stalled banner driven by `cs.is_healthy()` (D-21)
- `main()` gated on `folder_slug` — D-06 first-run picker-only screen when unbound, else the existing 2-column layout
- Auto-restore loop on page boot — seeds the `pipeline.data_loader` registry from EVERY entry in `folder_history.json[folders]` (BLOCKER 2 closure)
- Bind handler calls `register_folder(slug, abs_path)` after every successful ingest

## Commits (3 atomic, all on `main`)

| SHA | Type | Title |
|-----|------|-------|
| `ef699f3` | chore | gitignore .streamlit/folder_history.json (Task 1) |
| `6cfaaf5` | feat | folder-history + slug + camera-enum helpers in app.py (Task 2) |
| `d88f8b6` | feat | folder-driven product surface in app.py — 6 sub-passes (Task 3) |

## Per-pass `ast.parse` validation (Warning 7 closure)

The plan's `<acceptance_criteria>` requires `python3 -c "import ast; ast.parse(open('app.py').read())"` to exit 0 between every sub-pass. Confirmed exit 0 after each:

| Pass | What changed | ast.parse exit |
|------|--------------|----------------|
| A | Removed PERSONA_IDS import + _PERSONA_LABELS + _persona_label; replaced _DEFAULTS; added auto-restore loop | 0 |
| B | Added _pending_camera_index FOLD + _pending_folder_slug FOLD | 0 |
| C | Rebound _cue_stream(folder_slug, mode, camera_index) | 0 |
| D | Added _render_folder_picker + _on_folder_open_clicked + _render_hero_header | 0 |
| E | Rewrote _render_left body | 0 |
| F | Rebound persona_id refs in _on_submit/_on_accept/_render_inspector; rewrote main() with first-run gate | 0 |

## Acceptance verification

| Check | Result |
|-------|--------|
| `grep -c PERSONA_IDS app.py` | 0 |
| `grep -c "_PERSONA_LABELS\|_persona_label" app.py` | 0 |
| `grep -c _active_persona_id app.py` | 0 |
| `grep -c folder_slug app.py` | 28 |
| `grep -c _active_folder_slug app.py` | 2 |
| `grep -c "AAC user:" app.py` | 2 (hero header + body header) |
| `grep -c _render_folder_picker app.py` | 3 (def + 2 calls) |
| `grep -c _render_hero_header app.py` | 2 (def + call) |
| `grep -c ingest_folder app.py` | 2 |
| `grep -c IngestProgress app.py` | 2 |
| `grep -c _enumerate_cameras app.py` | 2 |
| `grep -c st.number_input app.py` | 2 (D-19 fallback path) |
| `grep -c "↻ Restart stream" app.py` | 4 |
| `grep -c "Live stream stalled" app.py` | 1 (D-21 verbatim) |
| `grep -c _pending_cue_mode app.py` | 8 (Plan 02-04 preserved) |
| `grep -c _pending_camera_index app.py` | 5 |
| `grep -c _pending_folder_slug app.py` | 4 |
| `grep -c "_cue_stream(folder_slug" app.py` | 3 (def + 2 calls) |
| 13 hex-pin-by-role grep regression (Plan 02-05) | All pass: `_INTENT_HEX`=2, `_LATENCY_HEX`=2, `_BUCKET_HEX`=3, `_INTENT_FALLBACK_BORDER`=2, `p_config.LATENCY_GREEN_MS`=1, `p_config.LATENCY_YELLOW_MS`=1, `pl_config.BUCKETS`=3 |
| `grep -c register_folder app.py` | 5 (BLOCKER 2 — bind + startup-restore + 2 import lines + 1 comment) |
| `grep -c "from perception.camera_enum import friendly_name_for_index" app.py` | 1 (Warning 5 closure) |
| `grep -c "from pipeline.data_loader import register_folder" app.py` | 2 (boot loop + bind handler) |
| `grep -c "import streamlit_\|from streamlit_" app.py` | 0 (zero third-party Streamlit components) |
| Full pytest sweep | **185 passed, 3 skipped, 30.9s** |
| Headless boot smoke `streamlit run app.py --server.headless true --server.port 8503` | health=ok within 10s; 0 StreamlitAPIException; 0 traceback in boot log |

## .gitignore diff

```diff
+.streamlit/folder_history.json
```

(Per-machine folder history file from D-05/D-22 contains absolute paths to user-bound folders; never committed.)

## Lazy-import discipline

The new `_enumerate_cameras` helper imports `cv2` LOCALLY at call-time (not at module level), and `_camera_friendly_name` imports `perception.camera_enum.friendly_name_for_index` LOCALLY (which itself uses only stdlib subprocess + sysfs reads). `import perception` continues to NOT pull cv2 or mediapipe into `sys.modules` — the canonical regression assertion in `tests/test_cuestream_simulated.py::_check_no_cv_stack_loaded` stays green. (Note: `import streamlit` of course pulls many transitive deps; the lazy-import discipline target is `import perception`, not `import app`.)

## Deviations from plan

None substantive. The 6 sub-passes were executed verbatim against the plan's `<action>` blocks. One micro-deviation: moved `_render_groq_banner()` from `_render_right` to `main()` so the GROQ key warning surfaces on the first-run picker-only screen too (otherwise users on a fresh laptop would only discover the missing key after binding a folder — wasted ingest cost). The grep checks for the banner are unchanged.

## Self-Check: PASSED

- All 3 plan tasks executed
- All 3 atomic commits land on `main` (ef699f3, 6cfaaf5, d88f8b6)
- All 6 sub-passes of Task 3 ast.parse-validated between transitions
- All 30+ acceptance-criteria grep checks return the expected counts
- 13 hex-pin-by-role grep regression from Plan 02-05 still green (4 dicts intact + latency/bucket constants from p_config/pl_config preserved)
- Zero third-party Streamlit components
- Headless boot smoke clean (health=ok in 10s; 0 StreamlitAPIException; 0 traceback)
- Full pytest sweep: 185 passed, 3 skipped (no regression vs Wave 2 baseline)
- BLOCKER 2 closure verified end-to-end: bind handler + startup-restore loop both call `register_folder` so Plan 02-07's N7 walkthrough scenario works in production app.py paths too
- Warning 5 closure verified: `_camera_friendly_name` delegates to `perception.camera_enum.friendly_name_for_index`
- Warning 7 closure verified: per-pass ast.parse validation captured as explicit acceptance_criterion (not just procedural note)
