# Code Conventions
<!-- last_mapped_commit: 2026-04-30 -->

## Naming

| Element | Convention | Example |
|---------|-----------|---------|
| Files | `snake_case.py` | `intent_router.py`, `session_state.py`, `gesture_detector.py` |
| Private helpers | `_` prefix | `_groq_client`, `_classify_batch`, `_to_key`, `_strip_fences` |
| Public constants | `UPPER_SNAKE_CASE` | `BUCKETS`, `PERSONAS_DIR` |
| Private constants | `_UPPER_SNAKE_CASE` | `_GROQ_MODEL`, `_PRIOR_MAX` |
| Classes | `PascalCase` | `SessionState`, `GestureDetector` |

## Code Style

- `from __future__ import annotations` in all pipeline files
- 4-space indent throughout
- Section dividers: 75-dash lines with title comment
- Column-aligned related assignments for readability
- `@functools.lru_cache(maxsize=1)` lazy singleton pattern used in every module that loads an AI model or API client

## Error Handling

| Context | Pattern |
|---------|---------|
| Gradio bridge handlers | Full-body `try/except Exception` → structured JSON error response |
| LLM calls | `_fallback()` returns safe default dict: `{"intent": "PERSONAL", "confidence": 0.5}` |
| Retrieval | Silent return `[]` from `_query_bucket` on error |
| Optional deps | `try/except ImportError` with `cv2 = None  # type: ignore[assignment]` |

## Logging

- `logger = logging.getLogger(__name__)` at module level in every file
- `%s` format strings (not f-strings) in all logger calls
- All messages include `[module_name]` bracket prefix: `"[retriever] query failed col=%s: %s"`

## Module Design

- `pipeline/__init__.py` is a barrel file with explicit `__all__`
- Every module has an `if __name__ == "__main__":` self-test block (manual integration test)
- No circular imports — modules depend only on lower-level pipeline modules

## Import Order

Standard library → third-party → local, each group separated by a blank line. Consistent with PEP 8.

## Type Annotations

- `from __future__ import annotations` enables deferred evaluation
- Function signatures annotated; internal variables generally unannotated
- `# type: ignore[assignment]` used for optional-dependency stubs
