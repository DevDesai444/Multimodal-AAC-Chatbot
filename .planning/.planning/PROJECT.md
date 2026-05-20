# Multimodal AAC Chatbot — Final Implementation (Phase 3)

> CSE 635 (Spring 2026) Final Project — Project 4 of 4 in the course brief
> Owner: Dev Desai (`devchira@buffalo.edu`)
> Course instructor: Rohini K. Srihari

## What This Is

A **training-free, agentic Augmentative and Alternative Communication (AAC)
chatbot** that preserves a user's communicative identity through real-time
retrieval from a personalised memory store and synchronises output with
non-verbal cues (facial gestures, head movements, hand signs, gaze) captured
live via webcam. The Final-Implementation/ codebase ships:

1. A **Streamlit web app** (the live demo system the course requires).
2. A **Python-side MediaPipe pipeline** that turns webcam frames into cue
   events (`thumbs_up`, `head_nod_neg`, `smile`, `head_shake`, `neutral`,
   plus iris-gaze region triggers).
3. The full **Phase 3 agentic pipeline** — LLM intent router, dense
   embedding retrieval over 5 semantic buckets in ChromaDB, cross-encoder
   reranking, training-free LLM generation with stylistic constraints, and
   a session feedback loop that updates retrieval weights from user
   accept/reject signals.
4. **NLI-based faithfulness evaluation** plus end-to-end metrics
   (intent acc, P@3, bucket hit rate, faithfulness, P95 latency, multimodal
   alignment, perceived authenticity Likert).
5. An **ACL-format final paper (≤5 pages)** and an in-class live demo on
   2026-05-06.

## Core Value

> **The user's body actively participates in shaping their generated voice,
> with no model fine-tuning and no leakage of public knowledge into personal
> claims.**

If a partner asks "Want to watch a movie?" while the AAC user gives a
thumbs-up, the system must (a) retrieve the *correct* personal memory bucket,
(b) generate a response in the user's distinct voice, (c) reflect the
positive cue in tone, and (d) refuse to fabricate facts not in evidence —
all under 6 seconds end-to-end.

## Why Now

- **Phase 3 is the graded capstone** of the course (25% of project grade,
  per the course brief).
- Milestone 2 (April 17, 2026) shipped a baseline notebook
  (`Milestone2/AAC_Milestone2_Baseline.ipynb`) that quantified five concrete
  weaknesses; the milestone report explicitly committed to fixing them in
  Phase 3.
- A separate older folder, `Multimodal AAC Implementation/`, is **out of
  scope** — it is a flawed implementation and is explicitly ignored by this
  project. All Phase 3 work lives under `Final-Implementation/`.

## Hard Deadlines

| Date           | Deliverable                                                      |
|----------------|------------------------------------------------------------------|
| **2026-05-01** | Today. Working end-to-end Streamlit app + all Phase 3 upgrades.  |
| **2026-05-03** | Demo video submission.                                           |
| **2026-05-06** | ACL-format paper, code zip, .pptx, in-class live demo.           |

This is a **single-day build** (May 1) followed by polish, video, and paper.
The roadmap is structured so the critical path completes today and bonuses
land in priority order.

## Constraints

| Constraint        | Detail                                                                                              |
|-------------------|-----------------------------------------------------------------------------------------------------|
| Solo developer    | One person (Dev). No partner. Course allows max 2.                                                  |
| Synthetic data    | Real AAC user data is unavailable; corpus is LLM-generated and reviewed manually. Reused from M2.   |
| Training-free     | No fine-tuning of any model. Identity must come from runtime evidence injection.                    |
| Latency target    | < 6 s end-to-end response time (course spec). Baseline P95 was 3.7 s; budget left for new stages.   |
| ACL paper limit   | 5 pages max for the report.                                                                         |
| Live demo         | In-class May 6, real webcam, real LLM call. Must work without re-running notebook cells.            |
| LLM provider      | Groq `llama-3.1-8b-instant` is the primary generation model (continuation from baseline).           |
| Paper format      | ACL Anthology LaTeX style. Include graphs and visualisations of observations, not just descriptions.|
| Submission shape  | `ProjectPhase3_<UBid1>_<UBid2>.zip` containing code, .pdf paper, .pptx slides.                      |

## Product surface — folder-driven AAC (pivoted 2026-05-02)

The shipped UX is **not** a fixed roster of three named personas. It is a
generic AAC product where the end-user names a local folder after themselves
and points the app at it. The app:

1. Indexes every supported file in the folder (`.pdf`, `.json`, plain text,
   markdown, etc.) into a per-folder ChromaDB collection at runtime.
2. Treats the folder name as the persona-id / display name.
3. Uses the indexed documents as retrieval evidence for personal queries,
   alongside the multimodal cue layer.
4. Persists the binding so a returning user picks the folder once.

Production-polish bar applies: friendly first-run onboarding, ingestion
progress, error states, persistence across sessions, sensible empty
states.

### Eval fixtures (carried forward from Milestone 2 baseline)

The Milestone 2 set lives on as **three sample folders** the eval harness
loads by path. They are NOT the product surface; they are canonical
fixtures so the ACL paper's delta-vs-baseline numbers stay reproducible.

| Fixture folder | Display name  | Condition                        | Style                                 |
|----------------|---------------|----------------------------------|---------------------------------------|
| `aac_user_01`  | Alex Carter   | ALS (diagnosed 2021), 34         | Short, sarcastic, dark humour         |
| `aac_user_02`  | Maria Santos  | Cerebral Palsy (since birth), 28 | Warm, expressive                      |
| `aac_user_03`  | Jamie Park    | Autism Spectrum Disorder, 19     | Minimally verbal, precise, literal    |

Each fixture folder has a profile JSON (with per-user `cue_calibration`),
25 memory documents across 5 semantic buckets (family / medical /
daily_routine / preferences / social), and 20 labelled evaluation
queries.

## Validated (from Milestone 2 baseline)

These already work and stay in the system; they are *not* re-implemented:

- ✓ 3-class intent decomposition (personal / contextual / open-domain) — *will be re-implemented as LLM router; semantics stay*.
- ✓ 5-bucket personal memory store (family, medical, daily_routine, preferences, social) — *retrieval backend changes from TF-IDF to dense embeddings; bucket structure stays*.
- ✓ Trajectory-aware bucket priors (πb ∈ [0.5, 2.0], +0.1 on accept / −0.05 on reject) — *carried forward as-is; this was already a Phase 3 BONUS feature shipped early*.
- ✓ Per-user cue calibration profile (`cue_calibration` field in profile JSON) — *consumed by live MediaPipe in Phase 3; profile schema unchanged*.
- ✓ Prompt composer that separates system identity from user evidence — *layout unchanged; new fields added for multimodal constraint stacking*.
- ✓ Groq llama-3.1-8b-instant generation (T=0.4, max 120 tok) — *kept as primary; latency-fallback adds a tier-2 model on top*.
- ✓ Synthetic dataset: 75 memory docs, 60 eval queries, 3 profiles — *retained as eval fixtures only; product surface itself moved to a generic folder-picker post-pivot 2026-05-02*.

## Active (Phase 3 — to ship)

**Five committed Phase 3 upgrades** (each fixes a specific Milestone 2 weakness):

- [ ] **U1**: Replace TF-IDF intent router with **zero-shot LLM router (CoT prompted)** — fix 27% open-domain misroute.
- [ ] **U2**: Replace 5 bucket TF-IDF indices with **dense embeddings (`all-MiniLM-L6-v2`) in ChromaDB** — fix 28.9% P@3. Ablation row vs `bge-small-en-v1.5`.
- [ ] **U3**: Add **cross-encoder reranker (`cross-encoder/ms-marco-MiniLM-L-6-v2`)** after dense retrieval — fix cross-bucket hallucination.
- [ ] **U4**: Replace simulated cue logs with **live MediaPipe pipeline** (hand landmarks + face mesh + iris) running on webcam in the Streamlit app.
- [ ] **U5**: Replace entity-overlap faithfulness proxy with **NLI cross-encoder entailment scoring** — fix sarcasm-paraphrase penalty.

**Four selected BONUS features** (course spec, green BONUS items):

- [ ] **B1**: **Latency-optimised tier-2 fallback** — if Groq generation exceeds 5 s, route to a faster local lightweight model (e.g. `llama-3.2-3b` via Groq, or a local quantised model) so end-to-end stays under the 6 s ceiling.
- [ ] **B2**: **Candidate-selection feedback loop** — on the user's pick of a candidate response, immediately update bucket priors *and* push the chosen response embedding back into the lookup index for that session.
- [ ] **B3**: **Gaze-based retrieval activation** — MediaPipe iris tracking detects sustained gaze (>1.5 s) on a UI region tagged to a bucket; treats it as a hard bucket-prior boost (πb ← 2.0).
- [ ] **B4**: **Conflict resolution between vocalisation and air-signing** — capture short audio clips alongside cue events; if voice and gesture disagree (e.g. headshake + "yes" utterance), surface a clarification candidate before committing the response.

**Deliverable artifacts**:

- [ ] **D1**: `app.py` — Streamlit web app; live webcam tile, partner-input box, candidate response panel, accept/reject feedback, retrieved-evidence inspector, latency badges.
- [ ] **D2**: `eval/` runner that computes intent acc, P@3, bucket hit rate, **NLI faithfulness**, P95 latency, multimodal alignment per persona, plus ablation rows (TF-IDF→dense, no-rerank→rerank, MiniLM→bge).
- [ ] **D3**: ACL-format final paper, ≤5 pages, with graphs (improvement deltas vs baseline, ablations, latency histograms, sample transcripts).
- [ ] **D4**: Demo video (May 3 submission).
- [ ] **D5**: Slide deck (.pptx) for in-class demo May 6.

## Out of Scope

- ❌ **`Multimodal AAC Implementation/` folder** — flawed, explicitly ignored.
- ❌ **Fine-tuning any model**. The whole pitch is training-free.
- ❌ **Real AAC user studies / IRB**. Synthetic personas only.
- ❌ **Mobile/native client**. Streamlit web app only.
- ❌ **Speech-to-text / TTS**. Out for MVP — *unless* B4 forces a minimal whisper-tiny audio capture, in which case it's local-only and unrendered.
- ❌ **Persistent multi-session memory** beyond the 5-bucket store. Bucket priors reset between sessions; no long-term user-history learning.
- ❌ **Auth, multi-tenant, rate-limiting**. Single-user demo session.
- ❌ **Cloud deployment**. Runs locally; demo on instructor's classroom or presenter's laptop.
- ❌ **Beating SOTA on any single metric**. The story is the *agentic architecture and multimodal fusion*, not raw numbers.

## Architecture Snapshot

```
┌──────────────────────────────────────────────────────────────────────────────┐
│  Streamlit UI                                                                │
│   ├── webcam frame stream (st.camera_input loop)                             │
│   ├── partner utterance text box                                             │
│   ├── candidate response panel (3 candidates from re-ranking)                │
│   └── retrieved-evidence inspector + latency badges                          │
└──────────────────────────────────────────────────────────────────────────────┘
       │                                   │
       ▼                                   ▼
┌──────────────────────┐           ┌──────────────────────────────────────────┐
│  MediaPipe pipeline  │           │  Agentic pipeline                        │
│  (cue resolver U4)   │           │   1. LLM intent router (U1)              │
│   • hands → gestures │  cue      │   2. Dense retrieval ChromaDB (U2)       │
│   • face → affect    │  events   │   3. Cross-encoder rerank (U3)           │
│   • iris → gaze (B3) │  ────────►│   4. Bucket priors + feedback (B2)       │
└──────────────────────┘           │   5. Prompt composer + Groq llama-3.1    │
                                   │      (with B1 latency fallback)          │
                                   │   6. NLI faithfulness gate (U5)          │
                                   │   7. Conflict resolver (B4)              │
                                   └──────────────────────────────────────────┘
```

## Repository Layout (target)

```
Final-Implementation/
├── app.py                          # Streamlit entry point
├── pipeline/
│   ├── __init__.py
│   ├── intent_router.py            # U1: LLM zero-shot CoT router
│   ├── retrieval.py                # U2: ChromaDB dense retrieval
│   ├── reranker.py                 # U3: cross-encoder rerank
│   ├── bucket_priors.py            # B2: feedback-loop priors
│   ├── prompt_composer.py
│   ├── llm_client.py               # Groq + B1 fallback tier
│   ├── faithfulness.py             # U5: NLI entailment scorer
│   └── conflict_resolver.py        # B4
├── perception/
│   ├── mediapipe_pipeline.py       # U4: hands + face + iris
│   ├── gesture_classifier.py
│   ├── affect_classifier.py
│   └── gaze_trigger.py             # B3
├── data/                           # mirrored from Milestone2/data/
│   ├── all_memories.json
│   ├── eval_queries.json
│   └── profile_aac_user_0{1,2,3}.json
├── eval/
│   ├── run_eval.py                 # produces results JSON + plots
│   ├── metrics.py
│   └── ablations.py
├── outputs/
│   ├── phase3_results.json
│   └── plots/
├── tests/
│   └── test_pipeline_smoke.py
├── requirements.txt
└── README.md
```

## Key Decisions

| Decision                                       | Rationale                                                                                   | Outcome   |
|------------------------------------------------|---------------------------------------------------------------------------------------------|-----------|
| Streamlit (not FastAPI/Flask + custom JS)      | Single-file, fastest path to a real "live demo" given 1-day build budget.                   | — Pending |
| MediaPipe runs in Python backend               | Single language end-to-end, easier to debug, works without browser cooperation.             | — Pending |
| Keep Milestone 2 dataset as-is                 | Re-using 75 memory docs / 60 eval queries / 3 profiles preserves baseline-vs-Phase 3 deltas in the paper. | — Pending |
| Groq llama-3.1-8b-instant remains primary LLM  | Continuity with baseline numbers; B1 fallback adds a faster tier under latency pressure.    | — Pending |
| All four selected bonuses in scope             | User explicitly chose latency fallback, candidate-selection feedback, gaze, and conflict.   | — Pending |
| ChromaDB over FAISS                            | Spec calls out ChromaDB; persisted collections are easier to ship in the demo zip.          | — Pending |
| Ignore old `Multimodal AAC Implementation/`    | User flagged it as flawed; not used as reference, not imported, not benchmarked.            | — Locked  |

## Risk Register (single-day build)

| Risk                                                              | Mitigation                                                                              |
|-------------------------------------------------------------------|-----------------------------------------------------------------------------------------|
| MediaPipe + Streamlit webcam loop drops frames or hangs            | Start with `st.camera_input` snapshot mode; only escalate to streaming if time allows. Always keep simulated-cue fallback path live (U4 dual-mode).|
| ChromaDB embedding ingest takes longer than expected               | 75 docs only; ingest pre-computed at startup, persisted to `./chroma_db/`. Cache warmed before demo.|
| Groq API latency spikes during demo                               | B1 latency-fallback is exactly the mitigation. Cache last-known-good answers per query in eval set.|
| Cross-encoder rerank exceeds latency budget                        | Top-K=5 candidates only into reranker; rerank step capped at <500 ms.                  |
| NLI entailment model load time blows out cold-start                | Lazy-load on first eval call, not at app boot. Pin a small model: `cross-encoder/nli-deberta-v3-small`.|
| Iris-gaze trigger is flaky in classroom lighting                   | B3 has a manual "force bucket" debug switch in the UI for the live demo.                |
| Audio capture for B4 conflict resolution requires platform mic perms | Make B4 the lowest-priority bonus; ship a "structured audio-cue stub" if perms fail.   |
| Paper writing slips because code work eats May 4–5                 | Outline the paper early (Phase 6); reuse Milestone 2 prose as scaffolding for unchanged sections. |
| Demo laptop missing webcam / Python deps                           | Demo on presenter's own laptop with frozen `requirements.txt` + `chroma_db/` zipped. Dry-run May 5.|

## Evolution

This document evolves at phase transitions and milestone boundaries.

**After each phase transition** (via `/gsd-transition`):
1. Requirements invalidated? → Move to Out of Scope with reason
2. Requirements validated? → Move to Validated with phase reference
3. New requirements emerged? → Add to Active
4. Decisions to log? → Add to Key Decisions
5. "What This Is" still accurate? → Update if drifted

**After each milestone** (via `/gsd-complete-milestone`):
1. Full review of all sections
2. Core Value check — still the right priority?
3. Audit Out of Scope — reasons still valid?
4. Update Context with current state

---
*Last updated: 2026-05-01 after initialization*
