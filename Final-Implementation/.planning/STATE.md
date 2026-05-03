---
gsd_state_version: 1.0
milestone: v1.5
milestone_name: milestone
status: unknown
last_updated: "2026-05-02T19:50:00.000Z"
progress:
  total_phases: 2
  completed_phases: 2
  total_plans: 10
  completed_plans: 11
  percent: 100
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
| P2    | Multimodal + Streamlit Demo    | **ready to execute (post-pivot replan)** 2026-05-02 | 10 PLAN.md files across 4 execution waves (W0 BLOCKING protobuf → W1 5-parallel → W2 2-parallel → W3 app.py → W4 manual gate). All 14 reqs (CUE-01..06, UI-01..08) claimed; all 23 D-decisions (D-01..D-23) covered in plan must_haves; verification PASSED on iteration 2/3 (2 prior blockers — orchestrator allowlist + load_profile abs_path resolution — closed via Plan 02-07 Tasks 1-6 registry pattern). Pre-pivot Phase 2 code on `main` (perception/*, app.py shell scaffolding, pipeline/*) survives untouched per `<code_context>` survives-vs-replaces map; CUE-01..06 stay closed. Next: `/clear` → `/gsd-execute-phase 2`. |
| P3    | Bonus Features                 | not started |                                                                                     |
| P4    | Evaluation + Ablations         | not started |                                                                                     |
| P5    | Paper + Video + Submission     | not started |                                                                                     |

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

**Phase 2 replan complete 2026-05-02 (post-pivot).** 10 PLAN.md files
written across 4 execution waves; `gsd-plan-checker` PASSED on
revision iteration 2/3. The 2 prior-pass blockers (`pipeline/orchestrator.py`
PERSONA_IDS allowlist guard at lines 78-81; `pipeline/data_loader.load_profile`
inability to resolve abs_paths outside `data/`) are closed via Plan
02-07's registry pattern (new `register_folder(slug, abs_path)` +
`_resolve_folder(slug)` in `pipeline/data_loader.py`; allowlist guard
removed; orchestrator delegates validation to `load_profile`). All 5
warnings (wave reassignments, `02-09` depends_on completeness, macOS
camera friendly-name detection via `system_profiler SPCameraDataType`,
D-XX traceability in 02-07 `must_haves`, per-pass `ast.parse`
acceptance_criterion on 02-09 Task 3) closed.

### Wave structure

| Wave | Plans | What it builds |
|------|-------|----------------|
| 0    | 02-01 | BLOCKING protobuf / cv2 / mediapipe alignment (D-23; manual install + verify, autonomous: false) |
| 1    | 02-02, 02-03, 02-04, 02-05, 02-08 | Data fixture migration; `cue_resolver` DEFAULT_CUE_CALIBRATION + per-cue merge (D-15..D-18); `bucket_classifier` (D-08); 4 chunkers (D-10); `CueStream.is_healthy()` + `camera_index` kwarg + `perception/camera_enum.py` (D-19, D-20, D-21) |
| 2    | 02-06, 02-07 | `pipeline/ingest.py` orchestration + `.aac_index.json` cache (D-11..D-14); `data_loader` + `retrieval` rebind to per-folder + orchestrator allowlist removal + folder registry seed (D-01, D-04, D-05, D-13, D-17) |
| 3    | 02-09 | `app.py` rewrite — folder picker + hero header + camera selectbox + ↻ Restart stream + ingest progress + first-run picker-only screen + register_folder seeding (D-01..D-07, D-12, D-19, D-20, D-22) |
| 4    | 02-10 | Lazy-import regression + headless boot smoke + extended May 5 manual dry-run gate (covers existing 8 visual items + 8 new picker/camera/ingest items from `02-HUMAN-UAT.md`) |

### Recommended sequence

1. **`/clear`** — flush plan-phase context.
2. **`/gsd-execute-phase 2`** — ship the pivoted Phase 2 wave-by-wave
   (Wave 0 protobuf fix is interactive; Waves 1-3 autonomous; Wave 4
   gate is the May 5 manual dry-run walkthrough).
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
*Last updated: 2026-05-02 after `/gsd-discuss-phase 2` rewrote the
post-pivot context. 23 implementation decisions captured (D-01..D-23)
in `.planning/phases/02-multimodal-streamlit-demo/02-CONTEXT.md`;
audit trail in `02-DISCUSSION-LOG.md`. Next: `/clear` then
`/gsd-plan-phase 2`.*
