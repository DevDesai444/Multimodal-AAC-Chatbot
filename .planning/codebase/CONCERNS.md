# Concerns & Technical Debt
_Last updated: 2026-04-30_

## Critical

### API Keys Required at Runtime with No Graceful Degradation
- **Files:** `Multimodal AAC Implementation/pipeline/generator.py:47–51`, `pipeline/intent_router.py:72–76`, `pipeline/ingestion.py:160–164`, `pipeline/summarizer.py:12–14`
- **Issue:** `GROQ_API_KEY` is required for intent classification, response generation, and document ingestion. `ANTHROPIC_API_KEY` is used for evidence summarization. If `GROQ_API_KEY` is absent, `generator.py` and `intent_router.py` raise `EnvironmentError` at call time — not at startup. The app launches silently and only errors on first user message.
- **Impact:** Demo crashes for any user who has not set the environment variables. No startup check, no README env-setup instructions visible in the repo.
- **Fix approach:** Add explicit env-var presence checks in `app.py` startup (alongside `_startup_index`) and surface a clear banner in the UI rather than crashing mid-conversation.

### Models Loaded Synchronously at Import Time, Blocking App Startup
- **Files:** `Multimodal AAC Implementation/pipeline/retriever.py:67–71`, `pipeline/nli_scorer.py:33–34`
- **Issue:** Both `_BIENCODER` (SentenceTransformer `all-MiniLM-L6-v2`) and `_NLI` (DeBERTa NLI cross-encoder) are instantiated at module-level via `print` + assignment. The NLI model (`nli-deberta-v3-small`) is significantly heavier. Because `pipeline/__init__.py` imports all six modules eagerly, every process start downloads/loads all models before any request is served.
- **Impact:** Cold start can be 30–90 seconds on CPU. Worker timeout in production (e.g., gunicorn default 30 s) will kill the process before it becomes ready.
- **Fix approach:** Lazy-load behind a `functools.lru_cache` or module-level `_init_once()` triggered by the first actual call rather than at import.

### No Input Sanitisation on Uploaded File Names Used in Filesystem Paths
- **Files:** `Multimodal AAC Implementation/app.py:242`, `pipeline/ingestion.py:325–329`
- **Issue:** Uploaded file names are regex-sanitised in `app.py` (`re.sub(r"[^a-zA-Z0-9._-]", "_", ...)`) before being written to a `tempfile` directory, which is adequate. However `ingestion.py:_sanitize_name` only strips special characters from the extracted *persona name* — an LLM-extracted string — which could be empty, resulting in the fallback key `"unknown_persona"` silently overwriting any previous persona with that key.
- **Impact:** Uploading a document whose text yields no extractable name will silently clobber `personas/unknown_persona.json`.
- **Fix approach:** Add uniqueness guarantee (e.g., append a short UUID suffix) when `_sanitize_name` produces a collision with an existing file.

---

## High

### Server-Global `GestureDetector` Singleton — Multi-User Conflict
- **Files:** `Multimodal AAC Implementation/app.py:80–81`
- **Issue:** `_gesture_detector = GestureDetector(camera_index=0)` is instantiated once per process. All Gradio sessions read the same `get_current_cue()` value. With multiple concurrent users, every session receives the cue from the same physical camera on the server machine.
- **Impact:** Gesture-based cue routing is meaningless in any multi-user or cloud deployment. Silent correctness bug — the UI shows gesture feedback per-user without flagging the conflict.
- **Fix approach:** Either disable the server-side gesture detector in non-local deployments (detect by hostname/env flag) and rely entirely on the client-side MediaPipe simulation, or document clearly that the demo is single-user only.

### `retrieve_tfidf` Rebuilds TF-IDF from Scratch on Every Call
- **Files:** `Multimodal AAC Implementation/pipeline/retriever.py:338–379`
- **Issue:** `TfidfVectorizer` is re-instantiated, re-fit, and the full corpus is re-vectorised on every single call to `retrieve_tfidf`. This runs inside the eval loop for every query in `eval/evaluate.py`.
- **Impact:** Evaluation runtime is O(n_queries × corpus_size) instead of O(corpus_size + n_queries). For ablation runs across all personas this multiplies total eval time by the corpus size.
- **Fix approach:** Cache the fitted vectoriser and tfidf matrix per persona key using `functools.lru_cache` or a module-level dict.

### Groq Client Instantiated on Every Pipeline Call
- **Files:** `Multimodal AAC Implementation/pipeline/generator.py:47–51`, `pipeline/intent_router.py:72–76`, `pipeline/ingestion.py:160–164`
- **Issue:** `Groq(api_key=...)` is called inside `_groq_client()` which is invoked on every `generate_response()`, `classify_intent()`, and `classify_chunks()` call. The Groq SDK client does HTTP session setup each time.
- **Impact:** Unnecessary overhead on every conversational turn (two Groq calls per turn: intent + generation). Minor latency tax but also means connection pooling is never reused.
- **Fix approach:** Make `_groq_client()` a module-level cached singleton (e.g., `@functools.lru_cache(maxsize=1)`).

### Outdated/Unversioned Dependencies
- **Files:** `Multimodal AAC Implementation/requirements.txt`
- **Issue:** All 12 packages are listed without version pins (`gradio>=4.0` being the only exception). Notable omissions: `anthropic`, `chromadb`, `sentence-transformers`, `groq`, `mediapipe`, and `opencv-python` are all unpinned. These have had breaking API changes across minor versions (e.g., ChromaDB 0.4 → 0.5 changed collection APIs; Gradio 4 → 5 changed `gr.State` initialiser signature).
- **Impact:** Fresh installs on different machines may produce different versions. Reproducing evaluation results or the Gradio demo becomes non-deterministic.
- **Fix approach:** Pin all packages to known-working versions. Generate `requirements.txt` from a tested virtual environment with `pip freeze`.

### `retrieve()` Silently Swallows All ChromaDB Exceptions
- **Files:** `Multimodal AAC Implementation/pipeline/retriever.py:271–303`
- **Issue:** The inner `_query_bucket` function has a bare `except Exception: return []`. Any ChromaDB error (corrupt collection, disk full, schema mismatch) returns an empty list with no log message.
- **Impact:** Silent retrieval failures look identical to "no relevant memories" from the user's perspective. Debugging is difficult because there is no log trace.
- **Fix approach:** At minimum log the exception at `WARNING` level before returning `[]`.

### `chroma_db/` Directory Committed to Repository
- **Files:** `Multimodal AAC Implementation/chroma_db/` (contains UUID-named subdirectories)
- **Issue:** The persistent ChromaDB vector store (containing embedded persona chunks) appears to be committed to the repository based on directory presence. These are binary files that will bloat git history.
- **Impact:** Repo size grows with every reindex. Embeddings may become stale relative to persona JSON changes but still be served by the retriever (idempotency check only skips reindexing if count matches exactly, not if text changed).
- **Fix approach:** Add `chroma_db/` to `.gitignore`. Document that users must run `index_persona()` after cloning.

---

## Medium

### `app.py` Contains ~900 Lines of Inline JavaScript
- **Files:** `Multimodal AAC Implementation/app.py:386–1372`
- **Issue:** The entire front-end is an 870-line JavaScript IIFE injected as a raw string inside `_HTML_TEMPLATE` in Python. This bypasses any linting, type-checking, or minification tooling for JavaScript.
- **Impact:** Extremely difficult to maintain. Any syntax error in JS is invisible until runtime. No separation of concerns between server logic and UI code.
- **Fix approach:** Move the JS to `static/app.js` and reference it via `<script src="...">` injected through Gradio's `js=` parameter or a served static file.

### Legacy Dual-Format Persona JSONs (Two Schemas in Production)
- **Files:** `Multimodal AAC Implementation/pipeline/retriever.py:106–127`, `pipeline/generator.py:116–119`
- **Issue:** Persona JSONs support two formats: legacy (`sample_evidence` flat list, `style` key) and new (`memory_corpus` list, `communication_style` key, `cue_calibration`). All three shipping personas (`alex_carter.json`, `jamie_park.json`, `maria_santos.json`) actually contain _both_ `sample_evidence` and `memory_corpus` keys, meaning the legacy path in `_get_chunks` is never exercised by the shipped data, but the complexity remains.
- **Impact:** Dead code that masks the real schema. Adds confusion when adding new personas.
- **Fix approach:** Migrate all personas to the new format. Remove the legacy branch from `_get_chunks`.

### No Tests Anywhere in the Codebase
- **Files:** Entire project
- **Issue:** There are no `pytest` test files, no `tests/` directory, no CI configuration, and no `test_*.py` files. Pipeline logic (intent routing, retrieval, session priors, faithfulness scoring) has only standalone `if __name__ == "__main__"` self-tests that run against live external APIs.
- **Impact:** Regressions go undetected. The self-tests require `GROQ_API_KEY` and live network access, making them unsuitable for automated CI.
- **Fix approach:** Add unit tests for pure-logic functions (`_bucket_hint`, `_sigmoid`, `_split_sentences`, `accept_response`, `reject_response`, `_sanitize_name`) that need no API access. Add mock-based tests for the Groq-calling functions.

### `summarizer.py` Uses `claude-sonnet-4-6` Hardcoded Model Name
- **Files:** `Multimodal AAC Implementation/pipeline/summarizer.py:27`
- **Issue:** The Anthropic model ID `"claude-sonnet-4-6"` is hardcoded. This model ID is non-standard (typical IDs are `claude-3-5-sonnet-20241022` etc.) and may reflect a placeholder or alias. If it resolves to the wrong model or becomes unavailable, the function silently falls back to a 16-word truncation with no log message.
- **Impact:** Silent quality degradation in evidence summaries with no observability.
- **Fix approach:** Move the model name to a named constant. Add a log warning on `Exception` catch rather than silently returning the fallback.

### `ingestion.py` `re` Module Imported Twice
- **Files:** `Multimodal AAC Implementation/pipeline/ingestion.py:17`, `pipeline/ingestion.py:179`
- **Issue:** `import re` appears at the top of the module (line 17) and again inside `_groq_call_with_retry` as `import re as _re` (line 179), where it is only used once.
- **Impact:** Minor: dead redundant import inside a function body. Indicates the function was written in isolation and not integrated cleanly.
- **Fix approach:** Remove the inner `import re as _re`; use the module-level `re` already in scope.

### `evaluate.py` Requires `evaluation_queries` Field Not Present in Any Shipped Persona
- **Files:** `Multimodal AAC Implementation/eval/evaluate.py:64–70`
- **Issue:** `load_persona()` reads `data.get("evaluation_queries", [])` and raises `ValueError` if the list is empty. None of the three shipped persona JSONs (`alex_carter.json`, `jamie_park.json`, `maria_santos.json`) contain an `evaluation_queries` key.
- **Impact:** Running `python eval/evaluate.py --persona alex_carter` (or `--all`) immediately raises `ValueError` with no actionable guidance. The evaluation suite is completely non-functional against the shipped data.
- **Fix approach:** Add `evaluation_queries` arrays to all three persona JSONs, or add a data generation step that populates them. The error message currently says "Run the persona update step first" but that step is not documented.

### `p95 Latency` Tracking is Session-Maximum, Not Percentile
- **Files:** `Multimodal AAC Implementation/app.py:1002–1003`
- **Issue:** The UI labels a badge "p95" but the JS computes `S.latencyP95 = Math.max(S.latencyP95, latMs)` — this is actually the session maximum, not the 95th percentile. There is no rolling window or proper percentile calculation.
- **Impact:** Misleading metric display to users/evaluators. The true p95 requires a minimum of ~20 observations.
- **Fix approach:** Keep a rolling window of the last N latencies and compute the actual 95th percentile, or rename the badge to "max" to accurately represent what is shown.

---

## Low / Nice-to-have

### `print()` Calls at Module Level in `retriever.py` and `nli_scorer.py`
- **Files:** `Multimodal AAC Implementation/pipeline/retriever.py:67,70`, `pipeline/nli_scorer.py:33`
- **Issue:** Module-level `print(...)` statements announce model loading to stdout unconditionally. These are not logging calls and cannot be suppressed by log-level configuration.
- **Impact:** Pollutes stdout in production, interferes with any tool that parses stdout (e.g., Gradio's subprocess capture).
- **Fix approach:** Replace with `logger.info(...)`.

### `load_personas()` Uses a Hardcoded Filename Order List
- **Files:** `Multimodal AAC Implementation/app.py:55–56`
- **Issue:** `order = ["alex_carter.json", "maria_santos.json", "jamie_park.json"]` is hardcoded. Personas not in this list are silently dropped. New personas added via `add_persona_handler` are appended in-memory but not persisted to `order`.
- **Impact:** Dynamically created personas are lost on server restart (the JSON is saved to disk but not loaded on next boot because `load_personas()` only reads the hardcoded list).
- **Fix approach:** Replace the hardcoded list with `sorted(persona_dir.glob("*.json"))` and remove the allowlist approach.

### Session State Not Persisted Across Page Reloads
- **Files:** `Multimodal AAC Implementation/app.py:1389`, `pipeline/session_state.py`
- **Issue:** `gr.State(lambda: SessionState())` creates a fresh `SessionState` per Gradio session. Bucket priors learned through accept/reject feedback are lost on browser refresh.
- **Impact:** The personalization loop (reinforcement through accept/reject) resets entirely on every page load. For an AAC user, this is a meaningful usability gap.
- **Fix approach:** Persist `SessionState` to a JSON file keyed by persona, loading it on session init and saving on each `accept_response`/`reject_response` call.

### Camera Index Passed as Integer with No Bounds Validation
- **Files:** `Multimodal AAC Implementation/app.py:343`
- **Issue:** `idx = int(payload.get("device_index", 1))` in `cam_switch_handler` accepts any integer from the JS client. No upper bound check.
- **Impact:** A malformed payload could cause OpenCV to attempt opening an absurd device index (e.g., 9999), which blocks briefly before failing. Low severity given the controlled UI.
- **Fix approach:** Clamp `idx` to a reasonable range (e.g., 0–10) before passing to `switch_camera`.

### `render_acl_docx.py` and `render_proposal_pdf.py` Are Root-Level Utility Scripts Without Documentation
- **Files:** `/render_acl_docx.py`, `/render_proposal_pdf.py`
- **Issue:** These scripts exist at the project root but have no docstrings visible from the file listing and no README explaining their purpose or dependencies.
- **Impact:** Unclear if they are needed for grading/reproducibility or are leftover development artifacts.

### No `__version__` or Project Metadata
- **Files:** Entire project
- **Issue:** No `pyproject.toml`, `setup.py`, or `setup.cfg`. No version string anywhere.
- **Impact:** No standardised way to install the package or track versions for reproducibility.
