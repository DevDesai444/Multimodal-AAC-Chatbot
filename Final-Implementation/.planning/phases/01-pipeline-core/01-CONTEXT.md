# Phase 1: Pipeline Core — Context

**Gathered:** 2026-05-01
**Status:** Ready for planning
**Source:** Synthesized from ROADMAP §Phase 1 + PROJECT.md decisions + Milestone 2 baseline report

<domain>
## Phase Boundary

**Goal:** A function `respond(persona_id, partner_utterance, cue_event)` returns
a 3-candidate response list with retrieved evidence and metrics, end-to-end on
all 3 personas, using dense ChromaDB retrieval + cross-encoder rerank +
LLM intent router + Groq llama-3.1 generation.

**Headless only.** No Streamlit UI in this phase. No live MediaPipe. Cue events
are passed in as plain string labels (`"thumbs_up"`, `"smile"`, `"neutral"`, …)
exactly like the Milestone 2 simulated cue logs. The UI + MediaPipe live mode
are Phase 2's job.

**End state**: `pytest tests/test_pipeline_smoke.py -q` passes for ≥ 3 queries
per persona; `python -c "from pipeline import respond; print(respond('aac_user_01', 'What time is your therapy?', 'thumbs_up'))"` returns the
expected structured dict.

**Phase requirements (16):**
`MEM-01, MEM-02, MEM-03, MEM-04, MEM-05, MEM-06,
RAG-01, RAG-02, RAG-03,
INT-01, INT-02, INT-03, INT-04,
GEN-01, GEN-02, GEN-03, GEN-04`

</domain>

<decisions>
## Implementation Decisions

### Repository scaffold
- All Phase 1 code lives under `Final-Implementation/`. Do **not** read from or
  reference `../Multimodal AAC Implementation/` — flagged flawed by owner.
- Python package layout under `Final-Implementation/pipeline/`.
- `data/` is mirrored from `Final-Implementation/Milestone2/data/` (75 memory
  docs, 60 eval queries, 3 profiles). Use `cp -r Milestone2/data/ data/`.
- Secrets read from `.env` (not committed). `.env.example` documents
  `GROQ_API_KEY=`.
- `requirements.txt` pins ranges, not exact pins (lockfile generated later in P5).

### Retrieval (MEM, RAG)
- **Vector store**: ChromaDB with `PersistentClient` rooted at
  `./chroma_db/<persona_id>/`. Five collections per persona, named exactly
  `family`, `medical`, `daily_routine`, `preferences`, `social`.
- **Embedder**: `sentence-transformers/all-MiniLM-L6-v2` is the default
  (passed to Chroma via `embedding_functions.SentenceTransformerEmbeddingFunction`).
- **Ingestion** is idempotent: if a collection already has the expected doc
  count, skip. Otherwise wipe and re-ingest.
- **Bucket hinting** carries forward from Milestone 2 (keyword → bucket
  pre-filter). Maintain the same keyword lists. When no hint matches, search
  all 5 buckets in parallel and merge top-K candidates by score.
- **Top-K = 5** candidates feed the reranker. Configurable in `pipeline/config.py`.
- **Reranker**: `cross-encoder/ms-marco-MiniLM-L-6-v2` rescore (query, doc)
  pairs jointly. Returns top-3.
- **Rerank latency budget**: ≤ 500 ms for K=5 on a CPU laptop. Lazy-load the
  cross-encoder on first call to keep test startup fast.
- **No-evidence floor**: if reranked top-1 score < `EVIDENCE_FLOOR` (default
  0.15), emit a `no_evidence` flag in the result so downstream prompt
  acknowledges absence rather than inventing facts.
- **Bucket priors**: in-memory dict `priors[persona_id][bucket]` initialised
  to 1.0; clamp to `[0.5, 2.0]`. `+0.1` on accept, `-0.05` on reject. During
  multi-bucket merge, scale each candidate's score by `priors[persona][bucket]`.
- **Embedding ablation**: `EMBEDDER` name lives in `pipeline/config.py`; flipping
  to `"BAAI/bge-small-en-v1.5"` and re-running the ingest module produces a
  parallel `chroma_db_bge/` tree. Both must work without code changes.

### Intent routing (INT)
- **Primary router**: zero-shot LLM classifier with chain-of-thought.
  Prompt with 3 few-shot examples per class. Output strict JSON
  `{"class": "personal|contextual|open-domain", "reason": "<short>"}`.
- **LLM model**: same Groq `llama-3.1-8b-instant` used for generation, but
  separate API call. Temperature 0.0 for determinism.
- **Fallback**: on JSON parse failure, network timeout (default 5 s), or
  malformed `class` value → fall back to the Milestone 2 TF-IDF anchor
  classifier. Lift the M2 anchor lists verbatim. Log fallback events.
- **Open-domain bypass**: when class is `open-domain`, do NOT touch the
  retrieval module. Compose a "no personal evidence" prompt and route
  directly to generation, with `evidence=[]` in the result dict.
- **Contextual handling**: same as Milestone 2 — feed last 4 turns of
  conversation buffer as the "evidence" slot in the prompt.

### Generation (GEN)
- **Model**: Groq `llama-3.1-8b-instant`, primary call uses
  `temperature=0.4`, `max_tokens=120`. (Milestone 2 settings preserved.)
- **3 candidates**: same prompt, sampled at `temperature=0.7` for
  candidates 2 and 3 to give the user real choice. Top-1 is the
  default-accepted candidate (so calling code that only consumes the first
  result behaves like Milestone 2).
- **Prompt layout** (exact Milestone 2 form, with the `cue_constraint` slot):
  ```
  SYSTEM: You are an AAC assistant for {name}, {age}, {condition}.
  Style: {communication_style}.
  Speak as {name} in first person.
  {cue_constraint}

  USER:
  ## Retrieved evidence:
  1. {doc_1}
  2. {doc_2}
  3. {doc_3}
  ## Conversation context:
  [last 4 turns]
  ## Partner says: {query}
  Respond as {name}.
  ```
- **Logging**: every generation call records `latency_ms`, `prompt_tokens`,
  `completion_tokens`, `model`, `fallback_used` (always `false` in P1 — the
  latency-fallback bonus is BON-01 in Phase 3, not here). Append to
  `outputs/run.log`.

### Top-level orchestrator
- `pipeline/orchestrator.py::respond(persona_id, query, cue_event,
  conversation_history=None)` is the single entry point.
- Returns a structured dict (typed via `pipeline/types.py` or a TypedDict):
  ```python
  {
    "candidates": [str, str, str],
    "intent_class": "personal" | "contextual" | "open-domain",
    "intent_confidence": float,
    "intent_fallback_used": bool,
    "evidence": [{"bucket": str, "text": str, "score": float}, ...],
    "cue_constraint": str,
    "no_evidence": bool,
    "latency_ms": {"router": int, "retrieve": int, "rerank": int, "generate": int, "total": int},
    "tokens": {"prompt": int, "completion": int}
  }
  ```
- The cue→constraint resolution lives in `pipeline/cue_resolver.py` (a thin
  helper that reads the active persona profile's `cue_calibration`). The
  *live* MediaPipe pipeline is out of scope for Phase 1; `cue_event` is just
  a string label here.

### Smoke test
- `tests/test_pipeline_smoke.py` runs 3 queries per persona (1 personal, 1
  contextual, 1 open-domain). Asserts:
  - Result dict has all expected keys.
  - For personal queries: `evidence[0]["bucket"]` is the gold-labelled
    bucket on ≥ 8/10 across the 30 personal queries (allow 2 misses).
  - For open-domain queries: `evidence == []` AND `intent_class == "open-domain"`.
  - For contextual queries: `intent_class == "contextual"`.
- Uses `pytest`. Network-dependent (Groq is real). Mark slow with
  `pytest.mark.slow`; default `pytest -q` runs them.
- A `--smoke-offline` mode bypasses LLM calls and just exercises retrieval +
  rerank + prompt composition (covers MEM/RAG even when GROQ_API_KEY is missing).

### Carried-forward assumptions from Milestone 2
- The 3 personas, profile schemas, memory bucket structure, evaluation query
  set, and conversation seed are reused as-is. No regeneration in P1.
- Conversation history is the last 4 turns (Milestone 2 setting).
- No multi-session persistence beyond the bucket priors (which reset on
  process restart).

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Project planning artifacts
- `.planning/PROJECT.md` — full project context, hard rules, Out-of-Scope list.
- `.planning/REQUIREMENTS.md` — REQ-IDs (especially MEM/RAG/INT/GEN families) with acceptance criteria.
- `.planning/ROADMAP.md` — Phase 1 plan stub with file-level breakdown and build order.
- `.planning/STATE.md` — current project state.
- `CLAUDE.md` (project root) — hard rules: no fine-tuning, no reuse of old folder, latency budget.

### Baseline reference (validated source-of-truth for Phase 1's logic shape)
- `Milestone2/milestone2_devchira_v1.pdf` — the baseline paper. Sections 3
  (Solution Architecture) and 4 (Experiments and Results) describe each
  pipeline stage and the prompt layout that Phase 1 must preserve.
- `Milestone2/AAC_Milestone2_Baseline.ipynb` — the working notebook.
  Anchor lists for the TF-IDF fallback router, bucket-hinting keyword
  table, prompt-composer string, and bucket-prior update rules can be
  lifted verbatim from this notebook.
- `Milestone2/data/all_memories.json` — 75-doc memory corpus to ingest.
- `Milestone2/data/eval_queries.json` — 60 labelled queries for the smoke test.
- `Milestone2/data/profile_aac_user_0{1,2,3}.json` — persona profiles
  containing `cue_calibration`.
- `Milestone2/outputs/baseline_results.json` — baseline metric numbers (the
  "before" anchor for paper deltas).

### External docs (consult during planning, not at runtime)
- ChromaDB persistent client: https://docs.trychroma.com/usage-guide#initiating-a-persistent-chroma-client
- sentence-transformers cross-encoders: https://www.sbert.net/examples/applications/cross-encoder/README.html
- Groq Python SDK: https://github.com/groq/groq-python (chat.completions endpoint).

</canonical_refs>

<specifics>
## Specific Ideas

### File breakdown (target shape — planner may split tasks differently but should preserve this surface)

```
Final-Implementation/
├── requirements.txt
├── .env.example
├── pipeline/
│   ├── __init__.py             # exports respond
│   ├── config.py               # K, RERANK_TOP, EMBEDDER, EVIDENCE_FLOOR, model names
│   ├── data_loader.py          # load profiles + memories + eval queries
│   ├── retrieval.py            # ChromaDB ingest, search; --ingest CLI
│   ├── reranker.py             # CrossEncoder lazy-loaded
│   ├── bucket_priors.py        # priors dict + accept/reject helpers
│   ├── intent_router.py        # LLM CoT primary + TF-IDF anchor fallback
│   ├── prompt_composer.py      # exact M2 string layout
│   ├── cue_resolver.py         # cue → constraint string from persona profile
│   ├── llm_client.py           # Groq wrapper; latency + token logging
│   └── orchestrator.py         # respond()
├── data/                       # mirrored from Milestone2/data/
└── tests/
    └── test_pipeline_smoke.py
```

### Build order (recommendation, not mandate)
1. Scaffold + deps + data copy (REQ touchpoint: project setup)
2. ChromaDB ingest (MEM-01..MEM-05)
3. Cross-encoder reranker (RAG-01..RAG-03)
4. Bucket priors (MEM-06)
5. LLM intent router with TF-IDF fallback (INT-01..INT-04)
6. Prompt composer + cue resolver (GEN-01)
7. LLM client + 3-candidate sampling (GEN-02..GEN-04)
8. Orchestrator wiring everything (none — integration)
9. Smoke test (validates all 16 reqs)

Steps 2, 3, 5 can be parallelised by the executor (independent files).

### Concrete values the planner should embed in tasks (not "consult M2")

These are non-negotiable values lifted directly from the Milestone 2 paper.
The planner should put them into task `<action>` text verbatim, so the
executor doesn't need to chase them down.

| Concept                          | Concrete value                                                       |
|----------------------------------|----------------------------------------------------------------------|
| TF-IDF fallback temperature τ    | 0.125                                                                |
| Bucket prior init / clamp / step | init 1.0, clamp [0.5, 2.0], +0.1 / -0.05                              |
| Top-K retrieve                   | K = 5                                                                 |
| Top-N rerank                     | N = 3                                                                 |
| Generation temperature           | T=0.4 for candidate-1, T=0.7 for candidates 2 and 3                   |
| Max tokens                       | 120                                                                   |
| Conversation window              | last 4 turns                                                          |
| LLM model                        | `llama-3.1-8b-instant` (Groq)                                         |
| Embedder default                 | `sentence-transformers/all-MiniLM-L6-v2`                              |
| Embedder ablation                | `BAAI/bge-small-en-v1.5`                                              |
| Reranker                         | `cross-encoder/ms-marco-MiniLM-L-6-v2`                                |
| Five bucket names (exact spelling) | `family`, `medical`, `daily_routine`, `preferences`, `social`        |
| Persona IDs                      | `aac_user_01`, `aac_user_02`, `aac_user_03`                           |
| Cue labels (Phase 1 stub set)    | `thumbs_up`, `head_nod_neg`, `smile`, `head_shake`, `neutral`         |

</specifics>

<deferred>
## Deferred Ideas (not in Phase 1)

- **Streamlit UI** — Phase 2 (UI-01..08).
- **Live MediaPipe pipeline** (hands + face mesh + iris) — Phase 2 (CUE-01..06).
- **Latency-fallback tier-2 model (BON-01)** — Phase 3.
- **Candidate-selection feedback boosting (BON-02)** — Phase 3 (the
  `bucket_priors` API designed in P1 must be extension-friendly so P3 can
  bolt on session-preferred-response embedding without refactoring).
- **Gaze-based retrieval activation (BON-03)** — Phase 3.
- **Voice/gesture conflict resolution (BON-04)** — Phase 3.
- **NLI-based faithfulness scorer** — Phase 4 (EVAL-01..02).
- **Eval suite + ablations + plots** — Phase 4 (EVAL-03..05).
- **Paper / video / slides / submission zip** — Phase 5 (DOC-01..05).

</deferred>

---

*Phase: 01-pipeline-core*
*Context gathered: 2026-05-01 via /gsd-plan-phase synthesis (no /gsd-discuss-phase run; design fully captured in PROJECT.md + ROADMAP §Phase 1 + Milestone 2 report).*
