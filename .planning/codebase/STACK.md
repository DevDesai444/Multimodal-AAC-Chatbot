# Technology Stack
_Last updated: 2026-04-30_

## Languages

**Primary:**
- Python 3 — all pipeline, application, and evaluation code

**Secondary:**
- JavaScript (ES2015+, IIFE pattern) — embedded UI logic inside `app.py` HTML template
- HTML/CSS — UI shell rendered via `gr.HTML` in `Multimodal AAC Implementation/static/style.css`

## Runtime

**Environment:**
- Python 3 (no `.python-version` or `.nvmrc` pinned; `tiktoken` uses `cl100k_base` encoding which implies CPython 3.8+)

**Package Manager:**
- `pip` — inferred from `requirements.txt` and notebook install cell (`pip install`)
- Lockfile: absent (no `requirements.lock` or `pip.lock`)

## Frameworks

**Core Web / UI:**
- `gradio >= 4.0` — serves the web app; hidden `gr.Textbox` pairs act as a JS↔Python message bus; entry point is `Multimodal AAC Implementation/app.py`

**Machine Learning / NLP:**
- `sentence-transformers` — bi-encoder (`all-MiniLM-L6-v2`) and cross-encoders (`ms-marco-MiniLM-L-6-v2`, `nli-deberta-v3-small`); loaded at module import in `pipeline/retriever.py` and `pipeline/nli_scorer.py`
- `scikit-learn` — `TfidfVectorizer` + cosine similarity used in the TF-IDF baseline (`pipeline/retriever.py:retrieve_tfidf`) and Milestone 2 notebook
- `mediapipe` — `mp.solutions.hands.Hands` + `mp.solutions.face_mesh.FaceMesh` for real-time gesture detection in `pipeline/gesture_detector.py`
- `opencv-python` (`cv2`) — webcam frame capture in `pipeline/gesture_detector.py`
- `numpy` — percentile computation in `eval/evaluate.py`, array operations throughout

**LLM Clients:**
- `groq` — Groq API client; model `llama-3.1-8b-instant`; used in `pipeline/generator.py`, `pipeline/intent_router.py`, `pipeline/ingestion.py`
- `anthropic` — Anthropic API client; model `claude-sonnet-4-6`; used only in `pipeline/summarizer.py` for display-only evidence summarization

**Vector Store:**
- `chromadb` — `PersistentClient` backed by `Multimodal AAC Implementation/chroma_db/`; one collection per `{persona_key}_{bucket}` (5 buckets × N personas); managed in `pipeline/retriever.py`

**Tokenization:**
- `tiktoken` — `cl100k_base` encoding for chunk splitting (300-token chunks, 50-token overlap) in `pipeline/ingestion.py`

**Document Parsing:**
- `pypdf` — PDF text extraction in `pipeline/ingestion.py`
- `python-docx` — `.docx` extraction in `pipeline/ingestion.py`

**Build/Dev:**
- No build tool, no Makefile; run directly via `python app.py` or `python eval/evaluate.py`
- Jupyter notebook for Milestone 2 baseline: `Milestone2/AAC_Milestone2_Baseline.ipynb`

## Key Dependencies

**Critical (runtime failure without these):**
- `gradio >= 4.0` — the entire UI layer
- `groq` + `GROQ_API_KEY` — intent classification, response generation, chunk bucketing, profile extraction
- `chromadb` — vector retrieval; collections written to `chroma_db/`
- `sentence-transformers` — bi-encoder and cross-encoder models (downloaded from Hugging Face on first run)
- `mediapipe` + `opencv-python` — gesture detection (fail-safe: app continues if missing, `get_current_cue()` returns `"neutral"`)

**Optional (graceful fallback exists):**
- `anthropic` + `ANTHROPIC_API_KEY` — evidence summarization; falls back to first-16-words truncation
- `mediapipe` / `cv2` — gesture detector logs a warning and disables itself; pipeline continues

## Configuration

**Environment variables (read at runtime, never stored in code):**
- `GROQ_API_KEY` — required for all LLM calls (intent routing, generation, ingestion, bucket classification)
- `ANTHROPIC_API_KEY` — optional; enables AI evidence summarization in the UI

**Model configuration constants (hardcoded in source):**
- LLM model: `"llama-3.1-8b-instant"` (`pipeline/generator.py`, `pipeline/intent_router.py`, `pipeline/ingestion.py`)
- Summarizer model: `"claude-sonnet-4-6"` (`pipeline/summarizer.py`)
- Temperature: `0.4` for generation, `0` for classification
- Max tokens: `120` for responses
- Bi-encoder: `"all-MiniLM-L6-v2"`
- Cross-encoder (reranker): `"cross-encoder/ms-marco-MiniLM-L-6-v2"`
- NLI model: `"cross-encoder/nli-deberta-v3-small"`

**Build:**
- No build step required; models are downloaded on first import from Hugging Face

## Platform Requirements

**Development:**
- Python 3.8+ (implied by `tiktoken` and `from __future__ import annotations`)
- Webcam (optional) for gesture detection
- Internet access for Groq API calls and initial Hugging Face model downloads

**Production:**
- Launched via `python app.py` with `server_name="0.0.0.0"`, `server_port=7860`
- `chroma_db/` directory auto-created at runtime; gitignored
- No Docker, no Makefile, no CI configuration detected

---

_Stack analysis: 2026-04-30_
