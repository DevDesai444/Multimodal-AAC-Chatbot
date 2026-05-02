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
| P2    | Multimodal + Streamlit Demo    | in progress      | Plans 02-01 + 02-02 + 02-03 + 02-04 closed 2026-05-02 (17 commits total). 02-04 shipped .streamlit/config.toml + app.py Streamlit shell (411 lines) -- persona dropdown, webcam tile via @st.cache_resource(CueStream) factory, cue badge using has_fired(), mode toggle with whole-widget disable on Live failure, GROQ+MediaPipe banners, _reset_session shared helper, _pending_cue_mode FOLD pattern. Closed UI-01, UI-02, UI-03, UI-08. Headless boot smoke green (health up in 1 s; zero StreamlitAPIException). 1 plan remains (02-05 -- partner-input form, candidates, inspector, bucket-prior chart). |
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
- Phase 2 reqs status after 02-04:
  - Closed: CUE-01..06 (all 6 CUE) + UI-01, UI-02, UI-03, UI-08 (4 of 8 UI).
  - Pending: UI-04, UI-05, UI-06, UI-07 (Plan 02-05 -- partner-input
    form + candidates + inspector + bucket-prior chart + reset wiring).
- Demo-day caveat (flagged for May 5 dry-run): the local Python
  install raises AttributeError on `import cv2` (protobuf version
  mismatch). When the demo runs LIVE-mode actually fails -- the
  @st.cache_resource factory catches the canonical RuntimeError, the
  _pending_cue_mode FOLD downgrades the radio to "Simulated cue log",
  and the yellow warning banner explains why. SIMULATED mode is the
  safe default for the in-class demo per CONTEXT.md `<specifics>`
  "Test strategy". Fix the protobuf separately on May 5 if LIVE is
  needed.

## Next Action

Run `/gsd-execute-phase 2` to continue Phase 2 with Plan 02-05
(Wiring + inspector -- partner-input form, 3-candidate row, inspector
panel, bucket-prior chart, accept-button feedback wiring). Closes
UI-04, UI-05, UI-06, UI-07. Wave 5.

---
*Last updated: 2026-05-02 after Plan 02-04 (Streamlit shell) shipped.*
