# Architecture
_Last updated: 2026-04-30_

## System Overview

```text
┌─────────────────────────────────────────────────────────────────────┐
│                        Browser / Gradio UI                          │
│   gr.HTML (pure HTML+JS shell) + hidden gr.Textbox bridge pairs     │
│   Multimodal AAC Implementation/app.py  (entry point, port 7860)    │
└──────┬──────────────────────────┬──────────────────────────┬────────┘
       │ JSON over textbox bridge │                          │
       ▼                          ▼                          ▼
┌─────────────────┐   ┌──────────────────────┐   ┌──────────────────┐
│ Gesture Input   │   │  Generation Pipeline │   │ Ingestion/Index  │
│ pipeline/       │   │  pipeline/           │   │ pipeline/        │
│ gesture_        │   │  generator.py        │   │ ingestion.py     │
│ detector.py     │   │  (orchestrator)      │   │ retriever.py     │
│ (bg thread,     │   └──┬────────┬──────────┘   └──────────────────┘
│  webcam,        │      │        │
│  MediaPipe)     │      ▼        ▼
└─────────────────┘  ┌──────┐  ┌──────────────────────────────────┐
                     │Intent│  │     Retrieval Stack               │
                     │Router│  │  retriever.py                    │
                     │      │  │  ┌────────────┐ ┌─────────────┐  │
                     └──┬───┘  │  │ Bi-encoder │ │Cross-encoder│  │
                        │      │  │MiniLM-L6-v2│ │ms-marco-L6  │  │
                        │      │  └────────────┘ └─────────────┘  │
                        │      │  ChromaDB (./chroma_db)           │
                        │      │  1 collection per persona×bucket  │
                        │      └──────────────────────────────────┘
                        │
                        ▼
                   ┌──────────────────────────────────────────────┐
                   │  Groq LLM  (llama-3.1-8b-instant)           │
                   │  RAG prompt: system + evidence + history     │
                   └──────────────────────────────────────────────┘
                        │
                        ▼
               ┌─────────────────────┐   ┌─────────────────────┐
               │  NLI Faithfulness   │   │  Evidence Summarizer │
               │  nli_scorer.py      │   │  summarizer.py       │
               │  (nli-deberta-v3)   │   │  (Anthropic API)     │
               └─────────────────────┘   └─────────────────────┘
                        │
                        ▼
               ┌─────────────────────┐
               │  Session State      │
               │  session_state.py   │
               │  (per-tab bucket    │
               │   priors + history) │
               └─────────────────────┘
```

## Component Responsibilities

| Component | Responsibility | File |
|-----------|----------------|------|
| App entry point | Gradio app, JS↔Python bridge wiring, startup indexing | `Multimodal AAC Implementation/app.py` |
| Generator | 8-step orchestration: persona load → cue → intent → retrieve → prompt → LLM → NLI → session update | `Multimodal AAC Implementation/pipeline/generator.py` |
| Intent Router | 2-stage classifier: keyword pre-filter then Groq LLM → PERSONAL/CONTEXTUAL/OPEN_DOMAIN | `Multimodal AAC Implementation/pipeline/intent_router.py` |
| Retriever | Dense bi-encoder + ChromaDB + cross-encoder reranking + TF-IDF baseline | `Multimodal AAC Implementation/pipeline/retriever.py` |
| Ingestion | Extract text (PDF/TXT/DOCX/JSON/CSV) → chunk (300 tok, 50 overlap) → bucket classify → profile extract → save persona JSON | `Multimodal AAC Implementation/pipeline/ingestion.py` |
| Gesture Detector | Background thread: webcam + MediaPipe Hands + FaceMesh → thumbs_up/down/smile/head_nod_neg/neutral | `Multimodal AAC Implementation/pipeline/gesture_detector.py` |
| NLI Scorer | Sentence-level faithfulness scoring using DeBERTa NLI cross-encoder | `Multimodal AAC Implementation/pipeline/nli_scorer.py` |
| Summarizer | Calls Anthropic API (claude-sonnet-4-6) to summarize evidence for UI display only | `Multimodal AAC Implementation/pipeline/summarizer.py` |
| Session State | Per-tab mutable state: 5-bucket prior weights + rolling 8-turn history | `Multimodal AAC Implementation/pipeline/session_state.py` |
| Evaluation suite | 5 metrics: intent accuracy, P@3, bucket hit rate, faithfulness, P95 latency; ablation table | `Multimodal AAC Implementation/eval/evaluate.py` |

## Pattern Overview

**Overall:** RAG (Retrieval-Augmented Generation) pipeline with multimodal gesture input, per-session adaptive Bayesian-style priors, and post-hoc faithfulness verification.

**Key Characteristics:**
- Persona-scoped memory: every persona's chunks stored in 5 separate ChromaDB collections (one per semantic bucket)
- Three-way intent routing determines whether to retrieve from memory, use conversation history, or go directly to LLM
- Session priors bias retrieval scores: user accept/reject feedback adjusts bucket weights ∈ [0.5, 2.0]
- Gesture cue from webcam constrains LLM system prompt (e.g. "thumbs_up" → "affirmative - positive tone")
- UI is a single-page HTML/JS application rendered inside `gr.HTML`; all Python calls go through hidden `gr.Textbox` pairs as a JSON message bus

## Layers

**UI Layer:**
- Purpose: Single-page chat interface with persona tabs, camera feed, evidence panel, bucket prior bars
- Location: inline in `Multimodal AAC Implementation/app.py` (`_HTML_TEMPLATE`, `_GRADIO_CSS`)
- Contains: HTML, CSS, vanilla JS (IIFE pattern, no framework)
- Depends on: Gradio bridge textboxes
- Used by: end users via browser

**Bridge Layer:**
- Purpose: JS → Python communication via hidden `gr.Textbox` change events
- Location: `Multimodal AAC Implementation/app.py` (bridge handler functions + Gradio wiring)
- Bridges: `gen-input/output`, `sum-input/output`, `ar-input/output`, `ps-input/output`, `up-input/output`, `ap-input/output`, `cs-input/output`, `ss-input/output`
- Pattern: JS writes JSON to input textbox → Gradio fires `.change()` → Python handler returns JSON to output textbox → JS polls output

**Pipeline Layer:**
- Purpose: All NLP/ML logic
- Location: `Multimodal AAC Implementation/pipeline/`
- Contains: 7 modules (generator, intent_router, retriever, ingestion, gesture_detector, nli_scorer, summarizer, session_state)
- Depends on: Groq API, Anthropic API, ChromaDB, sentence-transformers, MediaPipe, OpenCV

**Data Layer:**
- Purpose: Persona profiles and vector store
- Location: `Multimodal AAC Implementation/personas/` (JSON), `Multimodal AAC Implementation/chroma_db/` (persisted ChromaDB)
- Persona JSON schema: `name`, `age`, `condition`, `communication_style`, `cue_calibration`, `memory_corpus` (list of bucketed chunks), `evaluation_queries`

## Data Flow

### Primary Request Path (PERSONAL intent)

1. User types in chat input → JS `sendMessage()` calls `callGenerate()` (`app.py` line ~942)
2. JS serializes `{query, persona_name, active_cue, _ts}` → writes to `#gen-input` textbox
3. Gradio fires `generate_response()` bridge handler in `app.py` (line 128)
4. `app.py` calls `_pipeline_generate()` → `pipeline/generator.py:generate_response()`
5. Generator loads persona JSON from `personas/{key}.json`
6. Generator reads gesture cue from `GestureDetector.get_current_cue()` (thread-safe)
7. `intent_router.classify_intent()`: keyword pre-filter, then Groq LLM call → PERSONAL/CONTEXTUAL/OPEN_DOMAIN
8. If PERSONAL: `retriever.retrieve()` — encode query with bi-encoder → query ChromaDB (5 bucket collections, parallel) → apply session priors → cross-encoder rerank → top-3 docs
9. `generator._build_prompts()` assembles system prompt (persona + cue constraint) + user prompt (evidence + history + query)
10. Groq `llama-3.1-8b-instant` called with `temperature=0.4`, `max_tokens=120`
11. `nli_scorer.score_faithfulness()` scores each response sentence against evidence docs
12. `session_state.add_turn()` records partner query and AAC response
13. Result dict returned → `app.py` serializes to JSON → written to `#gen-output` textbox
14. JS polls `#gen-output`, parses result, renders bubble + evidence cards + pipeline log

### Document Upload / Persona Creation Path

1. JS reads file as base64, calls `callBridge('up-input', 'up-output', payload)`
2. `app.py:upload_handler()` decodes files to temp dir
3. `pipeline/ingestion.py:ingest_documents()`: extract text → chunk (300 tok / 50 overlap) → Groq batch classify into 5 buckets → Groq profile extraction → save `personas/{name}.json`
4. `retriever.clear_and_reindex_persona()` rebuilds all 5 ChromaDB collections for the persona
5. New persona key returned to JS; persona tab added dynamically

### Gesture Detection (Continuous)

1. `GestureDetector.start()` spawns daemon thread on app startup
2. OpenCV captures webcam frames → MediaPipe Hands + FaceMesh processes each frame
3. Gesture priority resolution: thumbs_up > thumbs_down > head_nod_neg > smile > neutral
4. 1.5-second hold debounce prevents flickering; `_current_cue` written under threading lock
5. `GestureDetector.get_current_cue()` called synchronously in generator per request

### Accept/Reject Feedback Loop

1. User clicks accept/reject button on AAC bubble
2. JS `callAcceptReject('accept'/'reject', bucket)` → `app.py:accept_reject_handler()`
3. `session_state.accept_response(bucket)` or `reject_response(bucket)`: adjusts bucket prior ±0.10/0.05, soft-boosts adjacents ±0.02
4. Updated priors returned to JS → bucket prior bars re-rendered

**State Management:**
- One `SessionState` per Gradio browser tab (via `gr.State`)
- `GestureDetector` is a server-global singleton (one per process, shared across tabs)
- ChromaDB client is module-level singleton in `retriever.py`
- Models (bi-encoder, cross-encoder, NLI) loaded once at `retriever.py` / `nli_scorer.py` import time

## Key Abstractions

**Persona JSON:**
- Purpose: Self-contained unit of AAC user identity + memory corpus
- Examples: `Multimodal AAC Implementation/personas/alex_carter.json`, `personas/maria_santos.json`, `personas/jamie_park.json`
- Schema: `memory_corpus` (bucketed chunks), `cue_calibration` (gesture → constraint string), `evaluation_queries`

**Semantic Buckets:**
- Purpose: Partition persona memory into 5 topic domains to guide retrieval
- Values: `family`, `medical`, `daily_routine`, `preferences`, `social`
- Used in: ChromaDB collection naming (`{persona_key}_{bucket}`), session priors dict, ingestion classification

**Session Priors:**
- Purpose: Soft Bayesian weights per bucket ∈ [0.5, 2.0], default 1.0, multiplied into dense retrieval scores
- Location: `pipeline/session_state.py:SessionState.bucket_priors`
- Adjacency graph: each bucket has exactly 2 neighbours (wraps around ordered tuple)

## Entry Points

**Web Application:**
- Location: `Multimodal AAC Implementation/app.py` (bottom: `demo.launch(server_name="0.0.0.0", server_port=7860)`)
- Triggers: `python app.py` from within `Multimodal AAC Implementation/`
- Responsibilities: Loads personas, starts GestureDetector + indexing thread, launches Gradio

**Evaluation CLI:**
- Location: `Multimodal AAC Implementation/eval/evaluate.py`
- Triggers: `python eval/evaluate.py --persona alex_carter | --all | --ablation`
- Responsibilities: Runs 5 metrics (intent accuracy, P@3, bucket hit, faithfulness, P95 latency), writes `eval/results_phase3.json`

**Ingestion (standalone):**
- Location: `Multimodal AAC Implementation/pipeline/ingestion.py` (`__main__` block)
- Triggers: `python pipeline/ingestion.py`
- Responsibilities: Self-test with Eleanor Torres fixture data

## Architectural Constraints

- **Threading:** Gesture detector runs on a persistent daemon thread. ChromaDB queries run on a `ThreadPoolExecutor` (one thread per bucket being searched). Gradio event handlers are synchronous.
- **Global state:** `_gesture_detector` (GestureDetector instance), `_BIENCODER`, `_CROSSENCODER` (sentence-transformers models), `_NLI` (NLI model), `_CHROMA` (ChromaDB client) — all module-level singletons in `retriever.py` and `nli_scorer.py`
- **Model loading:** Bi-encoder, cross-encoder, and NLI model load at import time (blocking). This means the first import of `retriever.py` or `nli_scorer.py` incurs model download + load latency.
- **API dependencies:** Core generation requires `GROQ_API_KEY`. Evidence summarization requires `ANTHROPIC_API_KEY` (optional; falls back to truncation). MediaPipe/OpenCV are optional (detector degrades to "neutral" if absent).
- **Persona file naming:** All persona keys are snake_case file stems (e.g., `alex_carter` → `personas/alex_carter.json`). The `_to_key()` helper in retriever and generator normalises display names to this format.

## Anti-Patterns

### Passing intent string as session_priors argument

**What happens:** Legacy callers pass an intent string (e.g. `"PERSONAL"`) as the third positional argument to `retriever.retrieve()`.
**Why it's wrong:** `session_priors` expects a `dict[str, float]`; passing a string causes all bucket weights to default to 1.0.
**Do this instead:** Pass `session_state.get_priors()` as the `session_priors` keyword argument; the function silently ignores non-dict values (`Multimodal AAC Implementation/pipeline/retriever.py` line 257).

### Reading persona JSON on every generate call

**What happens:** `generator._load_persona()` opens and parses the JSON file on every single call to `generate_response()`.
**Why it's wrong:** File I/O on every request adds latency and prevents persona updates from being atomic.
**Do this instead:** Cache loaded persona dicts keyed by file path + mtime, or pre-load all personas at startup.

## Error Handling

**Strategy:** Defensive — every bridge handler and pipeline stage wraps in broad `except Exception` and returns a structured error dict rather than raising to the UI.

**Patterns:**
- Bridge handlers (`app.py`): `except Exception as exc: logger.exception(...); return json.dumps({"error": str(exc), ...})`
- Groq API calls: `ingestion.py` implements `_groq_call_with_retry()` with up to 4 retries on 429 rate limits, parsing the suggested wait time from the error message
- GestureDetector: all frame processing errors caught and logged; `_current_cue` always remains a valid string
- Retriever bucket queries: `_query_bucket()` returns `[]` on any exception, so a failed bucket does not abort retrieval from other buckets

## Cross-Cutting Concerns

**Logging:** Python `logging` module throughout; module-level `logger = logging.getLogger(__name__)`. No centralised log configuration in the codebase — caller configures basicConfig.

**Validation:** Minimal. Groq LLM output is parsed with fallback logic: invalid intent classes fall back to `"PERSONAL"` with confidence 0.5; invalid bucket labels fall back to `"preferences"`.

**Authentication:** API keys read from environment variables: `GROQ_API_KEY` (required), `ANTHROPIC_API_KEY` (optional). No auth on the Gradio web interface.
