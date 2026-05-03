---
phase: 02-multimodal-streamlit-demo
plan: 04
subsystem: ingest-classifier
tags: [groq, bucket-classifier, ingest, lazy-import, fallback, post-pivot]

# Dependency graph
requires:
  - phase: 01-pipeline-core
    provides: pipeline.config.BUCKETS (locked 5-tuple family/medical/daily_routine/preferences/social) + pipeline.config.LLM_MODEL ("llama-3.1-8b-instant")
  - phase: 01-pipeline-core
    provides: pipeline.llm_client.chat_completion(messages, temperature, max_tokens, model, timeout_s) -> (text, latency_ms, prompt_tokens, completion_tokens) — Groq SDK wrapper with run.log telemetry
provides:
  - pipeline/bucket_classifier.py — classify_chunk(chunk_text) -> str (label always in pipeline.config.BUCKETS)
  - pipeline/bucket_classifier.py — FALLBACK_BUCKET = "preferences" (deterministic safe fallback)
  - pipeline/bucket_classifier.py — _parse_label(raw) -> str | None (tolerant JSON parser; whitespace + code-fence + single-quote + extra-prose tolerant)
  - pipeline/bucket_classifier.py — MAX_CHUNK_CHARS_FOR_CLASSIFY = 600 (prompt-size cap)
  - tests/test_bucket_classifier.py — 12 tests / 24 cases pinning the D-08 contract under happy / parse-failure / unknown-label / exception / empty / truncation paths
affects:
  - pipeline/ingest.py (Plan 02-06 — yet to land) — orchestrates ingest_folder()
    and calls classify_chunk() per chunk produced by the chunkers in 02-05.
    Per-chunk classification is cached in <folder>/.aac_index.json by 02-06
    (D-09: re-opens are free).

tech-stack:
  added: []                  # Reuses Phase 1's groq SDK wrapper verbatim; no new deps.
  patterns:
    - "Lazy-import discipline: import pipeline.bucket_classifier does NOT pull groq into sys.modules"
    - "One-shot Groq CoT-style → JSON parse → deterministic fallback (mirrors pipeline.intent_router shape)"
    - "Test patches pipeline.llm_client.chat_completion (the source module), NOT pipeline.bucket_classifier — works because classify_chunk does the import inside its body, so the lookup happens at call time"
    - "Best-effort logging that never breaks the call (errors caught + WARNING-logged + replaced with FALLBACK_BUCKET)"
    - "Output domain locked to pipeline.config.BUCKETS — the classifier cannot leak a label outside this list"

key-files:
  created:
    - path: pipeline/bucket_classifier.py
      lines: 140
      one_liner: "One-shot Groq classifier: arbitrary text chunk → one of 5 locked AAC buckets, with deterministic safe fallback."
    - path: tests/test_bucket_classifier.py
      lines: 174
      one_liner: "Mock-Groq pytest contract proof: 12 functions / 24 cases prove the 'label always in BUCKETS' invariant."
    - path: .planning/phases/02-multimodal-streamlit-demo/deferred-items.md
      lines: 30
      one_liner: "Logs the pre-existing chroma_db-not-built smoke failure for orchestrator triage (out of Plan 02-04 scope)."
  modified: []

decisions:
  - "FALLBACK_BUCKET = 'preferences' (D-08 escape hatch). Rationale: 'preferences' is the most generic bucket — open-ended user statements about likes/wants/personality are the modal case for orphan chunks, so a wrong-bucket fallback there is the least harmful."
  - "MAX_CHUNK_CHARS_FOR_CLASSIFY = 600. Rationale: bucket-level signal saturates well before 600 chars; truncation caps prompt size and bounds Groq cost at ~50 ms/call (D-09)."
  - "max_tokens = 24, temperature = 0.0, timeout_s = 5.0. Rationale: classification is deterministic and short; 24 tokens is plenty for {\"bucket\": \"daily_routine\"} with slack for whitespace; 5 s timeout matches intent_router."
  - "Lazy import of chat_completion inside classify_chunk(). Rationale: keeps `import pipeline.bucket_classifier` cheap and side-effect-free (no Groq SDK pulled into sys.modules); the test file's monkeypatch on pipeline.llm_client.chat_completion takes effect at call time."
  - "_parse_label tolerates code fences, single quotes, and extra prose. Rationale: cheap robustness against the modes Groq actually returns under temp=0 — closes T-02-04-01 (Tampering) per the plan's threat register."

metrics:
  duration_seconds: 202
  completed_iso: "2026-05-03T00:30:04Z"
  tasks_completed: 2
  tasks_total: 2
  files_created: 3        # pipeline/bucket_classifier.py + tests/test_bucket_classifier.py + .planning/.../deferred-items.md
  files_modified: 0
  tests_added: 12         # functions; 24 cases including parametrize expansion
  tests_green: 24
  tests_red: 0
  per_task_commits: 2     # 879a873, 907c1fe

requirements_touched:
  - id: UI-04
    note: "Post-pivot robustness — the partner-input form's end-to-end retrieval path requires every ingested chunk to carry a valid bucket label; this classifier is the upstream guarantor."
---

# Phase 2 Plan 04: bucket_classifier Summary

One-line: **`pipeline/bucket_classifier.py` ships a one-shot Groq classifier that maps any text chunk to one of the 5 locked AAC buckets, with a deterministic `'preferences'` fallback that survives parse failure / unknown labels / network errors — closing D-08 and D-09 from `02-CONTEXT.md`.**

## What was built

| File                                 | Role                                                                                 | Lines |
|--------------------------------------|--------------------------------------------------------------------------------------|-------|
| `pipeline/bucket_classifier.py`      | `classify_chunk(text) -> str`; reuses `pipeline.llm_client.chat_completion` (Groq).  | 140   |
| `tests/test_bucket_classifier.py`    | 12 functions / 24 cases. Mocks Groq via `monkeypatch.setattr` on `pipeline.llm_client.chat_completion`. No `@pytest.mark.network`. | 174   |
| `.planning/.../deferred-items.md`    | Logs the pre-existing chroma_db-not-built smoke failure (out-of-scope per deviation rules). | 30    |

## What it does

`classify_chunk(chunk_text)`:

1. Empty / whitespace-only input → return `FALLBACK_BUCKET` (`'preferences'`) without calling Groq.
2. Truncate `chunk_text` to `MAX_CHUNK_CHARS_FOR_CLASSIFY = 600` chars.
3. Build a 2-message prompt (system: 5-bucket spec; user: `CHUNK:\n<text>`).
4. **Lazy-import** `chat_completion` inside the function body and call it (`temperature=0.0`, `max_tokens=24`, `model=LLM_MODEL`, `timeout_s=5.0`).
5. Any exception → log WARNING + return `FALLBACK_BUCKET`.
6. Parse the response with the tolerant `_parse_label` (handles `' ```json\n{"bucket": "x"}\n``` '`, single quotes, leading/trailing prose).
7. If the parsed label is not in `pipeline.config.BUCKETS` → log WARNING + return `FALLBACK_BUCKET`.
8. Otherwise return the validated label.

The output is **provably** in `pipeline.config.BUCKETS` for every input under every failure mode — this is asserted across 24 pytest cases and is the headline contract the downstream ingest pipeline (Plan 02-06) depends on.

## Why the test mocks `pipeline.llm_client.chat_completion` (not `pipeline.bucket_classifier.chat_completion`)

`classify_chunk` does:

```python
def classify_chunk(chunk_text):
    ...
    from pipeline.llm_client import chat_completion  # lazy, inside function body
    raw, _, _, _ = chat_completion(messages, ...)
```

The lookup happens at **call time**, against the `pipeline.llm_client` module namespace. Patching `pipeline.llm_client.chat_completion` therefore intercepts the call cleanly. This pattern also keeps `import pipeline.bucket_classifier` side-effect-free (no Groq SDK pulled into `sys.modules`) — verified by `test_groq_not_loaded_by_importing_module`.

## Verification

```bash
# Task 1 — module-level invariants (all OK)
python3 -c "from pipeline.bucket_classifier import classify_chunk, FALLBACK_BUCKET; from pipeline.config import BUCKETS; assert FALLBACK_BUCKET in BUCKETS"
python3 -c "import pipeline.bucket_classifier; import sys; assert 'groq' not in sys.modules"   # lazy-import discipline
python3 -c "from pipeline.bucket_classifier import _parse_label; assert _parse_label('{\"bucket\": \"family\"}') == 'family'; assert _parse_label('garbage') is None"

# Task 2 — full mock-Groq test suite (all 24 cases green)
python3 -m pytest tests/test_bucket_classifier.py -q --smoke-offline
# -> 24 passed in 0.05s
```

| Acceptance check                                                    | Result          |
|---------------------------------------------------------------------|-----------------|
| `test -f pipeline/bucket_classifier.py`                              | OK              |
| `grep -c "def classify_chunk" pipeline/bucket_classifier.py`         | 1 (target: 1)   |
| `grep -c "FALLBACK_BUCKET" pipeline/bucket_classifier.py`            | 8 (target: ≥3)  |
| `grep -c "from pipeline.config import BUCKETS, LLM_MODEL"`           | 1 (target: 1)   |
| `import pipeline.bucket_classifier` does NOT load `groq`             | OK              |
| `FALLBACK_BUCKET in BUCKETS`                                         | OK              |
| `_parse_label` happy/empty/garbage cases                             | OK              |
| `pytest tests/test_bucket_classifier.py -q`                          | 24/24 PASS      |
| `grep -c "^def test_" tests/test_bucket_classifier.py`               | 12 (target: ≥11)|
| `grep -c "monkeypatch.setattr" tests/test_bucket_classifier.py`      | 1  (target: ≥1) |
| `grep -c "@pytest.mark.network" tests/test_bucket_classifier.py`     | 0  (target: 0)  |

## Test inventory (24 cases from 12 functions)

1. `test_classify_returns_family_on_clean_json` — happy path with `{"bucket": "family"}`.
2. `test_all_five_buckets_round_trip[family|medical|daily_routine|preferences|social]` — 5 parametrized cases proving every bucket in `BUCKETS` round-trips.
3. `test_tolerates_code_fences_and_whitespace` — ` ```json\n{...}\n``` ` parses correctly.
4. `test_tolerates_extra_prose` — `'Sure! {...} done.'` parses correctly.
5. `test_unknown_label_falls_back` — `{"bucket": "vacation"}` → `FALLBACK_BUCKET`.
6. `test_malformed_json_falls_back` — non-JSON output → `FALLBACK_BUCKET`.
7. `test_groq_exception_falls_back` — `RuntimeError` from `chat_completion` → `FALLBACK_BUCKET` (no exception escapes).
8. `test_empty_input_falls_back_without_calling_groq` — empty + whitespace-only → `FALLBACK_BUCKET`; mock recorded zero calls.
9. `test_fallback_bucket_is_in_buckets` — static invariant.
10. `test_groq_not_loaded_by_importing_module` — `'groq' not in sys.modules` after `import pipeline.bucket_classifier`.
11. `test_chunk_text_is_truncated_before_being_sent` — 5000-char input → user-message length ≤ `MAX_CHUNK_CHARS_FOR_CLASSIFY + len("CHUNK:\n")`.
12. `test_parse_label_table` — 9 parametrized rows pinning `_parse_label` against happy / single-quote / whitespace / extra-prose / code-fence / garbage / empty / missing-key / non-string-value inputs.

## Threat-model coverage

| Threat ID | Disposition | How Plan 02-04 closes it |
|-----------|-------------|--------------------------|
| T-02-04-01 (Tampering) | mitigate | `_parse_label` rejects anything not parseable as `{"bucket": "<name>"}`; unknown labels fall back. Tests #3, #4, #5, #6, #12 cover code-fence / single-quote / extra-prose / garbage variants. |
| T-02-04-02 (DoS)        | mitigate | All Groq exceptions caught + replaced with `FALLBACK_BUCKET` (Test #7); `MAX_CHUNK_CHARS_FOR_CLASSIFY = 600` prevents prompt-size runaway (Test #11); `timeout_s=5.0` caps per-call latency. |
| T-02-04-03 (InfoDis)    | accept   | User explicitly chose to bind a folder to a Groq-backed product (UI-08 / GROQ_API_KEY). No additional consent layer in scope for Phase 2. |

## Deviations from Plan

**None.** Plan 02-04 executed exactly as written:
- File names + module surface match the plan verbatim (`classify_chunk`, `FALLBACK_BUCKET`, `MAX_CHUNK_CHARS_FOR_CLASSIFY`, `_parse_label`).
- All 7 Task 1 acceptance criteria pass.
- All 6 Task 2 acceptance criteria pass.
- All 11+ test cases pass (24 total after parametrize expansion vs. plan minimum 11).
- Lazy-import discipline preserved.
- Threat-register mitigations all landed.

## Deferred Issues (out-of-scope)

**Pre-existing failure in this worktree**, not caused by Plan 02-04:

- `tests/test_pipeline_smoke.py::test_personal_bucket_hit_rate` and `tests/test_pipeline_smoke.py::test_latency_under_budget` fail with `FileNotFoundError: chroma_db not built for persona aac_user_01`. This was confirmed to fail on the **pre-Plan-02-04 baseline (`58ea194`)** with no Plan 02-04 files present. The fix is `python -m pipeline.retrieval --ingest`, but it would be wasted work in the worktree (the orchestrator merges back to main where `chroma_db/` already exists). Documented in `deferred-items.md` for orchestrator triage.

The four chroma-independent smoke tests (`test_open_domain_bypass` + the 3 `test_respond_shape[*]` parametrize rows) all PASS with my Plan 02-04 changes installed, confirming the new module did not break anything.

## Auth gates

None. Tests mock Groq; no live API call was attempted at any point in this plan.

## Commits

| Task | SHA       | Title                                                                                       |
|------|-----------|---------------------------------------------------------------------------------------------|
| 1    | `879a873` | feat(02-04): add pipeline/bucket_classifier.py — one-shot Groq chunk classifier with safe fallback |
| 2    | `907c1fe` | test(02-04): add tests/test_bucket_classifier.py — mock-Groq contract proof                 |

(SUMMARY commit follows.)

## Self-Check: PASSED

Files (all present on disk):

- FOUND: `Final-Implementation/pipeline/bucket_classifier.py`
- FOUND: `Final-Implementation/tests/test_bucket_classifier.py`
- FOUND: `Final-Implementation/.planning/phases/02-multimodal-streamlit-demo/deferred-items.md`
- FOUND: `Final-Implementation/.planning/phases/02-multimodal-streamlit-demo/02-04-SUMMARY.md`

Commits (all present in `git log`):

- FOUND: `879a873` (Task 1 — feat: bucket_classifier.py)
- FOUND: `907c1fe` (Task 2 — test: test_bucket_classifier.py)
