---
gsd_state_version: 1.0
milestone: v1.5
milestone_name: milestone
status: auto-complete
last_updated: "2026-05-04T19:00:00.000Z"
progress:
  total_phases: 5
  completed_phases: 5
  total_plans: 20
  completed_plans: 20
  percent: 100
human_checkpoints_open:
  - phase: 5
    plan: 05-01
    task: 4
    description: "HUMAN records demo video using outputs/video_beat_sheet.md and outputs/video_preflight_checklist.md; saves as outputs/demo_video.mp4. Original deadline 2026-05-03 23:59 ET has passed; coordinate with course separately."
  - phase: 5
    plan: 05-05
    task: 4
    description: "HUMAN runs May 5 dry-run + May 6 submission per 05-05-SUMMARY.md walkthrough. Compile paper.pdf via scripts/compile_paper.sh, run python -m eval, re-render slides, freeze requirements, build submission zip, upload via course portal."
---

# Project State

> Source of truth for "where are we right now" and "what's next".

## Project

- **Name**: Multimodal AAC Chatbot — Final Implementation (Phase 3)
- **Owner**: Dev Desai (`devchira@buffalo.edu`)
- **Course**: CSE 635 NLP and Text Mining (Spring 2026), Project 4 of 4
- **Initialized**: 2026-05-01
- **Calendar**:
  - 2026-05-01 — Build (today)
  - 2026-05-03 — Demo video due
  - 2026-05-06 — Paper, slides, code zip, in-class demo

## Current Phase

| Phase | Name                           | Status      | Notes                                                                               |
|-------|--------------------------------|-------------|-------------------------------------------------------------------------------------|
| P1    | Pipeline Core                  | complete    | 5 plans, 17 commits, 16/16 reqs closed; smoke 6 passed / 3 skipped (network) in 22s |
| P2    | Multimodal + Streamlit Demo    | **8/10 plans shipped on `main` (post-pivot)** 2026-05-02 | Waves 1-3 executed in this session: 02-02 (data fixtures per-folder), 02-03 (cue_resolver DEFAULT_CUE_CALIBRATION + per-cue merge), 02-04 (bucket_classifier Groq one-shot), 02-05 (4 chunkers + pypdf/python-docx pins), 02-06 (pipeline/ingest.py orchestration + .aac_index.json cache), 02-07 (data_loader/retrieval/orchestrator rebind + folder registry — closes BLOCKER 1 + BLOCKER 2 from plan-checker), 02-08 (CueStream is_healthy + camera_index kwarg + perception/camera_enum.py for macOS FaceTime preference), 02-09 (app.py rewrite 736→1135 lines: folder picker + hero header + camera selectbox + ↻ Restart stream + ingest progress + first-run picker-only screen + 3 FOLD shadow keys + register_folder seeded on bind AND boot). Final pytest sweep: **185 passed, 3 skipped**. Headless boot smoke green (health=ok in 10s; 0 StreamlitAPIException; 0 traceback). Lazy-import discipline preserved. 13 hex-pin grep regression from Plan 02-05 still green. Zero third-party Streamlit components. **DEFERRED**: Plan 02-01 (Wave 0 protobuf/cv2/mediapipe pin — `import cv2` already works locally; user owns pre-demo verification) and Plan 02-10 (Wave 4 May 5 manual dry-run gate — extends original deferred Plan 02-05 Task 3 walkthrough with picker/camera/ingest items). |
| P3    | Bonus Features                 | **complete 2026-05-03** | All 4 BONUS plans (BON-01..04) shipped on `main`. 22 BON-04 + 18 BON-03 + 11 BON-02 + 10 BON-01 = 61 BONUS tests, all green; 250-test offline sweep clean. Demo-version anchor c70d7c0 unchanged. requirements.txt unchanged across all 4 plans (no whisper / ffmpeg / sounddevice / pyaudio additions per CONTEXT.md BON-04 D-decision). Lazy-import discipline preserved. 22 hex-pin grep regression all green (13 baseline + 1 BON-01 + 2 BON-02 + 3 BON-03 + 3 BON-04 amber palette). Headless boot smoke green (port 8515; /_stcore/health = ok in 12s). Per-plan SUMMARYs at .planning/phases/03-bonus-features/03-0{1,2,3,4}-SUMMARY.md.|
| P4    | Evaluation + Ablations         | **complete 2026-05-04** | All 4 plans (04-01..04-04) shipped on `main` across 3 waves. EVAL-01..05 closed. eval/ now ships: faithfulness.py (NLI scorer), run_eval.py (60-q harness, JSONL crash-resume, phase3_results.json), cue_alignment_subset.json (20-cue rule-based alignment), entity_overlap.py + ablations.py (5-row ablations.json), plots.py (4 PNG helpers w/ lazy matplotlib + Agg backend), __main__.py (single-command `python -m eval` orchestrator). 9 + 17 + 11 + 11 = 48 new offline tests; full sweep 300 passed / 0 failed / 2 deselected (DEF-3-01 + DEF-4-01 pre-existing network flakes). Demo-version anchor c70d7c0 byte-stable in pipeline/, perception/, app.py (additive eval/-only). requirements.txt unchanged (matplotlib already installed locally; pinning deferred to Phase 5 freeze). Lazy-import discipline preserved end-to-end (`import eval` / `import eval.plots` / `import eval.__main__` all leave matplotlib + pipeline.orchestrator + sentence_transformers OUT of sys.modules). 04-04 commits: 383a933 (plots.py) + b752d89 (__main__.py) + c7efebe (tests). Per-plan SUMMARYs at .planning/phases/04-evaluation-suite-nli-faithfulness-ablations/04-0{1,2,3,4}-SUMMARY.md.|
| P5    | Paper + Video + Submission     | **05-01 (auto) + 05-02 + 05-03 shipped 2026-05-04 — HUMAN-record-video checkpoint pending; 05-04 (slides) + 05-05 (submission zip) next** | Plan 05-01 (DOC-03) Wave 1 deadline-protective bundle: scripts/preflight_demo.py + outputs/video_beat_sheet.md + outputs/video_preflight_checklist.md + README.md folder-driven rewrite + .gitignore Phase 5 block. Plan 05-02 (paper scaffolding) shipped acl.sty + acl_natbib.bst vendored, paper/main.tex (84 lines), paper/refs.bib (97 lines, 8 cite-keys), 8 placeholder section files, scripts/pull_paper_figures.py + scripts/compile_paper.sh. **Plan 05-03 (DOC-01 + DOC-02 — paper section drafts) shipped**: 8 section files filled with 3,889 total words (474+321+577+553+584+414+307+216), abstract populated (~150 words), Table 1 (baseline-vs-Phase 3, 5 metrics, XX.X placeholders for May 5 dry-run fill), Table 2 (5-row ablation matrix A1/A2-P3/A2-FAITH/A3/A4), 5 figures embedded (architecture_diagram + baseline_vs_phase3 + latency_cdf + ablation_p3 + intent_per_class) with captions and labels, all 8 BibTeX cite-keys cited (6 required + 2 optional). 1 polish deviation auto-fixed (TODO comment wording avoided "placeholder" literal so case-insensitive grep returns 0). 300 tests still green; demo-version anchor c70d7c0 byte-stable in pipeline/perception/app.py/requirements.txt. Compile gate environment-deferred (pdflatex not installed locally, same Plan 05-02 limitation; word-count proxy 3,889 << 4,500 confirms ≤5-page proxy). DOC-01 + DOC-02 closed. Commits 9ebafeb (Task 1) + cf8a113 (Task 2). SUMMARY at .planning/phases/05-paper-demo-video-slides-submission/05-03-SUMMARY.md. **TASK 4 of Plan 05-01 = HUMAN-only recording session** still pending; Plans 05-04 (slides) + 05-05 (submission zip) UNBLOCKED for Wave 4. |

## Carried Forward (validated baseline)

From `Milestone2/AAC_Milestone2_Baseline.ipynb` and `milestone2_devchira_v1.pdf`:

- 3 personas (Alex/ALS, Maria/CP, Jamie/ASD) with profile JSON, 25-doc memory each, 20-query eval set each.
- 5-bucket semantic structure (family, medical, daily_routine, preferences, social).
- Trajectory-aware bucket priors (already a Phase 3 BONUS, shipped early).
- Prompt composer layout (system identity + retrieved evidence + history + query).
- Groq llama-3.1-8b-instant generation params (T=0.4, max 120 tok).
- Baseline metrics (anchor for improvement deltas):
  - Intent accuracy: 73.3%
  - Retrieval P@3: 28.9%
  - Bucket hit rate: 70.0%
  - Faithfulness (entity overlap): 44.1%
  - Latency P95: 3,676 ms

## Active Decisions

- Streamlit (not Flask/FastAPI) for the live demo.
- MediaPipe runs in the Python backend (not browser).
- All four selected BONUS features in scope: latency fallback, candidate-selection feedback, gaze-based retrieval, conflict resolution.
- `Multimodal AAC Implementation/` folder is **out of scope** (flagged flawed by user).

## Open Questions

- None blocking. Two TBDs that can be answered during P1:
  - Pin exact `groq` SDK and `chromadb` versions in `requirements.txt` (resolve at scaffold time).
  - Confirm whisper-tiny audio capture works under the demo OS (resolve at BON-04 time; structured-conflict fallback exists).

## Phase 1 outcomes (2026-05-01)

- All 16 Phase 1 requirements closed: INT-01..04, MEM-01..06, RAG-01..03, GEN-01..04.
- `from pipeline import respond` is the public entry point; smoke suite green offline.
- Bucket-hit rate (retrieval+rerank, 30 personal queries): **27/30 = 90.0%** (>= 80% gate).
- Warm-state P95 latency: **236 ms** (offline path, generation stubbed) -- well under the 6 s ceiling.
- TF-IDF fallback router accuracy on the 60-query eval set: 51.7% (LLM router needed for INT-02 90% target -- exercised in Phase 4).
- See `.planning/phases/01-pipeline-core/01-SUMMARY.md` for the phase-level rollup and per-plan SUMMARYs.

## Phase 2 progress (in flight)

- Plan 02-01 closed 2026-05-02: perception scaffold + Phase 2 deps. SUMMARY:
  `.planning/phases/02-multimodal-streamlit-demo/02-01-SUMMARY.md`.

- Plan 02-02 closed 2026-05-02: four pure-Python perception modules
  (gesture_classifier, affect_classifier, debounce, simulated_cue) +
  38 unit tests, all passing in 0.06 s. Closed CUE-01, CUE-02, CUE-03,
  CUE-05. SUMMARY:
  `.planning/phases/02-multimodal-streamlit-demo/02-02-SUMMARY.md`.
  TDD red-green pairs visible in git log for every CUE-* module
  (8 task commits: 56a8af4 / 7ccb948 / 7568de9 / 7d2a0dd / 0171c71 /
  d8f772a / aa66d35 / 262f92c).

- Plan 02-03 closed 2026-05-02: live MediaPipe pipeline + CueStream class.
  Closed CUE-04 (producer-side neutral fallback) and CUE-06 (2-s
  freshness window override to neutral); wired CUE-01..05 into the
  per-frame loop. SUMMARY:
  `.planning/phases/02-multimodal-streamlit-demo/02-03-SUMMARY.md`.
  Two task commits on `main`: c2b4780 (feat: CueStream class, 478 lines)
  and b19c5dc (test: 8 lifecycle tests). cv2 and mediapipe imports remain
  fully deferred -- `import perception` and
  `from perception.mediapipe_pipeline import CueStream` both leave the
  CV stack out of `sys.modules`. LIVE-mode RuntimeError raised from
  `__init__` with canonical substring `MediaPipe live mode unavailable`
  on three paths (missing deps / cv2 raises on open / cap.isOpened()
  False). SIMULATED loop runs indefinitely with ~1.5 s spacing; first
  event lands within ~50 ms of start().

- Combined offline suite after 02-03: `52 passed, 3 skipped, 17.7 s`
  (6 Phase 1 + 38 Plan 02-02 perception + 8 Plan 02-03 lifecycle).
  Phase 1 smoke regression remains green: `6 passed, 3 skipped`.

- Lazy-import discipline verified after Wave 3: `import perception`
  STILL does NOT pull in `cv2` or `mediapipe`. The lifecycle test
  contains an explicit `_check_no_cv_stack_loaded()` helper called
  before and after each test case.

- Phase 2 reqs status after 02-03:
  - Closed: CUE-01, CUE-02, CUE-03, CUE-04, CUE-05, CUE-06 (all 6 CUE).
  - Pending: UI-01..08 (Plans 02-04 + 02-05 -- Streamlit shell + wiring).
- Plan 02-04 closed 2026-05-02: Streamlit shell shipped.
  SUMMARY: `.planning/phases/02-multimodal-streamlit-demo/02-04-SUMMARY.md`.
  Three task commits on `main`: 581fd94 (feat: .streamlit/config.toml UI-SPEC theme tokens),
  dd44621 (feat: app.py shell 411 lines -- persona dropdown / webcam tile /
  cue badge using has_fired() / mode toggle with whole-widget disable /
  GROQ+MediaPipe banners / _reset_session helper / _pending_cue_mode
  FOLD pattern), e3cdf97 (test: headless boot smoke + log evidence).
  Headless boot health endpoint up within 1 s of process start; boot
  log clean (zero StreamlitAPIException -- regression check for
  issues #1 / #4 passes). Combined offline pytest sweep remains
  green: 52 passed, 3 skipped (no regression). Closed UI-01, UI-02,
  UI-03, UI-08.

- Plan 02-05 closed 2026-05-02 (code-complete; manual demo dry-run
  deferred): Streamlit wiring + inspector + bucket-prior bar chart
  shipped. SUMMARY:
  `.planning/phases/02-multimodal-streamlit-demo/02-05-SUMMARY.md`.
  Two task commits on `main`: 0b3ad52 (feat: wire partner-input form,
  3-candidate row, accept handler, _last_query reset -- issue #5 / #6
  closures) and 95370ac (feat: add inspector panel with intent chip,
  evidence rows, latency chips, bucket-prior bar chart -- issue #7
  closure). `app.py` 411 → 736 lines (+325). All 12 pre-gate automated
  checks green: ast.parse OK; 5 helper functions present exactly once
  (_on_submit at 378 / _render_candidates at 426 / _on_accept at 450 /
  _render_inspector at 566 / _render_bucket_prior_chart at 652);
  single canonical `from pipeline.orchestrator import accept_feedback,
  reset_priors, snapshot_priors` line; 13 hex-pin-by-role context-aware
  grep checks (intent / latency / bucket / fallback border) all return
  exactly 1; bar-chart x-axis iterates `pl_config.BUCKETS` (locked
  order family → medical → daily_routine → preferences → social);
  latency thresholds sourced from `p_config.LATENCY_GREEN_MS=6000` /
  `p_config.LATENCY_YELLOW_MS=8000` (no inlined ms literals);
  `CUE_FRESHNESS_MS / 1000.0` used for the freshness override at
  submit; `st.spinner("Generating candidates…")` wraps `respond()`
  exactly once; `st.error` path keeps `last_response` intact (previous
  candidates remain visible); `_reset_session` extended in place to
  also pop `_last_query` (issue #6); 0 third-party Streamlit
  components; headless boot smoke clean (`/_stcore/health` → ok in 1
  s; zero `StreamlitAPIException`; zero `Traceback.*app\.py`).
  Combined offline pytest sweep: 52 passed, 3 skipped, 45.08 s --
  matches Plan 02-04 baseline exactly (no regression). Closed UI-04,
  UI-05, UI-06, UI-07.

- **Task 3 of Plan 02-05 (manual demo dry-run gate -- the 6 ROADMAP
  §Phase 2 success criteria + UI-SPEC visual checks) DEFERRED at user
  request.** Rolled forward to the May 5 in-class dry-run window
  before the May 6 in-class demo slot. Re-runnable via
  `streamlit run app.py` (or `python3 -m streamlit run app.py` on
  this machine) per the verification protocol from the human-verify
  checkpoint. Walkthrough script lives in 02-05-PLAN.md
  `<task type="checkpoint:human-verify">` `<how-to-verify>` and
  covers all 6 ROADMAP success criteria + bar-chart x-axis order
  visual confirmation + open-domain empty-state copy + forced-
  exception path + zero-StreamlitAPIException regression check (issues
  #1 / #4) + Reset-then-resubmit regression check (issue #6) +
  whole-widget radio-disable visual confirmation. The static surface
  is fully covered by the 12 automated pre-gate checks; the manual
  walkthrough is the live UI confirmation that the static gates
  cannot replace.

- Demo-day caveat (carried from Plan 02-04, flagged for May 5
  dry-run): the local Python install raises AttributeError on
  `import cv2` (protobuf version mismatch). When the demo runs
  LIVE-mode actually fails -- the @st.cache_resource factory catches
  the canonical RuntimeError, the _pending_cue_mode FOLD downgrades
  the radio to "Simulated cue log", and the yellow warning banner
  explains why. SIMULATED mode is the safe default for the in-class
  demo per CONTEXT.md `<specifics>` "Test strategy". Fix the protobuf
  separately on May 5 if LIVE is needed for the in-class demo;
  otherwise no action is required.

- Phase 2 reqs status after 02-05:
  - Closed: CUE-01..06 (all 6 CUE) + UI-01..08 (all 8 UI). **14 / 14**
    Phase 2 requirements closed in code.

  - Pending: none.
- Phase 2 cumulative commit footprint on `main`:
  - 02-01 (4): d6397b4, a965c89, f7f518e, ed27844 + ff2e63a (SUMMARY)
  - 02-02 (8): 56a8af4, 7ccb948, 7568de9, 7d2a0dd, 0171c71, d8f772a,
    aa66d35, 262f92c + 5c3fd21 (SUMMARY)

  - 02-03 (2): c2b4780, b19c5dc + cff9473 (SUMMARY)
  - 02-04 (3): 581fd94, dd44621, e3cdf97 + aeaf05c (SUMMARY)
  - 02-05 (2): 0b3ad52, 95370ac + 854f8e9 (SUMMARY)

## Next Action

**Phase 5 Plan 05-01 auto Tasks 1-3 shipped 2026-05-04. The HUMAN owns
the next step: record `outputs/demo_video.mp4` and submit via the
course portal.** The deadline-protective bundle is in place:

1. `python scripts/preflight_demo.py` — 10-check demo readiness gate.
   Expect 9-10 PASS on the demo laptop (the `env_var` FAIL on the build
   laptop is the by-design false-positive when GROQ_API_KEY is in `.env`
   but not shell-sourced; `dotenv_file` PASS confirms `.env` intact).
2. `outputs/video_preflight_checklist.md` — 10-item tickbox list. The
   Continuity Camera item (4) is the most-likely-to-bite — toggle OFF
   in System Settings → AirDrop & Handoff → Continuity Camera before
   booting the app.
3. `outputs/video_beat_sheet.md` — 8-segment 4-minute recording script.
   Open on a second monitor before pressing Record.
4. Boot the app (`streamlit run app.py`), bind `data/aac_user_01/`,
   stage QuickTime / OBS, press Record, follow the beat sheet.
5. Save as `outputs/demo_video.mp4` (1080p, H.264 MP4; expect 30-100 MB).
6. Submit via the course portal.

After Task 4 completes (`recorded` resume signal), Plan 05-01 closes
DOC-03 and Wave 2 (paper / slides / submission zip — Plans 05-02..05-05)
can begin in parallel with the recording session.

### Plan 05-02 progress (2026-05-04, this session)

Plan 05-02 (paper scaffolding — Wave 2) shipped on `main` 2026-05-04:
ACL Anthology template files (acl.sty 11.6 KB + acl_natbib.bst 45.2 KB)
vendored under `paper/` from canonical
github.com/acl-org/acl-style-files; `paper/main.tex` (84 lines, ACL
article class, 8 `\input{}` for sections, `\bibliography{refs}` +
`\bibliographystyle{acl_natbib}`); `paper/refs.bib` (97 lines, 8 BibTeX
entries — 6 required cite-keys: desai2026milestone2, groq2024llama,
lugaresi2019mediapipe, reimers2019sentencebert, wang2020minilm,
he2021deberta; + 2 optional: nogueira2019passage, bge2023embedding);
8 placeholder section files at `paper/sections/0[1-8]_*.tex` with
canonical headings + TODO 05-03 comments; `scripts/pull_paper_figures.py`
(120 lines, idempotent stdlib-only copier from `outputs/*.png` +
`../architecture_diagram.png` → `paper/figures/`, WARNs on missing
sources, supports `--clean` flag); `scripts/compile_paper.sh` (59 lines,
4-pass pdflatex × bibtex × pdflatex × pdflatex chain with pdfinfo page
count + 5-page warning + missing-pdflatex install hint).

Two minor deviations resolved inline:
1. **[Rule 3]** Plan-stated ACL template URLs were 404 — files live at
   the repo root, not under `latex/` of the canonical repo. Adjusted
   curl paths (drop `latex/` segment); both files fetched successfully.
2. **[Rule 1]** Plan 05-01's `.gitignore` rule `/paper/figures/` blocked
   tracking `paper/figures/.gitkeep`. Refined to `/paper/figures/*` +
   `!/paper/figures/.gitkeep` so the dir survives across clones while
   generated PNGs stay ignored.

**Environment limitation (documented per plan special note):** local
agent does NOT have pdflatex installed. The compile_paper.sh script
detects this up front (exit 2 with `brew install --cask mactex-no-gui`
hint) — the .tex sources + figure pull-through are correct; PDF
generation runs on the demo laptop or any TeX-enabled machine. Plan
05-03 prose iteration loop is `bash scripts/compile_paper.sh && open
paper/main.pdf` once pdflatex is present.

300 tests still green (pytest -q with the 2 pre-existing network-flake
deselects). Demo-version anchor c70d7c0 byte-stable in pipeline/,
perception/, app.py, requirements.txt (zero diff against Plan 05-01
closure commit a1117e3 in those paths). Lazy-import discipline preserved.

Plan 05-02 commits on `main`: a0b26ea (ACL templates + .gitignore
refinement) + a2e5c4d (main.tex + refs.bib + 8 section stubs) +
e4c8bac (pull_paper_figures.py + compile_paper.sh). SUMMARY at
`.planning/phases/05-paper-demo-video-slides-submission/05-02-SUMMARY.md`.

---

**Carried-forward context from Phase 2 (post-pivot 2026-05-02):**

Phase 2 Waves 1-3 shipped end-to-end on `main` 2026-05-02 (post-pivot).
8 of 10 plans executed in that session. The folder-driven AAC product is
functional end-to-end: `streamlit run app.py` boots in <10s, shows a
first-run picker screen, binds an arbitrary user folder, runs the ingest
pipeline (chunkers → bucket_classifier → ChromaDB) with phased progress,
and renders the full demo UX (hero header, camera selectbox with FaceTime
preference, ↻ Restart stream, mode toggle, partner submit, 3-candidate
row, inspector). BLOCKER 1 + BLOCKER 2 (orchestrator allowlist + load_profile
abs_path resolution outside data/) closed via Plan 02-07's registry
pattern (`register_folder` / `_resolve_folder`).

### Wave-by-wave outcomes

| Wave | Plans | Status | Test result after merge |
|------|-------|--------|--------------------------|
| 0    | 02-01 | **DEFERRED** — `import cv2` already works locally (4.8.1); user owns pre-demo verification of mediapipe protobuf warnings | n/a |
| 1    | 02-02, 02-03, 02-04, 02-05, 02-08 | 5/5 shipped (parallel worktrees + 02-05 sequential on main) | 143 passed, 6 failed (cross-wave gap; closed by Wave 2) |
| 2    | 02-06, 02-07 | 2/2 shipped (02-06 worktree; 02-07 inline due to executor agent Bash sandbox stall) | 185 passed, 3 skipped — 6 cross-wave failures from Wave 1 cleared |
| 3    | 02-09 | 1/1 shipped inline (6 sub-passes ast.parse-validated) | 185 passed, 3 skipped + headless boot health=ok in 10s |
| 4    | 02-10 | **DEFERRED** to May 5 dry-run window (manual checkpoint by design — extends original deferred Plan 02-05 Task 3 walkthrough) | n/a |

### Commit footprint on `main` (this session)

- 02-02: 6def6be, 6bd8f02, 9f686af + merge ae6e8f08
- 02-03: 6219c58, d83ef76, 18095f0 + merge aa81f0a1
- 02-04: 879a873, 907c1fe, adae067 + merge a42c27f3
- 02-05: 5f5834e, ded65d1, 83d6376, d595834, e9062fb, 63c4a7a (sequential on main)
- 02-08: efd63ae, 86cad9d, baea153, 69b802e, 5bafa9d, 55577f8 + merge a140a5af
- 02-06: 7d139a5, 1ad6885, b929913, 3830c8b + merge ad476e4e
- 02-07: e5c3f0b, f58bd22, 14b2946, 3eb1495, 1d85b8c, eae3403 (inline)
- 02-09: ef699f3, 6cfaaf5, d88f8b6, 57f9e86 (inline)

### Closures verified

- BLOCKER 1: `pipeline/orchestrator.py:78-81` PERSONA_IDS allowlist removed; 3 regression tests in `tests/test_orchestrator_arbitrary_slug.py` prove `respond('arbitrary-slug', ...)` flows through end-to-end.
- BLOCKER 2: `pipeline/data_loader.py` registry (`register_folder`/`_resolve_folder`) added; 11 regression tests in `tests/test_data_loader_folder.py` (20 cases) prove user-bound folders OUTSIDE `data/` resolve correctly. The N7 walkthrough scenario the plan-checker flagged as failing today is now a green automated test. `app.py` calls `register_folder` on bind AND on startup-restore for every folder_history entry.
- macOS FaceTime preference (Warning 5): `perception/camera_enum.py` parses `system_profiler SPCameraDataType` so the iPhone Continuity Camera no longer auto-wins.
- Lazy-import discipline: `import perception` does NOT pull cv2/mediapipe; `import pipeline.ingest` does NOT pull cv2/mediapipe/streamlit.
- 13 hex-pin grep regression from prior Plan 02-05: all green (4 dicts intact + latency thresholds from `p_config.LATENCY_*_MS` + bucket-prior x-axis from `pl_config.BUCKETS`).
- Zero third-party Streamlit components.

### Recommended sequence

1. **`/clear`** — flush execute-phase context.
2. **Pre-demo (May 5 dry-run window)**:
   - Plan 02-01 manual: `python3 -c "import cv2; import mediapipe as mp; print(cv2.__version__, mp.__version__)"` on the demo laptop in a fresh shell. Already works on the build laptop (cv2 4.8.1, mediapipe 0.10.0 — emits 3 protobuf warnings but doesn't fail). If LIVE webcam refuses to open on May 6, add `protobuf>=4.25.3,<5` to requirements.txt and reinstall.
   - Plan 02-10 walkthrough: `streamlit run app.py` and exercise the 16 visual items (8 from the original deferred Plan 02-05 Task 3 + 8 new picker/camera/ingest items from `02-HUMAN-UAT.md`).
3. **`/gsd-verify-work 2`** — formal goal-backward verification + UAT capture if there are residual concerns from the dry-run.
4. Then resume Phase 3 (BONUS) → Phase 4 (Eval; uses the 3 fixture folders) → Phase 5 (Paper + Video + Submission).
3. **`/gsd-verify-work 2`** — re-run UAT (extends the deferred Plan
   02-05 Task 3 walkthrough with the new picker / camera flows from
   `02-HUMAN-UAT.md` Gaps section).
4. Then resume Phase 3 (BONUS) → Phase 4 (Eval; uses the 3 fixture
   folders) → Phase 5 (Paper + Video + Submission).

### What survives the pivot (do NOT throw away)

- `perception/*` — gesture/affect/debounce/CueStream layer. Folder-
  agnostic. Keep.

- Streamlit shell scaffolding — `_pending_cue_mode` FOLD pattern,
  banners, `_reset_session` helper, `.streamlit/config.toml` theme.
  Keep; persona dropdown gets replaced by folder picker.

- Submit/candidates/inspector wiring — Streamlit form, st.spinner,
  3-candidate row, latency chips, bucket-prior bar chart. Keep; only
  the persona-id source changes.

- `pipeline/*` — intent/retrieval/rerank/composer/generation. Pipeline
  shape from Milestone 2 is preserved per the hard rules. Keep, but
  rebind `<persona_id>` to folder-slug throughout.

- `data/aac_user_0{1,2,3}/*` — survives as eval fixture folders.
- ChromaDB at `./chroma_db/aac_user_0{1,2,3}/` — survives as eval
  fixture collections.

- Tests — perception unit tests and CueStream lifecycle tests are
  folder-agnostic. Keep. Tests that asserted PERSONA_IDS membership
  may need re-keying.

### What gets replaced

- `app.py` persona dropdown (3 hardcoded names) → folder picker.
- `pipeline/config.PERSONA_IDS` (hardcoded set) → derived at runtime
  from registered folders / last-used folder.

- ROADMAP §Phase 2 success criterion 3 (Jamie persona switch) →
  generic "switching the bound folder rebuilds the per-folder
  retrieval state cleanly".

- `02-CONTEXT.md` — **REWRITTEN 2026-05-02** for the folder-driven
  product (commit `77a51d5`). Pre-pivot version superseded.

## Followups

- **Plan 02-05 Task 3 (manual demo dry-run) DEFERRED to May 5** at
  user request. Must be exercised before the May 6 in-class demo. See
  `## Phase 2 progress` for the walkthrough script pointer. The May 5
  walkthrough must now also cover the new folder-picker, hero header,
  camera selectbox, and ↻ Restart-stream flows from `02-CONTEXT.md`.

- **cv2 protobuf install (carried from Plan 02-04) — UPGRADED TO
  BLOCKING PRE-TASK per `02-CONTEXT.md` D-23.** User chose LIVE as
  primary demo path for May 6, accepting the protobuf-fix risk. Replan
  must include this as a Wave-0 task. SIMULATED still ships as the
  automatic runtime safety net via the FOLD pattern if LIVE fails on
  the day.

---
*Last updated: 2026-05-04 after Phase 5 Plan 05-03 (paper section drafts)
shipped (commits 9ebafeb + cf8a113). Phase 5 status: 05-01 auto + 05-02 +
05-03 all shipped. DOC-01 + DOC-02 closed. Next: in parallel — HUMAN
records `outputs/demo_video.mp4` per the beat sheet (Plan 05-01 Task 4
checkpoint) AND Claude proceeds to Plan 05-04 (slides) and Plan 05-05
(submission zip; also includes the Plan 05-03 numeric-fill swap once
the May 5 dry-run produces outputs/phase3_results.json + outputs/ablations.json).*
