# Testing Patterns
_Last updated: 2026-04-30_

## Test Framework

**Runner:** None configured. No `pytest.ini`, `setup.cfg`, `pyproject.toml`, `tox.ini`, or `vitest.config` was found in the project.

**Assertion Library:** Not applicable — no formal test suite exists.

**Run Commands:** No `test` or `pytest` command is available. The only runnable checks are the per-module self-tests described below.

## Test File Locations and Naming

**Formal test files:** Zero. No files matching `test_*.py` or `*_test.py` exist anywhere in the project.

**Informal self-test scripts:** Each pipeline module contains a `if __name__ == "__main__":` block that runs a manual integration check against live APIs and real data. These are the only executable "tests" present:

| File | Self-test scope |
|------|----------------|
| `Multimodal AAC Implementation/pipeline/generator.py` | 5 sequential multi-turn generations using `alex_carter` persona; prints intent, bucket, evidence, latency, faithfulness |
| `Multimodal AAC Implementation/pipeline/intent_router.py` | 10 labelled queries (4 OPEN_DOMAIN, 3 PERSONAL, 2 CONTEXTUAL, 1 ambiguous); prints predicted vs. expected intent |
| `Multimodal AAC Implementation/pipeline/retriever.py` | Indexes `alex_carter`, runs 5 queries with dense + cross-encoder; ablation comparison of dense-only vs. reranked vs. TF-IDF |
| `Multimodal AAC Implementation/pipeline/nli_scorer.py` | 3 response/evidence pairs (well-grounded, partially grounded, hallucinated); prints per-sentence entailment verdicts |
| `Multimodal AAC Implementation/pipeline/session_state.py` | Accept/reject prior updates, ceiling/floor clamping, adjacency soft-boost, history windowing, `to_dict` serialisation |
| `Multimodal AAC Implementation/pipeline/ingestion.py` | Full ingest pipeline on 3 in-memory temp files; prints chunk count, bucket distribution, extracted profile |

**Running a self-test (example):**
```bash
cd "Multimodal AAC Implementation"
GROQ_API_KEY=<key> python pipeline/intent_router.py
GROQ_API_KEY=<key> python pipeline/generator.py
python pipeline/session_state.py     # no API key required
python pipeline/nli_scorer.py        # no API key required (uses local model)
```

## Evaluation Suite

The project contains a formal **evaluation script** at `Multimodal AAC Implementation/eval/evaluate.py`. This is closer to a benchmark harness than a unit test suite — it produces quantitative metrics but does not use assertions.

**Metrics computed:**
1. Intent Accuracy — `classify_intent()` vs. ground-truth labels in persona JSONs
2. Retrieval P@3 — whether top-3 docs contain an expected keyword
3. Bucket Hit Rate — whether top-1 doc is from the expected bucket
4. Faithfulness Score — average NLI entailment rate across PERSONAL query generations
5. P95 Latency — wall-clock time percentile over all queries

**Ablation table:** Compares TF-IDF baseline vs. dense-only vs. dense + cross-encoder reranker.

**CLI usage:**
```bash
cd "Multimodal AAC Implementation"
python eval/evaluate.py --persona alex_carter   # single persona
python eval/evaluate.py --all                   # all personas + averages
python eval/evaluate.py --ablation              # ablation table only
```

**Output:** Results are printed as formatted tables and saved to `eval/results_phase3.json`.

**Prerequisite:** Persona JSON files must include an `evaluation_queries` field (list of dicts with `query`, `intent`, `bucket`, and `expected_keywords` keys). This field is not present in the base persona JSONs checked into the repo; it must be added separately.

## Test Types Present

**Unit tests:** None.

**Integration tests:** None formal. The self-test scripts in each `__main__` block exercise full end-to-end paths through live models and APIs.

**E2E tests:** None. The Gradio UI (`app.py`) has no automated browser or UI tests.

**Benchmark/evaluation:** One script — `eval/evaluate.py` — measures NLP pipeline quality metrics.

## Test Coverage Estimate

**Estimated coverage: ~0% via formal test tooling.**

The following components have self-test coverage only (manual, not automated):
- `pipeline/intent_router.py` — good coverage of happy path and edge cases via `__main__`
- `pipeline/retriever.py` — good coverage of indexing, dense retrieval, reranking, TF-IDF baseline
- `pipeline/nli_scorer.py` — good coverage of grounded, partial, and hallucinated responses
- `pipeline/session_state.py` — thorough coverage of prior math, adjacency, windowing, serialisation
- `pipeline/ingestion.py` — full pipeline covered by `__main__` self-test

The following components have no test coverage at all:
- `pipeline/gesture_detector.py` — no test; requires live camera and MediaPipe
- `pipeline/summarizer.py` — no test; requires live Anthropic API
- `app.py` — no test; Gradio UI bridge handlers untested
- `pipeline/generator.py` `_build_prompts` — prompt assembly logic untested in isolation
- `pipeline/__init__.py` — trivial re-export, but not verified

## What Should Be Tested (Gaps)

**High priority — pure logic, no external deps:**

1. **`session_state.py` — `SessionState` class** (`pipeline/session_state.py`)
   - All methods already exercised by `__main__`; trivial to convert to pytest
   - No API calls, no I/O — pure Python
   - Risk: prior update math is business-critical; a regression would silently corrupt conversation routing

2. **`nli_scorer.py` — `_softmax`, `_split_sentences`** (`pipeline/nli_scorer.py`)
   - Pure functions with no side effects; easy to unit test
   - Risk: sentence-splitting edge cases (abbreviations, empty strings) could cause index errors

3. **`retriever.py` — `_bucket_hint`, `_sigmoid`, `_to_key`, `_collection_name`** (`pipeline/retriever.py`)
   - All pure utility functions; no model or DB required
   - Risk: key normalization bugs would silently route to wrong ChromaDB collections

4. **`ingestion.py` — `chunk_text`, `_sanitize_name`, `_bucket_distribution`** (`pipeline/ingestion.py`)
   - Chunking math (300 tokens, 50 overlap) is correctness-critical; regression would corrupt vector store
   - `_sanitize_name` handles special characters — edge cases are untested

5. **`intent_router.py` — `_strip_fences`, `_fallback`, keyword pre-filter** (`pipeline/intent_router.py`)
   - Contextual phrase matching is pure string logic — unit-testable without an API key

**Medium priority — requires mocking:**

6. **`generator.py` — `_build_prompts`, `_format_evidence`, `_format_history`** (`pipeline/generator.py`)
   - Prompt assembly functions are pure; they can be tested with fixture dicts without calling Groq

7. **`app.py` — bridge handlers** (`Multimodal AAC Implementation/app.py`)
   - `generate_response`, `accept_reject_handler`, `persona_switch_handler` all have clear I/O contracts
   - Could be tested by mocking `_pipeline_generate` and `_gesture_detector`

**Lower priority:**

8. **`retriever.py` — `index_persona`, `retrieve`** — requires mocking ChromaDB and sentence-transformers
9. **`ingestion.py` — `classify_chunks`, `extract_profile`** — requires mocking Groq API responses

## Recommended Test Setup (If Adopted)

```bash
pip install pytest pytest-mock
```

**Suggested directory layout:**
```
Multimodal AAC Implementation/
├── tests/
│   ├── __init__.py
│   ├── test_session_state.py     # pure Python — no mocks needed
│   ├── test_nli_scorer_utils.py  # _softmax, _split_sentences
│   ├── test_retriever_utils.py   # _bucket_hint, _sigmoid, _to_key
│   ├── test_ingestion_utils.py   # chunk_text, _sanitize_name
│   ├── test_intent_utils.py      # _strip_fences, keyword filter
│   └── test_generator_prompts.py # _build_prompts, _format_*
```

**Run command once set up:**
```bash
cd "Multimodal AAC Implementation"
pytest tests/ -v
pytest tests/ --tb=short --no-header
```
