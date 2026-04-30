# Codebase Concerns
<!-- last_mapped: 2026-04-30 -->

## Tech Debt

| # | Location | Issue | Severity |
|---|----------|-------|----------|
| TD-1 | `generator.py`, `intent_router.py`, `ingestion.py` | `_groq_client()` re-instantiated on every call — no singleton reuse | Medium |
| TD-2 | `retriever.py:113-127` | `alex_carter.json` carries both `sample_evidence` (legacy) and `memory_corpus` (new), forcing permanent dual-format support | Medium |
| TD-3 | `ingestion.py:178` | `import re as _re` inside function body despite `re` already imported at module level | Low |
| TD-4 | `generator.py:54`, `retriever.py:85` | `_to_key()` duplicated independently in two files | Low |
| TD-5 | `app.py:386-1372` | Entire frontend (~900 lines of HTML/CSS/JS) embedded as a raw string with fragile `.replace()` templating | High |

## Known Bugs

| # | Location | Bug | Impact |
|---|----------|-----|--------|
| BUG-1 | `app.py:1002-1003` | `latencyP95` in JS is a running maximum, not a true 95th percentile | Low |
| BUG-2 | `app.py` (startup banner) | Banner never hides if Gradio bridge is slow to register textareas | Low |
| BUG-3 | `app.py:779-785` | Camera gesture cycle is a dummy 4-second rotation, not real detector output | Medium |
| BUG-4 | `pipeline/_classify_batch` | Batch fallback silently classifies all chunks as `preferences` on JSON parse failures | High |

## Security

| # | Location | Issue | Risk |
|---|----------|-------|------|
| SEC-1 | `app.py` | Gradio bound to `0.0.0.0:7860` with no authentication | High |
| SEC-2 | Project root | No `.env.example`; missing keys surface as cryptic `EnvironmentError` at runtime | Medium |
| SEC-3 | Upload handler | No file size limit or MIME validation | Medium |
| SEC-4 | Persona storage | Persona JSON overwrites without collision check or user warning | Low |

## Performance

| # | Location | Issue | Impact |
|---|----------|-------|--------|
| PERF-1 | Pipeline modules | 3 ML models load at module import time, blocking startup | High |
| PERF-2 | `retriever.py` | `retrieve_tfidf()` rebuilds full TF-IDF matrix from scratch on every call | High |
| PERF-3 | `ingestion.py` | Upload/ingestion blocks the Gradio event loop; includes `time.sleep(3)` per batch | High |
| PERF-4 | Evaluation pipeline | NLI faithfulness scoring is O(sentences × evidence_docs) per turn | Medium |

## Fragile Areas

- Frontend templating via string `.replace()` in `app.py` is brittle — any variable name collision will silently corrupt output
- Dual-format persona JSON requires every reader to handle both schemas indefinitely
- Hardcoded `chroma_db/` path with no config override makes multi-environment deployment fragile
- Silent fallback classification in `_classify_batch` makes failures invisible in production logs

## Scaling Limits

- Single-process Gradio server — no horizontal scaling path
- TF-IDF in-memory rebuild does not scale beyond a few hundred documents
- ChromaDB local disk store — no cloud/distributed option configured

## Dependencies at Risk

- Groq API dependency with no fallback provider; any API outage halts the system
- `sentence-transformers` model pinned implicitly — version drift could change embedding space
- Gradio version not pinned in `requirements.txt` — breaking changes possible on upgrade

## Missing Features (noted in proposal but not yet implemented)

- Real gesture recognition (camera input is currently a stub)
- Multimodal input fusion beyond basic image captioning
- User authentication and session isolation
- Evaluation harness for automated regression testing

## Test Coverage Gaps

- No unit tests for pipeline components (`generator.py`, `retriever.py`, `intent_router.py`)
- No integration tests for end-to-end dialogue flows
- Milestone2 notebook contains ad-hoc evaluation cells but no reproducible test suite
- No CI/CD configuration — all testing is manual

---
*Last mapped: 2026-04-30*
