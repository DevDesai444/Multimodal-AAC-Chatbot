# Testing
<!-- last_mapped_commit: 2026-04-30 -->

## Summary

No automated test framework is configured. Testing is done through manual self-test blocks, a CLI evaluation harness, and Jupyter notebooks.

## Testing Approaches

### 1. Module Self-Tests (`if __name__ == "__main__"`)

Every pipeline module contains a manual integration test block that prints results to stdout. Run individually:

```bash
python pipeline/retriever.py
python pipeline/generator.py
python pipeline/intent_router.py
python pipeline/nli_scorer.py
python pipeline/session_state.py
python pipeline/gesture_detector.py
python pipeline/ingestion.py
```

These are not collected by any test runner — purely manual smoke tests.

### 2. Evaluation Harness (`eval/evaluate.py`)

Located at `Multimodal AAC Implementation/eval/evaluate.py`. CLI tool that measures five metrics against persona JSONs containing `evaluation_queries`:

| Metric | Description |
|--------|-------------|
| Intent Accuracy | Predicted intent vs. ground-truth labels |
| Retrieval P@3 | Keyword hit in top-3 retrieved docs |
| Bucket Hit Rate | Top-1 doc from correct bucket |
| Faithfulness | NLI score via `score_faithfulness` |
| P95 Latency | Wall-clock `generate_response` timing |

Also runs an **ablation table** comparing:
- TF-IDF retrieval
- Dense retrieval
- Dense + Reranker

### 3. Milestone Notebook (`Milestone2/AAC_Milestone2_Baseline.ipynb`)

Jupyter notebook used for milestone-2 baseline experiments and exploratory evaluation.

## What's Missing

- No pytest / unittest / any test runner
- No `pytest.ini`, `setup.cfg`, or `pyproject.toml` config
- No mocking framework
- No fixtures directory
- No coverage configuration
- No CI/CD pipeline to run tests automatically

## Recommendations

The natural entry point for automated testing is `pytest` with the existing `evaluation_queries` in persona JSONs as test fixtures. The `eval/evaluate.py` harness is already structured to be wrapped as parametrized tests.
