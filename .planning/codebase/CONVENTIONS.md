# Coding Conventions
_Last updated: 2026-04-30_

## Naming Patterns

**Files:**
- Module files use `snake_case.py` (e.g., `intent_router.py`, `session_state.py`, `nli_scorer.py`)
- The entry-point script uses a short single-word name: `app.py`
- Evaluation scripts placed under `eval/` use a descriptive noun: `evaluate.py`
- Utility scripts at the repo root use verb-noun format: `render_acl_docx.py`, `render_proposal_pdf.py`

**Functions:**
- Public functions: `snake_case` verbs (e.g., `classify_intent`, `generate_response`, `score_faithfulness`, `ingest_documents`)
- Private helpers: prefixed with a single underscore (e.g., `_groq_client`, `_load_persona`, `_strip_fences`, `_bucket_hint`)
- Dunder/magic methods use standard Python convention (`__repr__`, `__init__`)

**Variables and Constants:**
- Module-level constants: `UPPER_SNAKE_CASE` (e.g., `BUCKETS`, `CHUNK_TOKENS`, `OVERLAP_TOKENS`, `PERSONAS_DIR`)
- Private module-level singletons: `_UPPER_SNAKE_CASE` (e.g., `_BIENCODER`, `_CROSSENCODER`, `_NLI`, `_CHROMA`)
- Local variables: `snake_case`
- Tuning/threshold constants prefixed with `_` (e.g., `_PRIOR_ACCEPT_DELTA`, `_ENTAIL_THRESHOLD`, `_CUE_HOLD_SECS`)

**Classes:**
- PascalCase (e.g., `SessionState`, `GestureDetector`)

**Type Annotations:**
- All public function signatures are fully annotated using Python built-in generics (`list[dict]`, `dict[str, float]`, `tuple[str, str]`)
- `from __future__ import annotations` appears in every pipeline module for deferred evaluation
- Optional types use `X | None` syntax (Python 3.10+ style), not `Optional[X]`

## Code Style

**Formatting:**
- No auto-formatter config file detected (no `.prettierrc`, `pyproject.toml`, `.black`, or `ruff.toml`)
- Indentation: 4 spaces throughout
- Line length: generally kept under 100 characters; longer lines appear in string templates
- Trailing commas used consistently in multi-line data structures

**Linting:**
- No `.flake8`, `setup.cfg`, or `pylintrc` found
- Style is internally consistent without tooling enforcement

**Spacing Conventions:**
- Aligned assignment operators in related variable blocks (e.g., `_PRIOR_ACCEPT_DELTA  = 0.10` vs `_PRIOR_REJECT_DELTA  = 0.05`)
- Section separators use comment dashes with labels:
  ```python
  # ---------------------------------------------------------------------------
  # Constants
  # ---------------------------------------------------------------------------
  ```
  and:
  ```python
  # ── Section name ────────────────────────────────────────────────────────────
  ```
  Both styles coexist (the `──` style is used in `app.py` and longer files).

## Import Organization

**Order (followed consistently):**
1. `from __future__ import annotations` (always first when present)
2. Standard library imports (alphabetical within group)
3. Third-party imports (e.g., `gradio`, `groq`, `chromadb`, `sentence_transformers`)
4. Local package imports (`from pipeline.xxx import yyy`)

**Path Aliases:** None used. Absolute package imports relative to project root.

**Lazy Imports:**
- Heavy optional dependencies (`cv2`, `mediapipe`) are imported inside `try/except` at module level in `gesture_detector.py` and assigned to `None` if unavailable
- `sklearn` and `numpy` are imported at call-site in `retriever.py`'s `retrieve_tfidf` to avoid load overhead when not used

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

## Docstrings

**Module-level docstrings:**
Every module has a multi-line module docstring immediately following the shebang/encoding line. These describe:
- Overall purpose of the module
- Key design decisions or pipeline steps
- Any notable format compatibility notes (legacy vs. new)

**Function docstrings:**
- Google-style docstrings with explicit `Args:` and `Returns:` sections for all public functions
- Private helpers use one-line or short docstrings
- `Returns:` sections show the exact dict schema when a function returns a dict (see `generate_response` in `generator.py`, `score_faithfulness` in `nli_scorer.py`)

**Example:**
```python
def classify_intent(query: str, persona_condition: str = "") -> dict:
    """Classify a partner query into PERSONAL, CONTEXTUAL, or OPEN_DOMAIN.

    Args:
        query:             The partner's raw query string.
        persona_condition: The AAC user's medical condition string ...

    Returns:
        {
            "intent":     "PERSONAL" | "CONTEXTUAL" | "OPEN_DOMAIN",
            "confidence": float in [0, 1],
            ...
        }
    """
```

## Error Handling

**Strategy: Broad except with logging + graceful degradation**

All public-facing bridge handlers in `app.py` follow this pattern:
```python
try:
    # main logic
    return result, session
except Exception as exc:
    logger.exception("handler_name error")
    return json.dumps({"error": str(exc), ...}), session
```

**Pipeline-internal error handling:**
- `intent_router.classify_intent` returns a `_fallback()` dict on any parse or API error rather than raising
- `retriever._query_bucket` catches all exceptions and returns `[]`
- `nli_scorer` and `ingestion` propagate exceptions upward to callers, who catch with bare `except Exception`
- `gesture_detector` wraps every runtime error in the capture loop to prevent crashing the main app

**Specific patterns:**
- `FileNotFoundError` is raised and propagated for missing persona JSON files
- `EnvironmentError` is raised when `GROQ_API_KEY` is not set (consistent across all three files that need it: `generator.py`, `intent_router.py`, `ingestion.py`)
- `ValueError` is raised for unsupported file types in `ingestion.py`
- Rate-limit retries implemented via explicit `_groq_call_with_retry` wrapper in `ingestion.py`

## Logging

**Framework:** Python standard library `logging`

**Setup:**
```python
import logging
logger = logging.getLogger(__name__)
```
Every module that logs uses `__name__` as the logger name. No global `basicConfig` in the library code (only in `__main__` self-tests).

**Log levels used:**
- `logger.warning(...)` — non-fatal failures (index errors, API errors, unknown buckets)
- `logger.debug(...)` — state transitions (prior updates, persona switches, history resets) in `session_state.py`
- `logger.exception(...)` — unexpected exceptions caught in Gradio bridge handlers (includes traceback)

**Example:**
```python
logger.warning("accept_response: unknown bucket %r — no-op", bucket)
logger.debug("accept  bucket=%-15s  %.2f → %.2f", bucket, old, self.bucket_priors[bucket])
logger.exception("generate_response error")
```

## Comment Style

**Inline comments:**
- Used sparingly to explain non-obvious logic (e.g., sigmoid normalization, cosine distance conversion, label order for NLI model)
- Always preceded by a blank comment line when long

**Section headers:**
- Two styles coexist; `──` style is more recent:
  ```python
  # ── Step 1: load persona ─────────────────────────────────────────
  ```
  ```python
  # ---------------------------------------------------------------------------
  # Public API
  # ---------------------------------------------------------------------------
  ```

**Magic strings explained in comments:**
- Landmark indices, model label order, and threshold values always have an explanatory comment alongside the constant definition

## Module Design

**Exports:**
- `pipeline/__init__.py` explicitly re-exports all public symbols via `__all__`
- Individual modules expose one primary public function or class; helpers are prefixed with `_`

**Self-tests:**
- Every pipeline module has a `if __name__ == "__main__":` block that serves as an integration self-test
- These are not pytest tests — they are standalone scripts that call live APIs and print results
- They are well-structured with separator lines and formatted output tables

**Singleton pattern:**
- ML models (`_BIENCODER`, `_CROSSENCODER`, `_NLI`, `_CHROMA`) are loaded at module import time to avoid repeated loading costs
- The Groq client is instantiated per-call via `_groq_client()`, not as a global singleton
