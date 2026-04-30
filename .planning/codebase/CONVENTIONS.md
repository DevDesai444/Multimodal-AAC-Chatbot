# Coding Conventions

**Analysis Date:** 2026-04-30

## Naming Patterns

**Files:**
- Python modules use `snake_case`: `intent_router.py`, `session_state.py`, `gesture_detector.py`
- Evaluation script uses a flat name: `evaluate.py` inside `eval/`
- Persona data files use `snake_case` matching the persona key: `alex_carter.json`, `maria_santos.json`
- No test files exist; the equivalent of test code lives in `if __name__ == "__main__":` blocks

**Functions:**
- Public functions and methods: `snake_case` — `classify_intent`, `retrieve`, `generate_response`, `score_faithfulness`, `ingest_documents`
- Private helpers: leading underscore — `_groq_client`, `_classify_batch`, `_bucket_hint`, `_strip_fences`, `_softmax`, `_detect_thumb`
- Bridge handlers in `app.py` follow a `_handler` suffix pattern: `accept_reject_handler`, `persona_switch_handler`, `upload_handler`, `cam_switch_handler`

**Variables and constants:**
- Module-level constants: `SCREAMING_SNAKE_CASE` — `BUCKETS`, `CHUNK_TOKENS`, `BATCH_SIZE`, `PERSONAS_DIR`, `_GROQ_MODEL`
- Private constants: leading underscore — `_RETRY_WAIT_SECS`, `_MAX_RETRIES`, `_PRIOR_ACCEPT_DELTA`, `_ENTAILMENT_IDX`
- Local variables: `snake_case` — `chunk_text_str`, `all_chunks`, `query_emb`
- Single-letter loop variables used only for collections: `b` (bucket), `c` (chunk/class), `p` (persona)

**Classes:**
- `PascalCase`: `SessionState`, `GestureDetector`
- No dataclasses or Pydantic models; dicts are the primary data structure throughout

**JavaScript (in `app.py` embedded template):**
- camelCase for all functions and variables: `renderPersonaTabs`, `callBridge`, `sendMessage`, `getActivePersona`
- Module-level state held in a single `const S = { ... }` object
- Global event handlers attached to `window` explicitly: `window.sendMessage`, `window.switchPersona`

## Code Style

**Formatting:**
- No formatter configuration file found (no `.prettierrc`, `pyproject.toml`, or `.flake8`)
- Consistent 4-space indentation throughout all Python files
- Blank line separators between logical sections inside functions
- Trailing commas used in multi-line dicts and tuples

**Linting:**
- No linting config detected
- `# noqa: E402` used in `eval/evaluate.py` lines 39–42 for sys.path manipulation imports
- `# type: ignore[assignment]` used in `pipeline/gesture_detector.py` for optional cv2/mediapipe assignments

**Line length:**
- No enforced limit; lines generally kept under ~100 characters

## Import Organization

**Order (Python):**
1. `from __future__ import annotations` (when present — used in `app.py`, `generator.py`, `retriever.py`, `session_state.py`, `intent_router.py`)
2. Standard library (`json`, `os`, `re`, `time`, `pathlib`, `threading`, `logging`)
3. Third-party packages (`groq`, `chromadb`, `sentence_transformers`, `gradio`)
4. Local `pipeline.*` imports

**Example from `generator.py`:**
```python
from __future__ import annotations

import json
import os
import re
import time
from pathlib import Path

from groq import Groq

from pipeline.intent_router import classify_intent
from pipeline.nli_scorer import score_faithfulness
from pipeline.retriever import retrieve
from pipeline.session_state import SessionState
```

**Path Aliases:**
- None; `sys.path.insert(0, str(ROOT))` used in `eval/evaluate.py` to resolve `pipeline.*` from the project root

## Section Separators

All pipeline modules use dashed comment banners to divide major sections:

```python
# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

# ---------------------------------------------------------------------------
# Self-test
# ---------------------------------------------------------------------------
```

`app.py` uses a different style with Unicode box-drawing:
```python
# ── Constants ─────────────────────────────────────────────────────────────────
# ── Server-global singletons ──────────────────────────────────────────────────
```

## Error Handling

**Strategy:** Broad `except Exception as exc:` at every public boundary, converting failures to safe fallback values or JSON error payloads.

**Patterns:**
- Pipeline modules return structured fallback dicts rather than propagating exceptions:
  ```python
  # From intent_router.py
  def _fallback(reason: str = "parse failure fallback") -> dict:
      return {"intent": "PERSONAL", "confidence": 0.5, "reasoning": reason, "latency_ms": 0}
  ```
- All Gradio bridge handlers in `app.py` follow the same pattern: try/except with `logger.exception(...)` and a JSON error body:
  ```python
  except Exception as exc:
      logger.exception("generate_response error")
      return json.dumps({"response": f"Error: {str(exc)[:160]}", "error": str(exc), ...}), session
  ```
- Optional heavy imports (mediapipe, opencv) wrapped in `try/except ImportError` blocks; availability guarded at call sites:
  ```python
  # From gesture_detector.py
  try:
      import cv2
      _CV2_AVAILABLE = True
  except ImportError:
      cv2 = None  # type: ignore[assignment]
      _CV2_AVAILABLE = False
  ```
- Rate limit retries use a dedicated `_groq_call_with_retry` helper in `ingestion.py` with exponential back-off on `RateLimitError`
- File I/O fallbacks: `shutil.rmtree(tmpdir, ignore_errors=True)` in `upload_handler`, `pass` blocks in ChromaDB collection management

## Logging

**Framework:** Python's `logging` module, module-level logger in every file:
```python
logger = logging.getLogger(__name__)
```

**Patterns:**
- `logger.warning(...)` for recoverable errors and startup failures
- `logger.exception(...)` at bridge handler catch sites (logs full traceback)
- `logger.info(...)` for lifecycle events in `GestureDetector` (start/stop)
- `logger.debug(...)` for per-iteration detail (fps calibration, prior updates)
- Direct `print(...)` used for startup console messages (model loading, indexing progress) — not routed through logging

## Docstrings

**Style:** Google-style docstrings with explicit `Args:` and `Returns:` sections for all public functions:
```python
def retrieve(query: str, persona_name: str, session_priors: dict | None = None,
             top_k: int = 5, use_reranker: bool = True) -> list[dict]:
    """Dense retrieval with optional cross-encoder reranking.

    Args:
        query:          User's query string.
        persona_name:   Display name (e.g. "Alex Carter") or file key ...
        session_priors: ``{bucket: weight}`` multipliers applied to dense scores ...
        top_k:          Candidates per bucket before reranking.
        use_reranker:   When False, skip cross-encoder ...

    Returns:
        Up to 3 dicts, each with:
          id, bucket, text, dense_score, cross_encoder_score, source_file
    """
```

**Module docstrings:** Every Python module has a multi-line docstring at the top explaining its role in the pipeline. Example from `generator.py`:
```
"""Main orchestration function for Multimodal AAC response generation.

Pipeline steps per call:
  1. Load persona profile from personas/{persona_name}.json
  ...
"""
```

**Private helpers:** Single-line docstrings or inline comments for simple helpers.

## Type Annotations

**Pattern:** Used consistently for public function signatures; `from __future__ import annotations` allows forward references and the newer union syntax on Python 3.9:

```python
def classify_intent(query: str, persona_condition: str = "") -> dict:
def ingest_documents(file_paths: list[str], persona_name_override: str | None = None,
                     progress_callback: Callable[[str], None] | None = None) -> dict:
def generate_response(query: str, persona_name: str, cue_event: str,
                      session_state: SessionState, use_reranker: bool = True) -> dict:
```

**Return types:** All public pipeline functions return `dict` (untyped — no TypedDict). List items are annotated as `list[dict]`.

## Function Design

**Size:** Functions kept to single responsibility; helper functions extracted when logic exceeds ~20 lines.

**Parameters:** Keyword-only arguments avoided; all parameters are positional with defaults. Functions with many parameters use clear naming rather than config objects.

**Return Values:**
- All pipeline functions return plain `dict` with consistent documented keys
- Gradio bridge handlers always return `tuple[str, SessionState]`
- Private helpers return simple primitives (`str`, `float`, `bool`, `list`)

## Module Design

**Exports:** `pipeline/__init__.py` re-exports all six public symbols explicitly:
```python
from .intent_router import classify_intent
from .retriever import retrieve
...
__all__ = ["classify_intent", "retrieve", "generate_response", ...]
```

**Singletons:** ML models are loaded at module import time as module-level globals in `retriever.py` and `nli_scorer.py`:
```python
_BIENCODER: SentenceTransformer = SentenceTransformer("all-MiniLM-L6-v2")
_CROSSENCODER: CrossEncoder = CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2")
_NLI: CrossEncoder = CrossEncoder("cross-encoder/nli-deberta-v3-small")
```

**Self-tests:** Every pipeline module includes a `if __name__ == "__main__":` block with standalone integration tests that can be run directly. These are not pytest tests — they are exploratory/verification scripts.

---

*Convention analysis: 2026-04-30*
