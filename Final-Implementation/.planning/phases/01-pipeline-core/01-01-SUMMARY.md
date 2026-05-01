---
phase: 01-pipeline-core
plan: 01
subsystem: scaffold
tags: [scaffold, config, types, data-loader, llm-client]
requires: []
provides:
  - "pipeline package boundary with respond() symbol (lazy-imports orchestrator)"
  - "pipeline.config with all 19 Phase 1 tunables (K, EVIDENCE_FLOOR, T, model names, ...)"
  - "pipeline.types RespondResult / EvidenceItem / IntentClass TypedDicts"
  - "pipeline.data_loader load_profile / load_memories / load_eval_queries"
  - "pipeline.llm_client chat_completion (Groq wrapper + outputs/run.log JSONL writer)"
  - "data/*.json bit-identical mirror of Milestone2/data/"
  - "requirements.txt with 8 ranged pins"
  - ".env.example documenting GROQ_API_KEY"
  - ".gitignore protecting .env, chroma_db, run.log"
affects: []
tech_stack:
  added:
    - "chromadb >=0.5,<1.0 (vector store, used by Plan 02)"
    - "sentence-transformers >=2.7,<4.0 (embedder + cross-encoder, Plans 02 / 03)"
    - "groq >=0.11,<1.0 (LLM client, this plan + Plans 04 / 05)"
    - "python-dotenv >=1.0,<2.0 (env loading, this plan)"
    - "numpy >=1.26,<3.0"
    - "pandas >=2.0,<3.0"
    - "scikit-learn >=1.3,<2.0 (TF-IDF fallback router, Plan 04)"
    - "pytest >=8.0,<9.0 (smoke tests, Plan 05)"
  patterns:
    - "Lazy-import pattern for the respond() entry point so pipeline/__init__.py imports cleanly before orchestrator.py exists"
    - "Lazy-init pattern for the Groq client so module import never makes a network call and never trips on missing GROQ_API_KEY"
    - "Single source-of-truth config module: every downstream plan imports values from pipeline.config rather than re-deriving"
key_files:
  created:
    - "Final-Implementation/requirements.txt"
    - "Final-Implementation/.env.example"
    - "Final-Implementation/.gitignore"
    - "Final-Implementation/outputs/.gitkeep"
    - "Final-Implementation/chroma_db/.gitkeep"
    - "Final-Implementation/tests/__init__.py"
    - "Final-Implementation/data/all_memories.json"
    - "Final-Implementation/data/eval_queries.json"
    - "Final-Implementation/data/profile_aac_user_01.json"
    - "Final-Implementation/data/profile_aac_user_02.json"
    - "Final-Implementation/data/profile_aac_user_03.json"
    - "Final-Implementation/pipeline/__init__.py"
    - "Final-Implementation/pipeline/config.py"
    - "Final-Implementation/pipeline/types.py"
    - "Final-Implementation/pipeline/data_loader.py"
    - "Final-Implementation/pipeline/llm_client.py"
  modified: []
decisions:
  - "Phase 1 dependency manifest excludes streamlit / mediapipe / opencv-python / transformers / matplotlib (those are Phase 2 / 4 deps; Phase 1 stays headless)"
  - "respond() in pipeline/__init__.py uses a lazy import of pipeline.orchestrator so the package is importable now; the import only resolves when respond() is actually called (Plan 05 lands the orchestrator)"
  - "llm_client lazy-instantiates the Groq client at first call, not at import; missing GROQ_API_KEY raises a helpful RuntimeError, not an opaque KeyError"
  - "outputs/run.log is the GEN-04 logging path; one JSON line per Groq call; fallback_used is hard-coded false (BON-01 latency fallback is Phase 3 work)"
  - "data_loader returns the open_domain intent label as-is (with underscore); downstream code translates to 'open-domain' (with hyphen) at the IntentClass boundary"
metrics:
  duration_minutes: ~10
  tasks_completed: 5
  files_created: 16
  commits: 5
  completed_date: "2026-05-01"
---

# Phase 01 Plan 01: Scaffold — Wave 1 Summary

**One-liner:** Phase 1 Python package skeleton — config constants, TypedDict contracts, JSON data loaders, and Groq SDK wrapper — ready for the four downstream plans (retrieval, intent router, generation, orchestrator) to import without re-deriving any value.

## What was built

This plan stands up the contract surface that every other Phase 1 plan depends on, before any retrieval or generation logic exists. Five tasks, five commits, no deviations.

### Task ledger

| Task | Name                                                               | Commit    | Notable artifacts                                                                 |
|------|--------------------------------------------------------------------|-----------|-----------------------------------------------------------------------------------|
| 1    | requirements.txt, .env.example, .gitignore, dir skeleton           | `3bb2e9f` | 8 ranged dependency pins; GROQ_API_KEY env stub; outputs/ + chroma_db/ + tests/   |
| 2    | Mirror Milestone 2 dataset into data/                              | `eec31c5` | 75 docs + 60 queries + 3 profiles, byte-identical to Milestone2/data/             |
| 3    | pipeline/__init__.py, config.py, types.py                          | `c0368dd` | All 19 tunables pinned; RespondResult / EvidenceItem / IntentClass TypedDicts     |
| 4    | pipeline/data_loader.py                                            | `a36219a` | load_profile / load_memories / load_eval_queries with persona_id validation       |
| 5    | pipeline/llm_client.py (Groq SDK wrapper)                          | `865b42c` | chat_completion with latency + token capture and outputs/run.log JSONL writer    |

## Pinned dependency list

`Final-Implementation/requirements.txt`:

```
chromadb>=0.5,<1.0
sentence-transformers>=2.7,<4.0
groq>=0.11,<1.0
python-dotenv>=1.0,<2.0
numpy>=1.26,<3.0
pandas>=2.0,<3.0
scikit-learn>=1.3,<2.0
pytest>=8.0,<9.0
```

No version pins were renegotiated during execution — the ranges from CONTEXT.md held.

## Confirmed config constants

`Final-Implementation/pipeline/config.py` exports (verified at runtime via `python3 -c "from pipeline import config; ..."`):

| Group              | Constant                                                                          | Value                                                       |
|--------------------|-----------------------------------------------------------------------------------|-------------------------------------------------------------|
| Catalogues         | `BUCKETS`                                                                         | `["family", "medical", "daily_routine", "preferences", "social"]` |
|                    | `PERSONA_IDS`                                                                     | `["aac_user_01", "aac_user_02", "aac_user_03"]`             |
|                    | `CUE_LABELS`                                                                      | `["thumbs_up", "head_nod_neg", "smile", "head_shake", "neutral"]` |
| Retrieval / rerank | `K`, `RERANK_TOP`, `EVIDENCE_FLOOR`                                               | `5`, `3`, `0.15`                                             |
| Bucket priors      | `BUCKET_PRIOR_INIT`, `BUCKET_PRIOR_MIN`, `BUCKET_PRIOR_MAX`, `ACCEPT_DELTA`, `REJECT_DELTA` | `1.0`, `0.5`, `2.0`, `0.1`, `0.05`                |
| Generation         | `GEN_TEMP_PRIMARY`, `GEN_TEMP_DIVERSE`, `MAX_TOKENS`, `CONV_WINDOW`               | `0.4`, `0.7`, `120`, `4`                                     |
| Router fallback    | `TFIDF_TAU`                                                                       | `0.125`                                                      |
| Models             | `LLM_MODEL`                                                                       | `"llama-3.1-8b-instant"`                                     |
|                    | `EMBEDDER`                                                                        | `"sentence-transformers/all-MiniLM-L6-v2"`                   |
|                    | `EMBEDDER_ABLATION`                                                               | `"BAAI/bge-small-en-v1.5"`                                   |
|                    | `RERANKER`                                                                        | `"cross-encoder/ms-marco-MiniLM-L-6-v2"`                     |
| Paths / budgets    | `CHROMA_DIR`, `RUN_LOG_PATH`, `LATENCY_BUDGET_MS`                                 | `"./chroma_db"`, `"./outputs/run.log"`, `5000`               |

## RespondResult shape (paste from `pipeline/types.py`)

```python
from typing import List, Literal, TypedDict


class EvidenceItem(TypedDict):
    bucket: str
    text: str
    score: float


class LatencyBreakdown(TypedDict):
    router: int
    retrieve: int
    rerank: int
    generate: int
    total: int


class TokenCounts(TypedDict):
    prompt: int
    completion: int


IntentClass = Literal["personal", "contextual", "open-domain"]


class RespondResult(TypedDict):
    candidates: List[str]               # exactly 3
    intent_class: IntentClass
    intent_confidence: float
    intent_fallback_used: bool
    evidence: List[EvidenceItem]        # length 0 for open-domain, up to 3 otherwise
    cue_constraint: str
    no_evidence: bool
    latency_ms: LatencyBreakdown
    tokens: TokenCounts
```

## chat_completion signature (paste from `pipeline/llm_client.py`)

```python
def chat_completion(
    messages: list[dict],
    temperature: float = 0.4,
    max_tokens: int = 120,
    model: Optional[str] = None,
    timeout_s: float = 5.0,
) -> tuple[str, int, int, int]:
    """Call Groq chat.completions.create and return (text, latency_ms, prompt_tokens, completion_tokens).

    Raises on network/auth errors. Caller decides how to fall back.
    """
```

Behavioural contract (verified by Task 5 verify):

- Signature parameters are exactly `['messages', 'temperature', 'max_tokens', 'model', 'timeout_s']`.
- Module import never makes a network call (Groq client is lazy-instantiated inside `_get_client()`).
- Calling `chat_completion` with no `GROQ_API_KEY` env var raises `RuntimeError("GROQ_API_KEY not set. Copy .env.example to .env and fill in your key.")` — not an opaque `KeyError`.
- Each successful call appends one JSON line to `Final-Implementation/outputs/run.log` with keys: `ts`, `model`, `temperature`, `max_tokens`, `latency_ms`, `prompt_tokens`, `completion_tokens`, `fallback_used` (always `false` in Phase 1).
- Log writes are best-effort: `OSError` is swallowed so the call never fails because of logging.

## Data loader contract (paste from `pipeline/data_loader.py`)

```python
DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def load_profile(persona_id: str) -> dict[str, Any]:
    """Load one persona profile JSON. persona_id e.g. 'aac_user_01'."""

def load_memories(persona_id: str | None = None) -> dict[str, list[dict]] | list[dict]:
    """Load 75-doc memory corpus. If persona_id is given, returns just that persona's list of {bucket, text, id}."""

def load_eval_queries(persona_id: str | None = None) -> dict[str, list[dict]] | list[dict]:
    """Load 60 labelled eval queries. Each query has keys: query, intent, bucket, expected_keywords."""
```

Verified shapes (from Task 4 verify):

- `load_profile('aac_user_01')` returns a dict with `persona_id == 'aac_user_01'` and a `cue_calibration` key.
- `load_memories('aac_user_01')` returns 25 docs; every doc has `bucket` in `{family, medical, daily_routine, preferences, social}`.
- `load_eval_queries('aac_user_01')` returns 20 queries; at least one has `intent == 'open_domain'` (underscore — downstream code translates).
- Unknown `persona_id` raises `ValueError`.

## Verification record

Every task's `<verify>` block ran green before its commit. Plan-level overall check:

```
$ python3 -c "from pipeline import config, types, data_loader, llm_client; print('OK')"
OK
```

`pip install -r requirements.txt` was deliberately NOT run (per executor constraints — that is the user's job). `from pipeline import respond` resolves to a callable; the orchestrator binding will fail at call time until Plan 05 lands, which is the intended behaviour for Wave 1.

## Deviations from Plan

None — plan executed exactly as written. The translated paths from the executor's `<critical_path_resolution>` block (cwd is `Final-Implementation/`, not the parent) were applied throughout; no logical changes to the plan content. The only minor process detail:

- Sentinel file `chroma_db/.gitkeep` had to be force-added (`git add -f`) because the same `.gitignore` line that protects the runtime `chroma_db/` directory also matches the sentinel. Trade-off accepted: the sentinel is committed once, runtime data inside `chroma_db/` is still ignored.
- `python` is not on PATH on this machine; `python3 --version → 3.11.3` was used for all verify commands. No code change required.

## Authentication gates

None encountered during this plan. `GROQ_API_KEY` is documented but not required until Plan 04/05 actually invokes `chat_completion` with intent to reach the network — the Phase 1 scaffold itself is gate-free.

## Known stubs

`pipeline.respond` is intentionally a stub that lazy-imports `pipeline.orchestrator`, which does not exist yet. This is a documented Wave-1 stub; Plan 05 (orchestrator) supplies the implementation. No UI-rendering placeholders, no hardcoded empty data, no "coming soon" strings.

## Threat Flags

None. This plan adds no new network endpoints, auth paths, file-access patterns, or schema changes at trust boundaries beyond what CONTEXT.md already specifies. The Groq client adds an outbound HTTPS dependency that is already part of the documented Phase 1 design.

## Self-Check: PASSED

- requirements.txt — FOUND
- .env.example — FOUND
- .gitignore — FOUND
- data/all_memories.json — FOUND
- data/eval_queries.json — FOUND
- data/profile_aac_user_0{1,2,3}.json — FOUND (×3)
- pipeline/__init__.py — FOUND
- pipeline/config.py — FOUND
- pipeline/types.py — FOUND
- pipeline/data_loader.py — FOUND
- pipeline/llm_client.py — FOUND
- outputs/.gitkeep — FOUND
- chroma_db/.gitkeep — FOUND
- tests/__init__.py — FOUND
- Commit `3bb2e9f` (Task 1) — FOUND in `git log`
- Commit `eec31c5` (Task 2) — FOUND in `git log`
- Commit `c0368dd` (Task 3) — FOUND in `git log`
- Commit `a36219a` (Task 4) — FOUND in `git log`
- Commit `865b42c` (Task 5) — FOUND in `git log`
