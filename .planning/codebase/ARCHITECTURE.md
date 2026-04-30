<!-- refreshed: 2026-04-30 -->
# Architecture

**Analysis Date:** 2026-04-30

## System Overview

```text
┌───────────────────────────────────────────────────────────────────┐
│                   Browser (Gradio gr.HTML shell)                   │
│   HTML/CSS/JS SPA  ·  hidden gr.Textbox bridge pairs              │
│   setGradioTextbox() → dispatchEvent('input') → pollGradioOutput() │
└────────┬──────────────────────────┬────────────────────────────────┘
         │  JSON payloads via        │  JSON responses
         ▼  hidden textbox bridge    ▼
┌───────────────────────────────────────────────────────────────────┐
│                     app.py  (Gradio Blocks)                        │
│  Bridge Handlers (session-aware)        Stateless Handlers         │
│  generate_response()                    startup_status_handler()   │
│  accept_reject_handler()                summarize_batch()          │
│  persona_switch_handler()                                          │
│  upload_handler()                                                  │
│  add_persona_handler()                                             │
│  cam_switch_handler()                                              │
│                                                                    │
│  Server-global singletons                                          │
│  _gesture_detector: GestureDetector  (background thread)          │
│  PERSONAS: list[dict]                 (loaded at startup)          │
│  session_state: gr.State[SessionState] (one per browser tab)       │
└────────┬────────────────────────────────────────────────────────── ┘
         │  imports
         ▼
┌───────────────────────────────────────────────────────────────────┐
│                    pipeline/  (NLP processing modules)             │
│                                                                    │
│  intent_router.py      generator.py       retriever.py            │
│  classify_intent()     generate_response()  retrieve()            │
│  (Groq LLM, 2-stage)   (orchestrator)    index_persona()          │
│                                           retrieve_tfidf()         │
│                                                                    │
│  session_state.py      nli_scorer.py      summarizer.py           │
│  SessionState class    score_faithfulness() summarize_evidence()   │
│                        (DeBERTa NLI)       (Anthropic API)         │
│                                                                    │
│  ingestion.py          gesture_detector.py                         │
│  ingest_documents()    GestureDetector class                       │
│  (Groq + tiktoken)     (MediaPipe + OpenCV, background thread)     │
└────────┬───────────────────────────────────────────────────────── ┘
         │  reads/writes
         ▼
┌───────────────────────────────────────────────────────────────────┐
│  Data Layer                                                        │
│  personas/*.json        chroma_db/              (env vars)         │
│  (memory corpus +       ChromaDB PersistentClient  GROQ_API_KEY   │
│   cue calibration)      1 collection per         ANTHROPIC_API_KEY│
│                         persona × bucket                           │
└───────────────────────────────────────────────────────────────────┘
```

## Component Responsibilities

| Component | Responsibility | File |
|-----------|----------------|------|
| `app.py` | Gradio Blocks UI, bridge handler wiring, server-global singletons | `Multimodal AAC Implementation/app.py` |
| `pipeline/generator.py` | Main pipeline orchestrator: load persona, resolve cue, classify intent, retrieve, build prompt, call Groq, score faithfulness, update session | `Multimodal AAC Implementation/pipeline/generator.py` |
| `pipeline/intent_router.py` | Two-stage intent classifier: keyword pre-filter then Groq LLM → PERSONAL / CONTEXTUAL / OPEN_DOMAIN | `Multimodal AAC Implementation/pipeline/intent_router.py` |
| `pipeline/retriever.py` | Dense bi-encoder retrieval + cross-encoder reranking over ChromaDB; also TF-IDF baseline | `Multimodal AAC Implementation/pipeline/retriever.py` |
| `pipeline/session_state.py` | Per-tab mutable state: bucket prior weights, rolling conversation history, active persona | `Multimodal AAC Implementation/pipeline/session_state.py` |
| `pipeline/ingestion.py` | Document ingest pipeline: extract → chunk (300 tok / 50 overlap) → classify buckets via Groq → extract profile → save persona JSON | `Multimodal AAC Implementation/pipeline/ingestion.py` |
| `pipeline/gesture_detector.py` | Background-threaded webcam gesture detection (MediaPipe Hands + FaceMesh); exposes `get_current_cue()` | `Multimodal AAC Implementation/pipeline/gesture_detector.py` |
| `pipeline/nli_scorer.py` | DeBERTa NLI faithfulness / hallucination scoring for PERSONAL responses | `Multimodal AAC Implementation/pipeline/nli_scorer.py` |
| `pipeline/summarizer.py` | Anthropic API call to produce 1-sentence display summaries of evidence cards | `Multimodal AAC Implementation/pipeline/summarizer.py` |
| `eval/evaluate.py` | Phase 3 evaluation suite: intent accuracy, P@3, bucket hit rate, faithfulness, P95 latency, ablation table | `Multimodal AAC Implementation/eval/evaluate.py` |

## Pattern Overview

**Overall:** Gradio HTML-shell SPA with hidden-textbox JSON bridge pattern, layered over a RAG pipeline.

**Key Characteristics:**
- The frontend is a fully custom HTML/CSS/JS single-page app rendered inside a single `gr.HTML()` block. Gradio is used only as a server and as the Python-JS message bus.
- All Python ↔ JS communication flows through hidden `gr.Textbox` pairs. JS calls `setGradioTextbox()` to trigger a `.change` event; Python handler returns JSON into the output textbox; JS polls via `pollGradioOutput()`.
- Pipeline state that must persist across turns is stored in `gr.State(SessionState)` — one instance per browser tab. Server-global singletons (`_gesture_detector`, `PERSONAS`) are shared across all sessions.

## Layers

**Presentation Layer:**
- Purpose: User interface rendered in the browser
- Location: Inline `_HTML_TEMPLATE` string in `Multimodal AAC Implementation/app.py` (lines 386–1372), CSS in `Multimodal AAC Implementation/static/style.css`
- Contains: HTML structure (3-column panel, modals, camera area), vanilla JS state machine `S`, typed bridge wrappers (`callGenerate`, `callSummarize`, etc.), DOM render functions
- Depends on: Bridge Layer
- Used by: End users

**Bridge Layer:**
- Purpose: Bidirectional JSON communication between JS and Python
- Location: `Multimodal AAC Implementation/app.py` — hidden textboxes (`gen_input/gen_output`, `ar_input/ar_output`, etc.) wired via `.change()` events
- Contains: Eight bridge handler functions, each deserializing a JSON payload and returning a JSON string
- Depends on: Pipeline Layer, Session Layer
- Used by: Presentation Layer

**Pipeline Layer:**
- Purpose: NLP inference — intent routing, retrieval, generation, scoring
- Location: `Multimodal AAC Implementation/pipeline/`
- Contains: `generator.py` (orchestrator), `intent_router.py`, `retriever.py`, `nli_scorer.py`, `summarizer.py`
- Depends on: Data Layer, external APIs (Groq, Anthropic)
- Used by: Bridge Layer, Eval Layer

**Session Layer:**
- Purpose: Per-tab mutable state
- Location: `Multimodal AAC Implementation/pipeline/session_state.py`
- Contains: `SessionState` class with `bucket_priors` dict, `conversation_history` list, `active_persona` string
- Depends on: Nothing (pure Python)
- Used by: Bridge Layer, Pipeline Layer

**Data Layer:**
- Purpose: Persistent storage for persona memory corpora and embeddings
- Location: `Multimodal AAC Implementation/personas/` (JSON files), `Multimodal AAC Implementation/chroma_db/` (ChromaDB)
- Contains: Per-persona JSON with `memory_corpus`, `cue_calibration`, `communication_style`; ChromaDB collections named `{persona_key}_{bucket}`
- Depends on: Nothing
- Used by: Pipeline Layer (retriever, generator, ingestion)

**Eval Layer:**
- Purpose: Offline evaluation against labeled queries
- Location: `Multimodal AAC Implementation/eval/evaluate.py`
- Contains: Intent accuracy, P@3, bucket hit rate, faithfulness, P95 latency, ablation table across TF-IDF / dense / reranked
- Depends on: Pipeline Layer
- Used by: Researchers/developers only (CLI invocation)

## Data Flow

### Primary Request Path (chat message → AAC response)

1. User types in `#chat-input` and presses Enter or clicks send (`window.sendMessage`, `app.py` line 915)
2. JS calls `callGenerate({query, persona_name, active_cue, _ts})` → `setGradioTextbox('gen-input', payload)` dispatches input event
3. `gen_input.change` fires `generate_response(payload_json, session)` in Python (`app.py` line 128)
4. `generate_response` reads `_gesture_detector.get_current_cue()` to override JS-side cue
5. `_pipeline_generate(query, persona_name, cue_event, session_state)` called (`pipeline/generator.py` line 148)
6. **Step 1** — `_load_persona(persona_name)` reads `personas/{key}.json`
7. **Step 2** — `_resolve_cue(persona, cue_event)` maps gesture to natural-language constraint string
8. **Step 3** — `classify_intent(query, persona_condition)` calls Groq `llama-3.1-8b-instant`; returns PERSONAL / CONTEXTUAL / OPEN_DOMAIN (`pipeline/intent_router.py` line 100)
9. **Step 4** — if PERSONAL: `retrieve(query, persona_name, session_priors)` queries ChromaDB with bi-encoder, applies bucket-prior weighting, reranks with cross-encoder (`pipeline/retriever.py` line 232)
10. **Step 5** — `_build_prompts(persona, query, evidence, history_turns, cue_constraint)` assembles system + user prompt
11. **Step 6** — `client.chat.completions.create(model="llama-3.1-8b-instant")` via Groq
12. **Step 7** — `score_faithfulness(response_text, evidence_texts)` via DeBERTa NLI (PERSONAL only) (`pipeline/nli_scorer.py` line 68)
13. **Step 8** — `session_state.add_turn("partner", query)` and `session_state.add_turn("user", response_text)`
14. Bridge handler serializes result dict to JSON, writes to `gen-output` textbox
15. JS `pollGradioOutput` resolves, updates chat thread and pipeline log panel

### Document Upload Path (new persona creation from files)

1. User drops file into a doc-slot → `handleDocUpload` reads as base64 → `callBridge('up-input', 'up-output', payload)` after 1.5s debounce
2. `upload_handler` in `app.py` (line 226) decodes base64 to temp files
3. `ingest_documents(file_paths, persona_name_override, progress_callback)` (`pipeline/ingestion.py` line 392):
   - Stage 1: `extract_text` per file (PDF/TXT/DOCX/JSON/CSV)
   - Stage 2: `chunk_text` (300-token windows, 50-token overlap via tiktoken)
   - Stage 3: `classify_chunks` batches to Groq for bucket labels (family/medical/daily_routine/preferences/social)
   - Stage 4: `extract_profile` samples chunks, asks Groq for name/age/condition/communication_style
   - Stage 5: `save_persona` writes `personas/{key}.json`
4. `clear_and_reindex_persona(new_key)` deletes old ChromaDB collections and calls `index_persona`
5. `index_persona` encodes all chunks with bi-encoder (`all-MiniLM-L6-v2`), stores in ChromaDB per-bucket collection

### Gesture Cue Path (background thread)

1. `GestureDetector._loop()` runs on `GestureDetectorThread` (daemon thread, started at app import)
2. Each frame: OpenCV reads camera → MediaPipe Hands detects thumbs_up/thumbs_down → MediaPipe FaceMesh detects smile + head_nod_neg
3. Priority resolution: `thumbs_up > thumbs_down > head_nod_neg > smile > neutral`
4. Minimum hold time (1.5s) prevents flicker; head nod hold window (2.0s)
5. `_gesture_detector.get_current_cue()` returns latest cue under `threading.Lock`
6. Each generate call in Python reads the current cue and overrides any JS-side cue value

### Accept/Reject Feedback Path (prior update)

1. User clicks "accept" or "reject" on an AAC bubble → `acceptMsg(idx)` / `rejectMsg(idx)`
2. JS applies optimistic local update to `S.buckets` (mirrors Python logic)
3. `callAcceptReject(action, bucket)` fires bridge → `accept_reject_handler` in `app.py` (line 193)
4. `session.accept_response(bucket)` or `session.reject_response(bucket)` updates `bucket_priors` in `SessionState`
5. Accept: bucket += 0.10 (max 2.0), two neighbours += 0.02; Reject: bucket -= 0.05 (min 0.5)
6. Updated priors flow back to JS for re-render; they are passed as `session_priors` to `retrieve()` on the next call

**State Management:**
- Per-tab session: `gr.State(SessionState)` — bucket priors and conversation history isolated per browser session
- Server-global: `_gesture_detector` singleton, `PERSONAS` list loaded once at import; `_startup_ready` event/thread coordinate background indexing
- Client-side: JS object `S` holds messages, evidenceCards, personas, buckets for UI rendering; priors are kept in sync with Python via bridge responses

## Key Abstractions

**SessionState:**
- Purpose: Mutable per-session context that bridges turns
- Examples: `Multimodal AAC Implementation/pipeline/session_state.py`
- Pattern: Passed by reference through every bridge handler; `gr.State` wraps it as a Gradio-managed singleton per tab

**Bucket:**
- Purpose: Five semantic categories (family / medical / daily_routine / preferences / social) used for both memory organization (ChromaDB collections) and retrieval routing (prior weights)
- Examples: `pipeline/retriever.py` BUCKETS constant, `pipeline/session_state.py` BUCKETS tuple, `pipeline/ingestion.py` BUCKETS constant
- Pattern: String keys used consistently across all layers; prior weights in `[0.5, 2.0]` multiply dense retrieval scores

**Persona JSON:**
- Purpose: Serializable AAC user profile combining identity metadata, cue mapping, and memory corpus
- Examples: `Multimodal AAC Implementation/personas/alex_carter.json`, `personas/maria_santos.json`, `personas/jamie_park.json`
- Pattern: Two supported formats — legacy (`sample_evidence` list) and ingestion-produced (`memory_corpus` list of chunk dicts); `_get_chunks()` in retriever normalizes both

**Bridge Handler:**
- Purpose: Named Python function that deserializes a JSON input textbox value, performs work, and returns a JSON string to an output textbox
- Examples: `generate_response`, `upload_handler`, `accept_reject_handler` in `app.py`
- Pattern: All handlers have signature `(payload_json: str, session: SessionState) -> tuple[str, SessionState]` (stateless handlers omit `session`)

## Entry Points

**Web Application:**
- Location: `Multimodal AAC Implementation/app.py` line 1423 (`if __name__ == "__main__": demo.launch(...)`)
- Triggers: `python app.py` from within `Multimodal AAC Implementation/`
- Responsibilities: Loads models (bi-encoder, cross-encoder, NLI — all at module import time in `retriever.py` and `nli_scorer.py`), starts `StartupIndexThread` to index all personas and start gesture detector, launches Gradio on `0.0.0.0:7860`

**Evaluation CLI:**
- Location: `Multimodal AAC Implementation/eval/evaluate.py` line 444 (`main()`)
- Triggers: `python eval/evaluate.py --persona alex_carter | --all | --ablation`
- Responsibilities: Loads persona evaluation queries, runs five metrics, prints ACL-style tables, saves `eval/results_phase3.json`

**Pipeline Module Imports (server startup sequence):**
- `from pipeline.retriever import ...` → loads `all-MiniLM-L6-v2` bi-encoder and `ms-marco-MiniLM-L-6-v2` cross-encoder
- `from pipeline.nli_scorer import ...` → loads `nli-deberta-v3-small` NLI model
- These imports are module-level in their respective files, so all three models load when `app.py` is imported — before the first request

## Architectural Constraints

- **Threading:** Two long-lived daemon threads beyond the main Gradio thread: `StartupIndexThread` (persona indexing at startup) and `GestureDetectorThread` (continuous webcam capture). Both write to shared state (`_startup_msgs`, `_gesture_detector._current_cue`) under `threading.Lock`. Gradio request handlers run on the Gradio worker pool.
- **Global state:** `_gesture_detector` (module-level in `app.py`), `PERSONAS` list (module-level in `app.py`), `_CHROMA` ChromaDB client (module-level in `retriever.py`), `_BIENCODER` / `_CROSSENCODER` / `_NLI` (module-level in `retriever.py` and `nli_scorer.py`). All are read-only after initialization except `_gesture_detector._current_cue`.
- **API key requirement:** Both `GROQ_API_KEY` and `ANTHROPIC_API_KEY` must be set as environment variables before launch. `GROQ_API_KEY` is mandatory (used by intent routing, generation, and ingestion); `ANTHROPIC_API_KEY` is optional (evidence summarizer degrades gracefully with word-truncation fallback).
- **Circular imports:** None detected. `pipeline/__init__.py` re-exports public symbols; internal pipeline modules do not import from each other except `generator.py` importing `intent_router`, `retriever`, `nli_scorer`, and `session_state`.
- **ChromaDB path coupling:** `retriever.py` hardcodes `CHROMA_DIR = Path(__file__).parent.parent / "chroma_db"`. The working directory must be `Multimodal AAC Implementation/` when running `app.py`.
- **Personas path coupling:** Both `generator.py` and `retriever.py` compute `PERSONAS_DIR` relative to `__file__`. `app.py` uses `Path("personas")` (cwd-relative). These resolve to the same directory only when the working directory is `Multimodal AAC Implementation/`.

## Anti-Patterns

### Dual path resolution for personas

**What happens:** `app.py` uses `Path("personas")` (CWD-relative) while `pipeline/generator.py` and `pipeline/retriever.py` use `Path(__file__).parent.parent / "personas"` (file-relative). This works only when CWD == the app directory.
**Why it's wrong:** Running `python -m pipeline.generator` from a different directory or importing `app.py` from a test harness will silently resolve to different persona directories.
**Do this instead:** Establish a single `PROJECT_ROOT` constant (e.g., `Path(__file__).resolve().parent` in `app.py`) and pass it to pipeline functions, or add a top-level `config.py` with `PERSONAS_DIR = Path(__file__).resolve().parent / "personas"` imported everywhere.

### Model loading at module import

**What happens:** `retriever.py` (lines 67–71) and `nli_scorer.py` (line 34) run `SentenceTransformer(...)` and `CrossEncoder(...)` at module import time.
**Why it's wrong:** Importing the `pipeline` package in any context (test, eval, type checking) downloads and loads 3 large models to RAM. Startup for tests is extremely slow.
**Do this instead:** Wrap model initialization in a lazy-singleton pattern (`_BIENCODER = None; def _get_biencoder(): global _BIENCODER; if not _BIENCODER: _BIENCODER = SentenceTransformer(...); return _BIENCODER`).

## Error Handling

**Strategy:** Catch-and-degrade at every boundary. Bridge handlers wrap all logic in `try/except Exception` and return error JSON rather than raising. Pipeline modules return fallback values (empty lists, 0.5 confidence) on API failure.

**Patterns:**
- Bridge handlers: `try/except Exception as exc: logger.exception(...); return json.dumps({"error": str(exc)}), session`
- Gesture detector: All exceptions inside `_loop` are caught; cue defaults to `"neutral"`. MediaPipe/OpenCV import failures degrade to "always neutral" silently.
- Intent router: `_fallback()` returns `{"intent": "PERSONAL", "confidence": 0.5}` on any Groq or parse failure
- Ingestion bucketing: per-chunk fallback to `"preferences"` when batch classification fails; rate-limit retries with exponential wait up to `_MAX_RETRIES=4`
- Evidence summarizer: falls back to first-16-words truncation when `ANTHROPIC_API_KEY` is absent or API call fails

## Cross-Cutting Concerns

**Logging:** Standard `logging.getLogger(__name__)` in all pipeline modules. `app.py` uses `logging.getLogger(__name__)`. No centralized log configuration in the source; level defaults depend on caller environment.
**Validation:** Input validation is minimal — persona key sanitization in `ingestion.py` (`re.sub` to snake_case), filename sanitization in `upload_handler` (`re.sub(r"[^a-zA-Z0-9._-]", "_", ...)`). No schema validation on persona JSON.
**Authentication:** No user authentication. The Gradio app is open to any client on `0.0.0.0:7860`. API keys are consumed from environment variables only.

---

*Architecture analysis: 2026-04-30*
