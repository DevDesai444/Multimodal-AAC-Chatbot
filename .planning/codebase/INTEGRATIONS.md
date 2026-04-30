# External Integrations

**Analysis Date:** 2026-04-30

## APIs & External Services

**LLM Inference — Groq:**
- Service: [Groq Cloud API](https://console.groq.com)
- Model: `llama-3.1-8b-instant` (Meta LLaMA 3.1 8B)
- Usage:
  - Intent classification — `pipeline/intent_router.py` (`classify_intent`)
  - Semantic bucket classification during document ingestion — `pipeline/ingestion.py` (`_classify_batch`, `_classify_single`, `extract_profile`)
  - Main AAC response generation — `pipeline/generator.py` (`generate_response`)
- SDK: `groq` Python package (`from groq import Groq`)
- Auth: `GROQ_API_KEY` environment variable; raises `EnvironmentError` if absent
- Rate limiting: `pipeline/ingestion.py` implements retry-with-backoff on `GroqRateLimitError` (up to 4 retries, parses `try again in Xs` from error message); 3-second sleep between ingestion batches to stay under free-tier TPM ceiling

**LLM Inference — Anthropic:**
- Service: [Anthropic API](https://api.anthropic.com)
- Model: `claude-sonnet-4-6`
- Usage: Display-only evidence summarization — `pipeline/summarizer.py` (`summarize_evidence`)
- SDK: `anthropic` Python package (`from anthropic import Anthropic`)
- Auth: `ANTHROPIC_API_KEY` environment variable; degrades gracefully (16-word truncation) if absent or on API failure
- Not used in the core generation pipeline — only called from the UI evidence panel

**Embedding Models (HuggingFace Hub — downloaded at first run):**
- `sentence-transformers/all-MiniLM-L6-v2` — bi-encoder for dense retrieval in `pipeline/retriever.py`; loaded once at module level
- `cross-encoder/ms-marco-MiniLM-L-6-v2` — cross-encoder reranker in `pipeline/retriever.py`; loaded once at module level
- `cross-encoder/nli-deberta-v3-small` — NLI faithfulness scorer in `pipeline/nli_scorer.py`; loaded once at module level
- All models downloaded via `sentence-transformers` library to local HuggingFace cache; no API key required

## Data Storage

**Vector Database:**
- Type: ChromaDB (embedded, persistent)
- Client: `chromadb.PersistentClient` (no network; fully local)
- Data path: `Multimodal AAC Implementation/chroma_db/` (gitignored)
- Schema: one collection per `{persona_key}_{bucket}` combination (e.g., `alex_carter_family`); 5 buckets per persona: `family`, `medical`, `daily_routine`, `preferences`, `social`
- HNSW cosine space for all collections
- Used by: `pipeline/retriever.py` for indexing (`index_persona`, `clear_and_reindex_persona`) and querying (`retrieve`)

**Flat-file Persona Storage:**
- Format: JSON files in `Multimodal AAC Implementation/personas/`
- Schema: `name`, `age`, `condition`, `communication_style`, `cue_calibration`, `source_documents`, `chunk_count`, `memory_corpus` (list of chunk dicts with `id`, `bucket`, `text`, `source_file`, `chunk_index`)
- Written by: `pipeline/ingestion.py` (`save_persona`) and `app.py` (`add_persona_handler`)
- Read by: `pipeline/generator.py`, `pipeline/retriever.py`, `eval/evaluate.py`
- Preloaded personas: `personas/alex_carter.json`, `personas/maria_santos.json`, `personas/jamie_park.json`

**Milestone 2 Data (research/evaluation only):**
- `Milestone2/data/all_memories.json` — flat memory corpus for baseline experiments
- `Milestone2/data/eval_queries.json` — evaluation query set
- `Milestone2/data/profile_aac_user_0{1,2,3}.json` — three AAC user profiles
- `Milestone2/outputs/baseline_results.json` — stored evaluation output
- Not used by the live application (`app.py`); consumed only by `Milestone2/AAC_Milestone2_Baseline.ipynb`

**File Storage:**
- Local filesystem only
- Documents uploaded via UI are written to a `tempfile.mkdtemp()` directory, processed, then deleted via `shutil.rmtree` (`app.py`, `upload_handler`)

**Caching:**
- No explicit cache layer; sentence-transformers models are cached by HuggingFace to `~/.cache/huggingface/`

## Authentication & Identity

**Auth Provider:** None — no user authentication system
- The Gradio app is single-user local; `gr.State` stores per-tab `SessionState` objects in-process
- No login, no tokens, no user accounts

## Monitoring & Observability

**Error Tracking:** None — no Sentry, Datadog, or equivalent

**Logs:**
- Python `logging` module used throughout all pipeline modules
- Log level controlled via standard Python logging configuration; no structured logging
- Key loggers: `pipeline.gesture_detector`, `pipeline.ingestion`, `pipeline.retriever`, `pipeline.intent_router`, `pipeline.session_state`
- App-level logger: `app.py` uses `logging.getLogger(__name__)`

## CI/CD & Deployment

**Hosting:** Local machine only — `demo.launch(server_name="0.0.0.0", server_port=7860, share=False)`
- `share=False` means no Gradio public tunneling
- No Dockerfile, no `railway.toml`, no Heroku Procfile, no GitHub Actions

**CI Pipeline:** None detected

## Environment Configuration

**Required env vars:**
- `GROQ_API_KEY` — Must be set before starting `app.py`; missing key raises `EnvironmentError` on first LLM call

**Optional env vars:**
- `ANTHROPIC_API_KEY` — Evidence summarization; app works without it (truncation fallback)

**Secrets location:**
- Expected: local `.env` file (gitignored) or shell environment; no secrets manager, vault, or cloud parameter store in use

## Webhooks & Callbacks

**Incoming:** None — no webhook endpoints; the Gradio JS/Python bridge uses hidden `gr.Textbox` polled at 150ms intervals as a synchronous message bus

**Outgoing:**
- Groq API: chat completions at `https://api.groq.com` (via SDK)
- Anthropic API: messages at `https://api.anthropic.com` (via SDK)
- HuggingFace Hub: model downloads at startup (one-time per new environment)

## Computer Vision Integration

**MediaPipe (local):**
- `mp.solutions.hands.Hands` — hand landmark detection; detects thumbs up / thumbs down
- `mp.solutions.face_mesh.FaceMesh` — 468 facial landmarks; detects smile (lip corner distance ratio) and head nod (nose tip y-displacement)
- Runs in daemon background thread (`pipeline/gesture_detector.py`, `GestureDetector._loop`)
- Reads from OS camera device via OpenCV `cv2.VideoCapture(device_index)`
- All processing is fully local; no frames leave the device
- Gesture output (`thumbs_up`, `thumbs_down`, `head_nod_neg`, `smile`, `neutral`) is thread-safe via `threading.Lock`

---

*Integration audit: 2026-04-30*
