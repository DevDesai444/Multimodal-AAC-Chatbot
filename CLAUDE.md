# Multimodal AAC Chatbot — Project Guide

> CSE 635 (Spring 2026) Final Project — Project 4: Multimodal AAC Chatbot.
> Owner: Dev Desai (`devchira@buffalo.edu`).

## Read first

- `.planning/PROJECT.md` — what we're building, why, and key decisions.
- `.planning/REQUIREMENTS.md` — REQ-IDs with acceptance criteria.
- `.planning/ROADMAP.md` — five phases with file-level plan stubs.
- `.planning/STATE.md` — current phase status and next action.
- `Milestone2/milestone2_devchira_v1.pdf` — baseline paper (the system this Phase 3 extends).
- `ProjectTopics_2026_CSE_635__NLP_and_Text_Mining_Final.pdf` — course brief, P4.

## Hard rules for this project

- **The folder `../Multimodal AAC Implementation/` is OUT OF SCOPE** —
  flagged by the owner as a flawed implementation. Do not import from it,
  reference it, or benchmark against it.
- **Training-free only.** No fine-tuning. Identity must come from runtime
  evidence injection.
- **Product surface = folder-driven AAC, not 3 hardcoded personas.**
  (Pivot 2026-05-02 during `/gsd-verify-work 2`.) The shipped UX gives the
  end-user a control to pick a *local folder named after the AAC user*; the
  app ingests every file in that folder (`.pdf`, `.json`, plain text, etc.)
  at runtime, indexes it, and uses it for retrieval-augmented generation
  alongside the multimodal cue layer. The Milestone 2 Alex/Maria/Jamie set
  is now an **implementation reference and eval fixture**, not the product
  surface. Persona dropdowns hardcoded to those three names are a smell.
- **Pipeline shape from Milestone 2 is preserved** — 3-class intent →
  5-bucket retrieval → rerank → prompt composer → Groq llama-3.1. Only the
  *data-layer* and *persona-binding* are pivoting; the cognitive stages stay.
- **Eval can use Milestone 2 fixtures.** The 75 memory docs / 60 labelled
  queries / 3 profile JSONs from `Milestone2/` are valid as **three sample
  folders** the eval harness loads by path. Phase 4 evaluation is allowed
  (and encouraged) to reuse them as canonical eval fixtures even after the
  product surface pivots to folder-picker.
- **Latency budget**: < 6 s end-to-end (course spec). BON-01 latency
  fallback is the safety net.
- **Live demo is real.** The Streamlit app must run unscripted on the
  presenter's laptop with a webcam during the May 6 in-class slot.
- **Camera selection is a real concern on macOS.** `cv2.VideoCapture(0)`
  silently picks the iPhone Continuity Camera over the built-in FaceTime
  camera; the live cue stream can also hang silently. Any plan that touches
  the live perception path MUST expose camera-index selection in the UI
  AND provide an in-app retry / restart-stream control. Discovered during
  Test 1 of `/gsd-verify-work 2` on 2026-05-02 — captured in
  `02-HUMAN-UAT.md` Gaps.

## Calendar (do not slip)

| Date         | Deliverable                          |
|--------------|--------------------------------------|
| 2026-05-01   | All Phase 3 code + Streamlit demo working end-to-end. |
| 2026-05-03   | Demo video submitted.                |
| 2026-05-06   | ACL paper (≤5 p), slides, code zip, in-class demo. |

## Workflow

This project uses GSD (`/gsd-*` slash commands) for planning + execution.
After init, run `/gsd-plan-phase 1` to generate PLAN.md for Phase 1 from
the ROADMAP stub, then `/gsd-execute-phase 1` to ship it.

## Repo layout (Phase 3 target)

```
Final-Implementation/
├── app.py                     # Streamlit demo
├── pipeline/                  # agentic core (intent, retrieval, rerank, gen, NLI)
├── perception/                # MediaPipe live cue pipeline
├── data/                      # mirrored from Milestone2/data/
├── eval/                      # eval runner + ablations + plots
├── outputs/                   # results JSON, plots, demo_video.mp4, slides.pptx
├── tests/
├── requirements.txt
├── .env.example               # GROQ_API_KEY=...
├── README.md
└── .planning/                 # PROJECT, REQUIREMENTS, ROADMAP, STATE
```

## Datasets (carried from Milestone 2 — eval fixtures, NOT shipped product surface)

These three persona folders live on as **canonical eval fixtures** so the
ACL paper's delta-vs-baseline numbers stay reproducible. They are NOT the
product surface — the shipped UX is folder-driven (see hard rules above).

- `data/all_memories.json` — 75 documents (25 per persona × 5 buckets).
- `data/eval_queries.json` — 60 labelled queries (20 per persona).
- `data/profile_aac_user_0{1,2,3}.json` — Alex / Maria / Jamie profiles
  with per-user `cue_calibration`. Treat as three sample folders the eval
  harness loads by path.

## LLM + model choices (Phase 3)

- **Generation**: Groq `llama-3.1-8b-instant` (primary). `llama-3.2-3b-instant`
  as the BON-01 latency-fallback tier.
- **Intent router**: zero-shot CoT against the same Groq model; TF-IDF
  anchor router from Milestone 2 as fallback on JSON parse / timeout.
- **Embedder**: `sentence-transformers/all-MiniLM-L6-v2`. Ablation row
  uses `BAAI/bge-small-en-v1.5`.
- **Reranker**: `cross-encoder/ms-marco-MiniLM-L-6-v2`.
- **Faithfulness NLI**: `cross-encoder/nli-deberta-v3-small` (or any small
  cross-encoder NLI model that fits the laptop).
- **Vector store**: ChromaDB persisted at `./chroma_db/<folder_slug>/`
  where `<folder_slug>` is derived from the user-selected folder name
  (post-pivot). Eval reuses `./chroma_db/aac_user_0{1,2,3}/` as fixtures.

## Demo ingredients

- Webcam-capable laptop, well-lit space.
- `.env` with `GROQ_API_KEY` set.
- Pre-warmed ChromaDB collection (`python -m pipeline.retrieval --ingest`).
- Smoke test passing.

## Things to never do here

- Hard-code API keys.
- Commit `.env` (gitignored).
- Import or reference `../Multimodal AAC Implementation/`.
- Add fine-tuning code.
- Skip the smoke test before demo day.
