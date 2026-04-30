# Technology Stack

**Analysis Date:** 2026-04-30

## Languages

**Primary:**
- Python 3 — All backend pipeline logic, Gradio web app, evaluation suite

**Secondary:**
- JavaScript (ES5/ES6 IIFE) — Client-side UI rendered inside `gr.HTML`; JS/Python bridge via hidden `gr.Textbox` pairs
- CSS — UI styling via `Multimodal AAC Implementation/static/style.css`

## Runtime

**Environment:**
- CPython (standard Python 3.x; no version pin in `requirements.txt`)

**Package Manager:**
- pip (inferred from `requirements.txt`)
- Lockfile: Not present — `requirements.txt` uses loose version constraints (`>=`)

## Frameworks

**Core:**
- Gradio `>=4.0` — Full web application framework; serves the chat UI as a local HTTP server on port 7860 (`Multimodal AAC Implementation/app.py`)

**Testing / Evaluation:**
- NumPy — Used in `eval/evaluate.py` for P95 latency (`np.percentile`) and mean scoring

**Build/Dev:**
- No build system; run directly via `python app.py` or `python eval/evaluate.py`

## Key Dependencies

**Critical (LLM / Inference):**
- `groq` (no version pin) — Groq SDK; powers all three LLM API calls: intent classification (`pipeline/intent_router.py`), bucket classification during ingestion (`pipeline/ingestion.py`), and main response generation (`pipeline/generator.py`)
- `anthropic` (no version pin) — Anthropic SDK; used exclusively in `pipeline/summarizer.py` for display-only evidence summarization

**Embeddings / Retrieval:**
- `sentence-transformers` (no version pin) — Loads two models at import time:
  - `all-MiniLM-L6-v2` (bi-encoder) in `pipeline/retriever.py`
  - `cross-encoder/ms-marco-MiniLM-L-6-v2` (reranker) in `pipeline/retriever.py`
  - `cross-encoder/nli-deberta-v3-small` (NLI faithfulness scorer) in `pipeline/nli_scorer.py`
- `chromadb` (no version pin) — Persistent vector store; data lives in `Multimodal AAC Implementation/chroma_db/`; one collection per `{persona_key}_{bucket}` (5 buckets × N personas)

**Vision / Gesture:**
- `mediapipe` (no version pin) — MediaPipe Hands + FaceMesh in background thread (`pipeline/gesture_detector.py`); optional — app degrades gracefully if absent
- `opencv-python` (no version pin) — Webcam capture via `cv2.VideoCapture`; optional — same graceful fallback

**Document Ingestion:**
- `pypdf` (no version pin) — PDF text extraction in `pipeline/ingestion.py`
- `python-docx` (no version pin) — DOCX text extraction in `pipeline/ingestion.py`
- `tiktoken` (no version pin) — OpenAI `cl100k_base` tokenizer for 300-token/50-overlap chunking in `pipeline/ingestion.py`

**ML Utilities:**
- `scikit-learn` (no version pin) — `TfidfVectorizer` + `cosine_similarity` for TF-IDF baseline retrieval in `pipeline/retriever.py`
- `numpy` (no version pin) — Evaluation metrics; also implicit dependency of sentence-transformers/sklearn

## Configuration

**Environment:**
- Configured entirely through OS environment variables (no `.env` parsing library present)
- `.env` file support: the `.gitignore` excludes `.env`, so a local `.env` is the expected pattern; it must be sourced manually or via shell before launch

**Required environment variables:**
- `GROQ_API_KEY` — Required for all three pipeline modules that call Groq; raising `EnvironmentError` if absent
- `ANTHROPIC_API_KEY` — Optional for `pipeline/summarizer.py`; fallback to 16-word truncation if missing

**Build / Server:**
- Server launch: `python app.py` → `demo.launch(server_name="0.0.0.0", server_port=7860)`
- No Docker, no CI config, no pyproject.toml, no setup.py
- ChromaDB data directory: `Multimodal AAC Implementation/chroma_db/` (gitignored; generated at runtime)

## Platform Requirements

**Development:**
- Python 3 with pip
- Webcam (optional — gesture detection degrades to "neutral" cue if unavailable)
- Local filesystem write access for `personas/` and `chroma_db/`
- `GROQ_API_KEY` in environment

**Production:**
- Same as development; single-process Gradio server
- No containerization or cloud deployment configuration detected

---

*Stack analysis: 2026-04-30*
