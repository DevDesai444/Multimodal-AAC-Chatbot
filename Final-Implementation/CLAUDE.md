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
- **Carry forward the Milestone 2 baseline** (`Milestone2/`) as the starting
  point. Reuse the 75 memory docs, 60 eval queries, and 3 profile JSONs
  unchanged. The pipeline shape (3-class intent → 5-bucket retrieval →
  rerank → prompt composer → Groq llama-3.1) is preserved; only the
  *implementation* of each stage is upgraded.
- **Latency budget**: < 6 s end-to-end (course spec). BON-01 latency
  fallback is the safety net.
- **Live demo is real.** The Streamlit app must run unscripted on the
  presenter's laptop with a webcam during the May 6 in-class slot.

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

## Datasets (carried from Milestone 2)

- `data/all_memories.json` — 75 documents (25 per persona × 5 buckets).
- `data/eval_queries.json` — 60 labelled queries (20 per persona).
- `data/profile_aac_user_0{1,2,3}.json` — Alex / Maria / Jamie profiles
  with per-user `cue_calibration`.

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
- **Vector store**: ChromaDB persisted at `./chroma_db/<persona_id>/`.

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
