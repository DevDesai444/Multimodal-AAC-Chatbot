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
| P2    | Multimodal + Streamlit Demo    | in progress      | Plan 02-01 closed 2026-05-02 (4 commits, scaffold for `perception/` + Phase 2 deps). 4 plans remain (02-02..02-05). |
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
  `.planning/phases/02-multimodal-streamlit-demo/02-01-SUMMARY.md`. Reqs
  partially covered (CUE-01, CUE-02, CUE-03, CUE-05, CUE-06 listed in plan
  frontmatter; final REQ closure happens when Plan 02-02/02-03 ship the
  classifier + debounce + simulated cue + live MediaPipe pipeline).
- Phase 1 smoke remains green (`6 passed, 3 skipped`) — perception
  scaffold introduced no regression in the sealed pipeline surface.
- Lazy-import discipline verified: `import perception` does NOT pull in
  `cv2` or `mediapipe`. Heavy CV deps stay deferred for Plans 02-03/04.

## Next Action

Run `/gsd-execute-phase 2` to continue Phase 2 with Plan 02-02
(pure-Python perception modules + unit tests — gesture_classifier,
affect_classifier, debounce, simulated_cue). Wave 2.

---
*Last updated: 2026-05-02 after Plan 02-01 (perception scaffold) shipped.*
