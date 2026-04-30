# Concerns & Technical Debt
<!-- last_mapped_commit: 2026-04-30 -->

**Analysis Date:** 2026-04-30

## 🚨 SECURITY — ACTION REQUIRED

### Hardcoded API key committed to git

**Severity:** CRITICAL  
**Location:** `Milestone2/AAC_Milestone2_Baseline.ipynb` Cell 4  
**Detail:** `GROQ_API_KEY = 'gsk_A8FX...'` is hardcoded inline and committed to git history. The key must be revoked immediately on the Groq dashboard regardless of whether it is still in the notebook — git history is permanent.

**Fix:**
1. Revoke the key at console.groq.com now
2. Remove the hardcoded value from the notebook cell
3. Replace with `os.environ.get("GROQ_API_KEY")` + `python-dotenv`
4. Consider `git filter-repo` to scrub history if this repo is or will be public

---

## Critical

### API key required at startup with no graceful degradation
**Location:** `Multimodal AAC Implementation/pipeline/intent_router.py`, `generator.py`, `ingestion.py`  
**Detail:** All three modules raise `EnvironmentError` if `GROQ_API_KEY` is missing. The app starts, but any user action immediately crashes.  
**Fix:** Validate env vars at app startup in `app.py` and display a clear error banner before the UI renders.

### Models block startup — no async loading
**Location:** `Multimodal AAC Implementation/app.py` (startup thread), `pipeline/retriever.py`, `pipeline/nli_scorer.py`  
**Detail:** `SentenceTransformer`, `CrossEncoder`, and `CrossEncoder` (NLI) are loaded via `lru_cache` on first call. If first call happens before the startup thread completes, the Gradio worker thread blocks.  
**Fix:** Preload models explicitly in the background startup thread and set a ready flag before accepting requests.

### `add_persona_handler` writes to relative path
**Location:** `Multimodal AAC Implementation/app.py` (line ~332)  
**Detail:** `Path("personas") / f"{key}.json"` resolves relative to the process working directory, not `_APP_DIR`. If the app is launched from any directory other than `Multimodal AAC Implementation/`, personas are written to the wrong location and indexing fails silently.  
**Fix:** Use `_APP_DIR / "personas" / f"{key}.json"` — the same pattern used everywhere else in `app.py`.

### Server-global `GestureDetector` shared across all users
**Location:** `Multimodal AAC Implementation/app.py`  
**Detail:** `_gesture_detector` is a module-level singleton. In a multi-user deployment, all users share one camera feed and one gesture state.  
**Fix:** Acceptable for single-user local deployment; document the limitation explicitly. For multi-user, each session needs its own detector instance.

### `time.sleep()` blocking retry inside Gradio event handler
**Location:** `Multimodal AAC Implementation/pipeline/ingestion.py` (`_groq_call_with_retry`)  
**Detail:** Exponential backoff retry with `time.sleep()` blocks the Gradio upload handler thread. Under Groq rate limits, the upload can stall the UI thread for 100+ seconds.  
**Fix:** Run ingestion in a background thread with progress callbacks, or use async retry logic.

---

## High

### `_classify_batch` silently mislabels chunks on LLM count mismatch
**Location:** `Multimodal AAC Implementation/pipeline/ingestion.py`  
**Detail:** If Groq returns fewer labels than chunks (truncated response), the remaining chunks are assigned to the `"preferences"` bucket with no warning or log entry. Memory corpus ends up with incorrect bucket distribution.  
**Fix:** Log a warning when count mismatch occurs; raise on mismatch in strict mode; or retry with a smaller batch.

### `retrieve_tfidf` rebuilds index on every call
**Location:** `Multimodal AAC Implementation/pipeline/retriever.py`  
**Detail:** The TF-IDF fallback path re-fits a `TfidfVectorizer` from scratch on each call. For a 25-memory corpus this is ~50ms; for larger corpora it becomes a latency bottleneck.  
**Fix:** Cache the fitted vectorizer and matrix; invalidate on `index_persona()`.

### No input length validation on query strings
**Location:** `Multimodal AAC Implementation/app.py` bridge handlers  
**Detail:** Query strings are passed directly to Groq prompts without length checks. Very long inputs inflate token costs and may cause API errors; adversarial inputs can attempt prompt injection.  
**Fix:** Validate max length (e.g., 2,000 chars) at bridge entry. Sanitize or escape user content before interpolating into system prompts.

### `retrieve()` silently swallows ChromaDB exceptions
**Location:** `Multimodal AAC Implementation/pipeline/retriever.py` (`_query_bucket`)  
**Detail:** `_query_bucket` catches all exceptions and returns `[]`. A corrupted ChromaDB collection or stale embedding format fails silently — the generator receives no evidence and produces low-quality responses with no indication of the retrieval failure.  
**Fix:** Log the exception with collection name and error; surface retrieval failure in the response metadata.

### Groq client duplicated in three modules
**Location:** `pipeline/generator.py`, `pipeline/intent_router.py`, `pipeline/ingestion.py`  
**Detail:** Each module independently defines `_groq_client()` with `@lru_cache(maxsize=1)`. Changes to client configuration (timeouts, retry policy) must be made in three places.  
**Fix:** Extract to `pipeline/groq_client.py` and import from there.

### `_detect_thumb` doesn't check handedness
**Location:** `Multimodal AAC Implementation/pipeline/gesture_detector.py`  
**Detail:** Thumbs-up/down detection is based on relative landmark positions but doesn't distinguish left vs. right hand. A left-hand thumbs-up may trigger the wrong cue depending on gesture calibration assumptions.  
**Fix:** Use `handedness` classification from MediaPipe and restrict detection to the dominant hand configured per persona.

---

## Medium

### `chroma_db/` committed to git
**Location:** Repo root `.gitignore`  
**Detail:** The full ChromaDB vector store is committed. This inflates repo size and creates merge conflicts if two users index different personas. The store is also tied to the current embedding model version — a model upgrade requires full reindexing.  
**Fix:** Add `chroma_db/` to `.gitignore`; provide a `python app.py --reindex` flag for fresh setup.

### Unversioned / unlocked dependencies
**Location:** `Multimodal AAC Implementation/requirements.txt`  
**Detail:** Dependencies use loose version specifiers (e.g. `gradio`, `chromadb` without pins). A `pip install` at a later date may pull breaking versions.  
**Fix:** Pin all dependencies with exact versions (`==`) or use `pip-compile` to generate a lockfile.

### Dual persona format (legacy + new) with silent fallback
**Location:** `Multimodal AAC Implementation/pipeline/retriever.py` (`_get_chunks`)  
**Detail:** Legacy personas using `sample_evidence` (flat list) have all chunks assigned to `"preferences"` bucket. `alex_carter.json` has both formats; the legacy format is silently ignored in favor of `memory_corpus`, but the code must maintain both paths indefinitely.  
**Fix:** Migrate all personas to `memory_corpus` format via `ingestion.py` and remove the legacy path.

### `load_personas()` uses hardcoded allowlist
**Location:** `Multimodal AAC Implementation/app.py`  
**Detail:** The persona selector is populated from a static list at startup. Personas added via the upload handler are written to disk and indexed but do not appear in the dropdown until the app is restarted.  
**Fix:** Scan `personas/` directory at startup and refresh the dropdown after successful ingestion.

### Milestone 2 and live system use different persona datasets
**Location:** `Milestone2/data/` vs. `Multimodal AAC Implementation/personas/`  
**Detail:** The Milestone 2 notebook uses a 25-memory corpus; the live system uses a 5-chunk corpus per persona. Evaluation numbers from the notebook are not directly comparable to live system metrics.  
**Fix:** Document the dataset difference in `eval/evaluate.py` output; consider aligning datasets for apples-to-apples comparison.

### `summarizer.py` hardcodes model name
**Location:** `Multimodal AAC Implementation/pipeline/summarizer.py`  
**Detail:** `claude-sonnet-4-6` is hardcoded as a string literal. Model upgrades require a code change.  
**Fix:** Move to a named constant or config value.

### Session state not persisted across page refreshes
**Location:** `Multimodal AAC Implementation/pipeline/session_state.py`  
**Detail:** `SessionState` lives in `gr.State` (browser session only). A page refresh loses all conversation history and bucket prior weights. For an AAC user, losing context is disruptive.  
**Fix:** Serialize `SessionState` to a server-side session store (file or Redis) keyed by a browser cookie.

---

## Low

### p95 latency metric is actually session maximum
**Location:** `Multimodal AAC Implementation/eval/evaluate.py`  
**Detail:** The "P95 latency" badge is computed as `max(latencies)` over the evaluation set, not the 95th percentile. For small evaluation sets (3–5 queries), the maximum is not statistically equivalent to P95.  
**Fix:** Use `numpy.percentile(latencies, 95)` or `sorted(latencies)[int(0.95 * len(latencies))]`.

### Inline JavaScript inside Python f-strings
**Location:** `Multimodal AAC Implementation/app.py`  
**Detail:** The full UI JavaScript is embedded as a multiline f-string in `app.py`. This makes the JS un-lintable, untestable, and difficult to maintain.  
**Fix:** Move JS to `static/app.js` and load it via `gr.HTML` or Gradio's static file serving.

### No auth or rate limiting
**Location:** `Multimodal AAC Implementation/app.py`  
**Detail:** The Gradio app has no authentication or per-user rate limiting. Any user with network access can trigger unlimited Groq API calls.  
**Fix:** Acceptable for local development. For any shared deployment, add `auth=` parameter to `demo.launch()` and implement request throttling.

### `evaluate.py` requires `evaluation_queries` field
**Location:** `Multimodal AAC Implementation/eval/evaluate.py`  
**Detail:** Evaluation silently skips personas without `evaluation_queries`. New personas created via ingestion do not have this field populated automatically.  
**Fix:** Add evaluation query generation step to `ingestion.py`, or log a warning when a persona is skipped.

---
*Concerns analysis: 2026-04-30*
