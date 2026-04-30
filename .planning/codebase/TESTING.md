# Testing Patterns

**Analysis Date:** 2026-04-30

## Test Framework

**Runner:**
- None — no pytest, unittest, or other test framework is installed or configured
- No `pytest.ini`, `setup.cfg`, `pyproject.toml`, or `conftest.py` found anywhere in the project

**Assertion Library:**
- None — no formal assertions

**Run Commands:**
```bash
# No test runner exists. The equivalent "tests" are module self-tests:
python pipeline/intent_router.py       # runs intent routing smoke test
python pipeline/retriever.py           # runs retrieval + TF-IDF ablation
python pipeline/generator.py           # runs 5-turn generation sequence
python pipeline/session_state.py       # runs prior update + history tests
python pipeline/nli_scorer.py          # runs faithfulness scoring cases
python pipeline/gesture_detector.py    # runs live camera detection for 30s
python pipeline/ingestion.py           # runs full ingestion pipeline on sample text

# Evaluation suite (not a test runner — produces paper metrics):
python eval/evaluate.py --persona alex_carter
python eval/evaluate.py --all
python eval/evaluate.py --ablation
```

## Test File Organization

**Location:**
- No dedicated test directory exists
- Verification code lives in `if __name__ == "__main__":` blocks at the bottom of each module
- The evaluation suite at `eval/evaluate.py` functions as a metrics harness rather than a pass/fail test suite

**Naming:**
- No `test_*.py` or `*_test.py` files exist anywhere in the project

**Structure:**
```
Multimodal AAC Implementation/
├── pipeline/
│   ├── intent_router.py      # contains self-test at bottom
│   ├── retriever.py          # contains self-test at bottom
│   ├── generator.py          # contains self-test at bottom
│   ├── session_state.py      # contains self-test at bottom
│   ├── nli_scorer.py         # contains self-test at bottom
│   ├── gesture_detector.py   # contains self-test at bottom
│   └── ingestion.py          # contains self-test at bottom
└── eval/
    └── evaluate.py           # metrics harness (not a test suite)
Milestone2/
└── AAC_Milestone2_Baseline.ipynb  # Jupyter notebook with inline evaluation cells
```

## Self-Test Structure

Each pipeline module follows this pattern at the bottom:

```python
# ---------------------------------------------------------------------------
# Self-test
# ---------------------------------------------------------------------------

if __name__ == "__main__":
    # Hard-coded test cases with expected labels (not asserted)
    TEST_QUERIES = [
        ("OPEN_DOMAIN (expect)", "What is ALS and how does it progress over time?"),
        ("PERSONAL   (expect)",  "How does he feel about his sister Rachel?"),
        ...
    ]
    for label, query in TEST_QUERIES:
        result = classify_intent(query, persona_condition=CONDITION)
        print(f"[{label}]")
        print(f"  → intent: {result['intent']:<12}  conf={result['confidence']:.2f}")
```

Key characteristics:
- Expected values are human-readable labels embedded in strings (e.g. `"OPEN_DOMAIN (expect)"`)
- No `assert` statements — results are printed and visually inspected
- Tests run against live APIs (Groq, Anthropic) — require valid env vars
- Tests are not isolated; `retriever.py` self-test calls `index_persona("alex_carter")` against the real ChromaDB

## Mocking

**Framework:** None — no mock library used.

**Patterns:**
- No mocking is used anywhere in the project
- Integration tests hit real external services (Groq LLM API, Anthropic API, ChromaDB on disk)
- Fallback behavior for missing API keys is tested implicitly (functions degrade gracefully, return template responses)

**What is tested without mocks:**
- `ingestion.py` self-test creates actual temp files and runs the full Groq classify pipeline
- `generator.py` self-test exercises the full pipeline: ChromaDB retrieval → Groq intent classification → Groq generation → NLI scoring

## Fixtures and Factories

**Test Data:**
- No factory functions or fixture files
- Hard-coded inline strings in each self-test:

```python
# From ingestion.py self-test
SHORT_TEXT = """\
Eleanor Torres has been using AAC devices since she was diagnosed with cerebral palsy
at age three. Now 28, she uses a head-switch scanning system ...
"""

# From nli_scorer.py self-test
TEST_CASES = [
    {
        "label":    "Well-grounded response",
        "response": "Alex used to be a marathon runner before his ALS diagnosis. ...",
        "evidence": ["Alex used to be a marathon runner before the diagnosis, ..."],
    },
    ...
]
```

**Baseline data (Milestone 2):**
- `Milestone2/data/all_memories.json` — 75 synthetic memory entries (25 per persona)
- `Milestone2/data/eval_queries.json` — 60 eval queries (20 per persona) with `intent`, `bucket`, and `expected_keywords` labels
- `Milestone2/data/profile_aac_user_0{1,2,3}.json` — persona profile snapshots

**Persona fixtures (live implementation):**
- `Multimodal AAC Implementation/personas/alex_carter.json`
- `Multimodal AAC Implementation/personas/maria_santos.json`
- `Multimodal AAC Implementation/personas/jamie_park.json`

## Coverage

**Requirements:** None enforced — no coverage tooling installed or configured.

**View Coverage:**
```bash
# Not available — no coverage tooling
```

**Estimated coverage by module:**
- `session_state.py`: Highest — self-test exercises priors (accept/reject/floor/ceiling), history window, adjacency, serialization
- `nli_scorer.py`: Good — self-test covers well-grounded, partially grounded, fully hallucinated, and edge cases (empty response, no evidence)
- `intent_router.py`: Good — self-test covers all three intent classes plus an ambiguous case; keyword pre-filter branch covered
- `retriever.py`: Partial — self-test covers dense + cross-encoder retrieval and TF-IDF ablation; `index_persona` idempotency tested implicitly
- `generator.py`: Partial — 5 sequential turns cover PERSONAL, CONTEXTUAL, OPEN_DOMAIN routing; no negative/error paths tested
- `ingestion.py`: Partial — self-test runs full pipeline on 3 text files; error/retry paths not tested
- `gesture_detector.py`: Not covered in automated sense — self-test requires real webcam hardware
- `app.py`: Not tested — UI/Gradio layer has no tests
- `eval/evaluate.py`: Used as the metrics harness itself; not tested

## Test Types

**Unit Tests:**
- Not present as a formal category
- Closest equivalent: `session_state.py` self-test for the `SessionState` class logic (no external dependencies, pure Python)

**Integration Tests:**
- The `if __name__ == "__main__":` blocks in each pipeline module function as end-to-end integration tests
- All require real infrastructure: Groq API key in `GROQ_API_KEY`, ChromaDB on disk, and persona JSONs in `personas/`

**E2E Tests:**
- The evaluation suite `eval/evaluate.py` is the closest to an E2E test: it drives the full pipeline from `classify_intent` through `generate_response` and `score_faithfulness`, then aggregates metrics
- The Milestone 2 Jupyter notebook `Milestone2/AAC_Milestone2_Baseline.ipynb` is an E2E walkthrough of the baseline system with live outputs committed

**Ablation / Paper Metrics:**
- `eval/evaluate.py` implements five metrics: Intent Accuracy, Retrieval P@3, Bucket Hit Rate, Faithfulness (NLI), P95 Latency
- Three retrieval methods compared in the ablation table: TF-IDF baseline, dense-only, dense + cross-encoder reranker
- Results saved to `eval/results_phase3.json`

## Common Patterns

**Async Testing:**
- Not applicable — no async test framework; async code exists only in JavaScript (`app.py` template)

**Error Testing:**
```python
# Pattern: run function, visually inspect output. No assert.
empty_resp = score_faithfulness("", ["some evidence"])
print(f"Empty response → faithfulness={empty_resp['faithfulness_score']:.2f}")

no_evidence = score_faithfulness("Alex ran a marathon.", [])
print(f"No evidence → hallucination_rate={no_evidence['hallucination_rate']:.2f}")
```

**Latency Measurement:**
```python
# Used in eval/evaluate.py and individual self-tests
import time
t0 = time.perf_counter()
result = generate_response(...)
latency_ms = int((time.perf_counter() - t0) * 1000)
```

**Expected-vs-actual alignment:**
```python
# Milestone 2 notebook pattern — compare predicted to ground-truth by printing
for q, expected in tests:
    r = router.route(q)
    mark = "OK" if r["intent"] == expected else "WRONG"
    print(f"  [{mark}] {r['intent']:12s} conf={r['confidence']:.2f} | {q}")
```

## Adding Tests

Since no test framework exists, the recommended approach to add a formal test suite would be:

1. Install pytest: add `pytest` to `requirements.txt`
2. Create `tests/` directory at the project root (alongside `pipeline/` and `eval/`)
3. Unit tests for `SessionState` (pure Python, no I/O) are the easiest starting point — `session_state.py` self-test code can be directly converted to pytest functions
4. Use `pytest-mock` or `unittest.mock` to isolate Groq API calls in `intent_router.py` and `generator.py`
5. ChromaDB can be pointed at a temp directory via `tmp_path` fixture for retriever tests

---

*Testing analysis: 2026-04-30*
