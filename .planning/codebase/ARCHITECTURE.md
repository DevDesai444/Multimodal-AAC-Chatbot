# Architecture
<!-- last_mapped_commit: 2026-04-30 -->

**Analysis Date:** 2026-04-30

## System Overview

```
┌──────────────────────────────────────────────────────────────────┐
│                     Browser / Gradio UI                          │
│   HTML+JS shell inside gr.HTML  ·  Hidden gr.Textbox message bus │
│   `Multimodal AAC Implementation/app.py` (UI render + bridges)   │
└──────────┬───────────────────────────────────┬───────────────────┘
           │ JSON over Gradio bridge            │ JSON over Gradio bridge
           ▼                                    ▼
┌──────────────────────────────┐   ┌──────────────────────────────┐
│    generate_response()       │   │  upload_handler()            │
│    accept_reject_handler()   │   │  add_persona_handler()       │
│    persona_switch_handler()  │   │  cam_switch_handler()        │
│    startup_status_handler()  │   │  summarize_batch()           │
│  `app.py` (bridge handlers)  │   │  `app.py` (bridge handlers)  │
└──────────┬───────────────────┘   └──────────┬───────────────────┘
           │                                   │
           ▼                                   ▼
┌──────────────────────────────────────────────────────────────────┐
│                       pipeline/ package                          │
│                                                                  │
│  intent_router.py  →  retriever.py  →  generator.py             │
│  gesture_detector.py               →  nli_scorer.py             │
│  ingestion.py                      →  summarizer.py             │
│  session_state.py                                                │
└──────────┬──────────────────────────────┬────────────────────────┘
           │                              │
           ▼                              ▼
┌─────────────────────┐       ┌──────────────────────────────────┐
│   ChromaDB          │       │   External LLM APIs              │
│   `chroma_db/`      │       │   Groq (llama-3.1-8b-instant)    │
│   PersistentClient  │       │   Anthropic (claude-sonnet-4-6)  │
│   5 buckets/persona │       └──────────────────────────────────┘
└─────────────────────┘
           ▲
           │
┌─────────────────────┐
│  personas/ JSONs    │
│  `personas/*.json`  │
│  (memory corpus +   │
│   cue calibration)  │
└─────────────────────┘
```

## Component Responsibilities

| Component | Responsibility | File |
|-----------|----------------|------|
| app.py (UI layer) | Gradio entry point, HTML/JS UI shell, JS↔Python bridge handlers, server-global singletons | `Multimodal AAC Implementation/app.py` |
| intent_router | Two-stage query classification: keyword pre-filter then Groq LLM → PERSONAL / CONTEXTUAL / OPEN_DOMAIN | `Multimodal AAC Implementation/pipeline/intent_router.py` |
| retriever | Dense bi-encoder embedding, ChromaDB lookup per bucket, cross-encoder reranking, session-prior weighting | `Multimodal AAC Implementation/pipeline/retriever.py` |
| generator | Full 8-step orchestration: load persona → resolve cue → classify intent → route retrieval → compose prompt → Groq generate → NLI score → update session | `Multimodal AAC Implementation/pipeline/generator.py` |
| nli_scorer | NLI-based faithfulness scoring of generated responses against retrieved evidence using DeBERTa cross-encoder | `Multimodal AAC Implementation/pipeline/nli_scorer.py` |
| ingestion | Multi-format document parsing (PDF/TXT/DOCX/JSON/CSV) → 300-token chunks → Groq bucket classification → Groq profile extraction → persona JSON | `Multimodal AAC Implementation/pipeline/ingestion.py` |
| gesture_detector | MediaPipe Hands + FaceMesh in background thread; exposes thread-safe `get_current_cue()` returning gesture name | `Multimodal AAC Implementation/pipeline/gesture_detector.py` |
| session_state | Per-tab mutable state: bucket prior weights (biased by accept/reject), rolling 8-turn conversation history, active persona key | `Multimodal AAC Implementation/pipeline/session_state.py` |
| summarizer | Calls Anthropic claude-sonnet-4-6 to condense evidence text for UI display cards; falls back to word truncation | `Multimodal AAC Implementation/pipeline/summarizer.py` |
| evaluate.py | Offline evaluation suite: intent accuracy, retrieval P@3, bucket hit rate, faithfulness, P95 latency, ablation table | `Multimodal AAC Implementation/eval/evaluate.py` |
| Milestone2 notebook | Baseline TF-IDF retrieval experiment and data preparation | `Milestone2/AAC_Milestone2_Baseline.ipynb` |

## Pattern Overview

**Overall:** Retrieval-Augmented Generation (RAG) pipeline with multimodal input (gesture + text), persona-grounded response generation, and adaptive session priors.

**Key Characteristics:**
- Intent routing gates whether ChromaDB retrieval, conversation history, or direct LLM generation is used for each query
- One ChromaDB collection per `{persona_key}_{bucket}` (5 buckets × N personas); bi-encoder embeds at index time, cross-encoder reranks at query time
- All heavy ML models (`SentenceTransformer`, `CrossEncoder`, `Groq` client) loaded once via `functools.lru_cache(maxsize=1)` — never reloaded
- The Gradio UI communicates with Python exclusively through hidden `gr.Textbox` bridge pairs; the visible UI is a pure HTML/JS shell rendered inside `gr.HTML`
- `SessionState` is one instance per Gradio browser tab via `gr.State`; gesture detector and ChromaDB client are server-global singletons

## Layers

### UI / Entry Layer
- **Purpose:** Render the Gradio app, serve the HTML/JS frontend, register all JS↔Python bridge functions
- **Location:** `Multimodal AAC Implementation/app.py`
- **Contains:** Bridge handler functions, persona loading, server-global singleton initialization, startup background thread, Gradio `gr.Blocks` layout
- **Depends on:** All `pipeline/` modules

### Pipeline Package
- **Purpose:** All NLP and ML logic — intent classification, retrieval, generation, scoring, ingestion, gesture detection
- **Location:** `Multimodal AAC Implementation/pipeline/`
- **Contains:** `intent_router.py`, `retriever.py`, `generator.py`, `nli_scorer.py`, `ingestion.py`, `gesture_detector.py`, `session_state.py`, `summarizer.py`
- **Depends on:** ChromaDB, Groq API, Anthropic API, sentence-transformers, mediapipe, opencv

### Data / Persona Layer
- **Purpose:** Persistent persona profiles and memory corpora
- **Location:** `Multimodal AAC Implementation/personas/*.json`
- **Contains:** Name, age, condition, communication_style, cue_calibration mapping, memory_corpus chunks (bucketed), evaluation_queries

### Vector Store
- **Purpose:** Persisted dense embeddings for all persona memory chunks
- **Location:** `Multimodal AAC Implementation/chroma_db/`
- **Contains:** One ChromaDB collection per `{persona_key}_{bucket}` (cosine similarity, HNSW index)

### Evaluation Layer
- **Purpose:** Offline benchmark suite for pipeline components
- **Location:** `Multimodal AAC Implementation/eval/evaluate.py`
- **Contains:** Intent accuracy, retrieval P@3, bucket hit rate, faithfulness, P95 latency; ablation table

## Data Flow

### Primary Request Path (PERSONAL intent)

1. User types query → JS encodes JSON payload → writes to hidden `#gen-input` textbox
2. Gradio detects change → calls `generate_response(payload_json, session)` bridge (`app.py`)
3. Bridge calls `pipeline/generator.py:generate_response()`
4. `generator.py` loads `personas/{key}.json` → resolves cue constraint from `cue_calibration`
5. Calls `intent_router.classify_intent(query, condition)`:
   - Stage 1: keyword pre-filter for CONTEXTUAL phrases
   - Stage 2: Groq `llama-3.1-8b-instant` zero-shot JSON classification
6. (PERSONAL path) Calls `retriever.retrieve(query, persona_name, session_priors)`:
   - Bi-encoder embeds query → parallel ChromaDB queries across 5 bucket collections
   - Session prior weights multiply into scores
   - Cross-encoder reranks top candidates → returns top-k with `cross_encoder_score`
7. Builds system + user prompt with evidence block and conversation history → Groq generates 1-3 sentence response
8. `nli_scorer.score_faithfulness(response, evidence_texts)` → DeBERTa entailment score
9. `session_state.add_turn()` × 2 (partner + user turns)
10. Result JSON → `#gen-output` textbox → JS renders response bubble

### Document Ingestion Path

1. User uploads file → JS base64-encodes → JSON payload to `#up-input` bridge
2. `upload_handler()` decodes to temp files → calls `ingestion.ingest_documents()`
3. `ingestion.py`: extracts text → tiktoken chunking (300 tokens, 50 overlap) → Groq batch classifies into 5 buckets → Groq extracts persona profile → writes `personas/{key}.json`
4. `app.py` calls `retriever.clear_and_reindex_persona(key)` → deletes old ChromaDB collections → re-embeds all chunks

### Gesture Cue Path

1. `GestureDetector` runs MediaPipe Hands + FaceMesh in a background daemon thread
2. Detected gesture name stored in thread-safe deque
3. On each generation call, `app.py` calls `_gesture_detector.get_current_cue()` → passes `cue_event` to pipeline
4. `generator.py:_resolve_cue()` maps `cue_event` → constraint string via `persona["cue_calibration"]` → appended to system prompt

### State Management

`SessionState` (one per Gradio tab via `gr.State`) holds:
- `bucket_priors` — float weights updated by accept/reject (accept: +0.10, adjacent: +0.02; reject: -0.05; clamped [0.5, 2.0])
- `conversation_history` — rolling 8-turn list
- `active_persona` — string key

## Key Abstractions

**Persona JSON** — Unified data structure: profile metadata, `memory_corpus` (chunked, bucketed), `cue_calibration` map, `evaluation_queries`. Both legacy (`sample_evidence` flat list) and new (`memory_corpus`) formats supported via adapter logic in `retriever._get_chunks()`.

**Bucket System** — 5 semantic categories: `family`, `medical`, `daily_routine`, `preferences`, `social`. Collection names follow `{persona_key}_{bucket}` pattern throughout.

**Bridge Pattern** — All `app.py` handlers follow `(payload_json: str, session: SessionState) -> tuple[str, SessionState]`. JS writes JSON to hidden `gr.Textbox` → Gradio fires Python handler → handler returns JSON → JS reads and updates DOM.

## Entry Points

| Entry Point | Command | Responsibilities |
|-------------|---------|-----------------|
| Gradio App | `python app.py` (from `Multimodal AAC Implementation/`) | Loads `.env`, loads personas, starts daemon threads, serves UI |
| Evaluation CLI | `python eval/evaluate.py --persona alex_carter` | Runs 5 metrics + ablation, writes `eval/results_phase3.json` |
| Milestone 2 Notebook | Jupyter execution | TF-IDF baseline experiments |

## Architectural Constraints

- **Threading:** `GestureDetector` and `_startup_index()` run as daemon threads. All pipeline calls are synchronous in the Gradio worker thread. `_startup_lock` / `threading.Event` guard startup state.
- **Global state:** `_gesture_detector` and `_CHROMA` (ChromaDB `PersistentClient`) are module-level singletons. ML models cached via `functools.lru_cache(maxsize=1)`.
- **API key dependency:** App starts without `GROQ_API_KEY` but all generation/classification calls raise `EnvironmentError`. `ANTHROPIC_API_KEY` is optional (summarizer falls back to truncation).
- **Working directory dependency:** `add_persona_handler()` uses `Path("personas")` (relative), not `_APP_DIR / "personas"`. Must be launched from `Multimodal AAC Implementation/`.

## Error Handling Strategy

Defensive catch-all at bridge layer; graceful degradation in ML components:
- All `app.py` bridge handlers: `try/except Exception` → structured JSON error dict
- `gesture_detector.py`: entire capture loop wrapped; any error → `"neutral"` cue
- `intent_router.py`: `_fallback()` on any Groq API error → PERSONAL intent, 0.5 confidence
- `summarizer.py`: falls back to first-16-word truncation on Anthropic API failure
- Optional imports (`cv2`, `mediapipe`): `try/except ImportError` so app loads without vision deps

---
*Architecture analysis: 2026-04-30*
