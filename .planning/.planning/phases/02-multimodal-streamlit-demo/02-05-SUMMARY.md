---
phase: 02-multimodal-streamlit-demo
plan: 05
subsystem: pipeline.chunkers
tags: [chunkers, ingest, pdf, docx, json, markdown, m2-fast-path, d-10, d-10b]
requirements: [UI-04]
status: complete
supersedes: pre-pivot 02-05 (Streamlit wiring) — that plan's content is captured by app.py at HEAD; the post-pivot 02-05 ships the chunkers sub-package per replan 2026-05-02.

# Dependency graph
requires:
  - module: pipeline.config
    provides: BUCKETS  # M2-fast-path validates bucket strings against this 5-element list
  - dependency: pypdf>=4.0,<6
  - dependency: python-docx>=1.1,<2
provides:
  - module: pipeline.chunkers
    exports: [ChunkRecord, SUPPORTED_EXTS, CHUNK_SIZE_TOKENS, CHUNK_OVERLAP_TOKENS, get_chunker_for]
  - module: pipeline.chunkers.text_chunker
    exports: [chunk_text, _window_tokens]  # _window_tokens is the canonical 400/50 windower reused by pdf and docx
  - module: pipeline.chunkers.pdf_chunker
    exports: [chunk_pdf]
  - module: pipeline.chunkers.json_chunker
    exports: [chunk_json]
  - module: pipeline.chunkers.docx_chunker
    exports: [chunk_docx]
affects:
  - phase 02 plan 06 (pipeline.ingest) — consumes get_chunker_for + ChunkRecord to walk a folder
  - phase 02 plan 07 (bucket_classifier) — consumes ChunkRecord with bucket=None and assigns a bucket via Groq

tech-stack:
  added:
    - pypdf>=4.0,<6
    - python-docx>=1.1,<2
  patterns:
    - lazy-import-discipline   # pipeline.chunkers does NOT pull cv2/mediapipe into sys.modules
    - tdd-red-then-green       # both Task 2 and Task 3 followed strict RED commit -> GREEN commit
    - graceful-parser-tolerance  # all chunkers wrap parser calls in try/except (T-02-05-01 mitigation)
    - typeddict-uniform-output  # ChunkRecord is the single output contract across 4 chunkers

key-files:
  created:
    - path: pipeline/chunkers/__init__.py
      bytes: 2028
      role: package init + ChunkRecord + dispatch helper + tunables
    - path: pipeline/chunkers/text_chunker.py
      bytes: 2544
      role: .txt + .md chunker; canonical _window_tokens lives here
    - path: pipeline/chunkers/pdf_chunker.py
      bytes: 1572
      role: pypdf per-page extract -> 400/50 windowed chunks
    - path: pipeline/chunkers/json_chunker.py
      bytes: 4618
      role: M2-schema fast-path (D-10b) detects 3 shapes; generic flatten fallback
    - path: pipeline/chunkers/docx_chunker.py
      bytes: 1105
      role: python-docx paragraph concat -> 400/50 chunks
    - path: tests/test_chunkers_text.py
      bytes: 3004
      role: 7 tests on synthetic .txt/.md
    - path: tests/test_chunkers_pdf.py
      bytes: 2341
      role: 3 tests; 2 reportlab-conditional, 1 unparseable-file tolerance
    - path: tests/test_chunkers_json_m2_schema.py
      bytes: 2466
      role: 4 tests covering shapes A/B/C plus 1 conditionally-skipped real-fixture parity
    - path: tests/test_chunkers_json_generic.py
      bytes: 1411
      role: 3 tests on non-M2 / unknown-bucket / unparseable JSON
    - path: tests/test_chunkers_docx.py
      bytes: 1295
      role: 3 tests on synthetic in-memory DOCX
  modified:
    - path: requirements.txt
      change: append-only +2 lines (pypdf, python-docx); existing 11 pins preserved verbatim

decisions:
  - "Empty-collection guard on M2 fast-path: added `data and ...` to both list and dict branches of _try_m2_fast_path to prevent empty JSON ([] / {}) from being mis-classified as a fast-path match. Empty JSON now correctly falls through to generic mode and yields zero chunks."
  - "Real-fixture parity test wrapped in pytest.skipif because data/aac_user_01/memories.json is owned by sibling parallel Plan 02-02 and not present in this worktree at execution time. The test re-activates automatically when 02-02 lands."
  - "_window_tokens kept in text_chunker.py as a private helper and re-imported by pdf_chunker + docx_chunker — single source of truth for the 400-token / 50-overlap windowing arithmetic. Keeps cyclic-import surface small (text_chunker imports nothing from pdf/docx)."
  - "get_chunker_for performs lazy imports inside the function body so importing pipeline.chunkers does not eagerly load pypdf or python-docx (lets a future stripped-down install path skip those parsers if desired)."

metrics:
  duration_minutes: 13
  completed_date: 2026-05-02
  tasks_completed: 3
  commits: 5
  files_created: 10
  files_modified: 1
  tests_added: 20
  tests_passing: 19
  tests_skipped_conditionally: 1
---

# Phase 2 Plan 05 (post-pivot): pipeline/chunkers/ Sub-Package Summary

**One-liner.** Built the 4-chunker sub-package (PDF / TXT+MD / JSON-with-M2-fast-path / DOCX) under `pipeline/chunkers/` exposing a uniform `ChunkRecord` TypedDict + `SUPPORTED_EXTS` frozenset + `get_chunker_for()` extension dispatcher, with TDD RED-then-GREEN per task and 19 synthetic-input tests across 5 test files (1 conditionally skipped pending sibling Plan 02-02). Closes D-10 + D-10b for the post-pivot folder-driven ingest path.

> **Note on supersession.** This SUMMARY replaces the pre-pivot 02-05-SUMMARY.md (titled "Streamlit wiring"). The pre-pivot plan's deliverables are baked into `app.py` on `main` as of commit 47616df; the post-pivot 02-05 ships an independent chunkers sub-package per the 2026-05-02 replan. Plans 02-06 .. 02-10 (also post-pivot) consume what 02-05 ships.

## What was built

### `pipeline/chunkers/__init__.py` (2028 bytes)

- `ChunkRecord` TypedDict: `{file: str, page: int|None, bucket: str|None, text: str}`. `bucket=None` signals "needs LLM classification" (consumed by `bucket_classifier` downstream); a non-None bucket is the M2-fast-path `D-10b` bypass.
- `CHUNK_SIZE_TOKENS = 400` and `CHUNK_OVERLAP_TOKENS = 50` (D-10 tunables, imported by every chunker).
- `SUPPORTED_EXTS = frozenset({".pdf", ".txt", ".md", ".json", ".docx"})`.
- `get_chunker_for(ext)` lazy-imports the per-type chunker; returns `None` for unsupported extensions.

### `pipeline/chunkers/text_chunker.py` (2544 bytes)

- `chunk_text(path)` for `.txt` and `.md`.
- For `.md` containing `#`-`######` headers: pre-splits on headers via `_split_on_markdown_headers` so semantic boundaries survive even when both sections fit in one 400-token chunk.
- Otherwise: feeds raw text into `_window_tokens` directly.
- `_window_tokens(text)` — 400-token / 50-token-overlap windower; canonical implementation reused by the PDF and DOCX chunkers via direct import.

### `pipeline/chunkers/pdf_chunker.py` (1572 bytes)

- `chunk_pdf(path)` via `pypdf.PdfReader` — per-page `extract_text()` then `_window_tokens`.
- `page` field is **1-indexed** so the inspector can render `Recipes.pdf p.3`.
- Image-only pages (empty extract) silently skipped (OCR is out of scope per D-10).
- File-open and per-page-extract calls both wrapped in try/except (T-02-05-01 mitigation).

### `pipeline/chunkers/json_chunker.py` (4618 bytes)

- `chunk_json(path)` with M2-schema fast-path detection (D-10b).
- `_try_m2_fast_path(data)` recognises three shapes:
  - **Shape A** — `list[{bucket: str ∈ BUCKETS, text: str, ...}]` (Plan 02-02 fixture format).
  - **Shape B** — `dict[persona_id, list[shape-A docs]]` (legacy `data/all_memories.json` layout).
  - **Shape C** — `dict[bucket ∈ BUCKETS, list[{text: str, ...}]]` — outer keys ARE bucket names.
  - All three carry the bucket VERBATIM into the ChunkRecord, bypassing LLM classification.
- Anything else falls through to `_generic_json_chunks` → `_flatten_to_text` (depth-capped at 4) → `_window_tokens` with `bucket=None`.
- `_BUCKETS_SET = frozenset(BUCKETS)` validates the bucket field; unknown labels (e.g. `"vacation"`) fall through to generic mode so `bucket_classifier` re-validates downstream (T-02-05-02 mitigation).

### `pipeline/chunkers/docx_chunker.py` (1105 bytes)

- `chunk_docx(path)` via `python-docx` (imports as `docx`).
- Concatenates non-empty paragraphs separated by `\n`, then `_window_tokens`.
- Empty docs yield zero chunks (no exception).

### Tests (5 files, 20 tests total)

| File                                    | Tests | Notes                                                                                  |
| --------------------------------------- | ----- | -------------------------------------------------------------------------------------- |
| `tests/test_chunkers_text.py`           | 7     | dispatch, SUPPORTED_EXTS, short-doc, 1000-tok overlap, MD H2-split, MD-no-headers fallthrough, ChunkRecord field shape |
| `tests/test_chunkers_pdf.py`            | 3     | 2 reportlab-conditional (synthetic text-bearing PDF), 1 unparseable-file tolerance     |
| `tests/test_chunkers_json_m2_schema.py` | 4     | shape A, shape B, shape C, real-fixture parity (skipif sibling Plan 02-02 fixture absent) |
| `tests/test_chunkers_json_generic.py`   | 3     | dict flatten, unknown-bucket fallthrough, unparseable-file tolerance                    |
| `tests/test_chunkers_docx.py`           | 3     | short doc, 1000-tok windowing, empty doc                                                |

## Pytest output (chunker tests)

```
$ python3 -m pytest tests/test_chunkers_text.py tests/test_chunkers_pdf.py \
    tests/test_chunkers_json_m2_schema.py tests/test_chunkers_json_generic.py \
    tests/test_chunkers_docx.py -v
============================= test session starts ==============================
collected 20 items

tests/test_chunkers_pdf.py::test_pdf_chunker_yields_one_chunk_per_short_page PASSED [  5%]
tests/test_chunkers_pdf.py::test_pdf_chunker_long_page_windows PASSED            [ 10%]
tests/test_chunkers_pdf.py::test_pdf_chunker_handles_unparseable_file PASSED     [ 15%]
tests/test_chunkers_json_m2_schema.py::test_shape_a_list_of_m2_docs PASSED       [ 20%]
tests/test_chunkers_json_m2_schema.py::test_shape_b_dict_keyed_by_persona PASSED [ 25%]
tests/test_chunkers_json_m2_schema.py::test_shape_c_dict_keyed_by_bucket PASSED  [ 30%]
tests/test_chunkers_json_m2_schema.py::test_real_fixture_is_m2_fast_path SKIPPED [ 35%]
tests/test_chunkers_json_generic.py::test_non_m2_dict_flattens_with_bucket_none PASSED [ 40%]
tests/test_chunkers_json_generic.py::test_unknown_bucket_label_falls_through_to_generic PASSED [ 45%]
tests/test_chunkers_json_generic.py::test_unparseable_json_yields_no_chunks PASSED [ 50%]
tests/test_chunkers_docx.py::test_docx_chunker_yields_chunks_for_short_doc PASSED [ 55%]
tests/test_chunkers_docx.py::test_docx_chunker_long_doc_windows PASSED            [ 60%]
tests/test_chunkers_docx.py::test_docx_chunker_empty_doc_yields_nothing PASSED    [ 65%]
tests/test_chunkers_text.py::test_dispatch_resolves_text_and_md PASSED            [ 70%]
tests/test_chunkers_text.py::test_supported_exts_locked PASSED                    [ 75%]
tests/test_chunkers_text.py::test_short_text_yields_single_chunk PASSED           [ 80%]
tests/test_chunkers_text.py::test_long_text_windows_with_overlap PASSED           [ 85%]
tests/test_chunkers_text.py::test_markdown_splits_on_h2_headers_even_when_short PASSED [ 90%]
tests/test_chunkers_text.py::test_md_without_headers_falls_through_to_plain_split PASSED [ 95%]
tests/test_chunkers_text.py::test_chunk_record_field_shape PASSED                 [100%]

======================== 19 passed, 1 skipped in 0.30s =========================
```

## Phase 1 smoke regression check

```
$ python3 -m pytest tests/test_pipeline_smoke.py -q -m "not network"
......                                                                   [100%]
6 passed, 3 deselected, 3 warnings in 50.98s
```

The 6 non-network smoke tests pass. The 3 deselected are network-marked (require `GROQ_API_KEY`).

## requirements.txt diff (append-only)

```diff
--- a/Final-Implementation/requirements.txt
+++ b/Final-Implementation/requirements.txt
@@ -9,3 +9,5 @@ pytest>=8.0,<9.0
 streamlit>=1.30,<2.0
 mediapipe>=0.10,<1.0
 opencv-python>=4.8,<5.0
+pypdf>=4.0,<6
+python-docx>=1.1,<2
```

All 11 existing pins preserved verbatim. Two new pins appended at the end. Final 13-line file:

```
chromadb>=0.5,<1.0
sentence-transformers>=2.7,<4.0
groq>=0.11,<1.0
python-dotenv>=1.0,<2.0
numpy>=1.26,<3.0
pandas>=2.0,<3.0
scikit-learn>=1.3,<2.0
pytest>=8.0,<9.0
streamlit>=1.30,<2.0
mediapipe>=0.10,<1.0
opencv-python>=4.8,<5.0
pypdf>=4.0,<6
python-docx>=1.1,<2
```

## Lazy-import discipline confirmation

```
$ python3 -c "import pipeline.chunkers; import sys; assert 'cv2' not in sys.modules and 'mediapipe' not in sys.modules; print('OK')"
OK
```

`pipeline.chunkers` and all four sub-modules are pure ingest-side code — they import `pypdf`, `python-docx`, and stdlib only. The CV stack stays out of `sys.modules` (preserving the `_check_no_cv_stack_loaded` invariant from `tests/test_cuestream_simulated.py`).

## Commits

| Commit  | Type   | Title                                                                       |
| ------- | ------ | --------------------------------------------------------------------------- |
| 5f5834e | chore  | add pypdf and python-docx pins for chunkers (Task 1)                        |
| ded65d1 | test   | add failing tests for chunkers package + text_chunker (RED — Task 2)        |
| 83d6376 | feat   | create pipeline/chunkers/ package + text_chunker (GREEN — Task 2)           |
| d595834 | test   | add failing tests for pdf/json/docx chunkers (RED — Task 3)                 |
| e9062fb | feat   | implement pdf/json/docx chunkers (GREEN — Task 3)                           |

TDD gate sequence verified for both Task 2 and Task 3: a `test(...)` commit precedes the corresponding `feat(...)` commit in both cases.

## Deviations from Plan

### Auto-fixed Issues

**1. [Rule 3 - Blocking] Real-fixture parity test wrapped in pytest.skipif**

- **Found during:** Task 3 RED authorship.
- **Issue:** The plan's `test_real_fixture_is_m2_fast_path` reads `data/aac_user_01/memories.json` directly. That fixture is owned by sibling parallel Plan 02-02 and does NOT exist in this worktree at execution time, so the test would fail in the parallel-executor branch and break the wave merge.
- **Fix:** Wrapped the test body in `@pytest.mark.skipif(not _real_fixture_path().exists(), ...)`. The 3 inline-synthetic M2-shape tests (A, B, C) still cover the fast-path logic exhaustively. The skipif unwraps automatically when Plan 02-02 lands and `data/aac_user_01/memories.json` becomes present.
- **Files modified:** `tests/test_chunkers_json_m2_schema.py`
- **Commit:** d595834

**2. [Rule 2 - Critical] Empty-collection guard on M2-fast-path detection**

- **Found during:** Task 3 GREEN coding (mental dry-run before writing).
- **Issue:** `all(...)` over an empty iterable returns `True`, so `data == []` (empty list) and `data == {}` (empty dict) would both be incorrectly classified as M2 shape A / shape B/C and yield zero chunks via the fast-path — silently swallowing empty JSON files instead of routing them through generic mode (which is the documented "needs classification" path).
- **Fix:** Added `data and ...` guard to both fast-path branches (line 60 + line 71 of `json_chunker.py`). Empty JSON now correctly falls through to generic mode where `_flatten_to_text` returns `""` and `_generic_json_chunks` early-returns on the empty-string check — net behaviour: zero chunks either way, but via the documented generic path rather than a misclassified fast-path.
- **Files modified:** `pipeline/chunkers/json_chunker.py`
- **Commit:** e9062fb

### Other notes

- **Plan 02-01 (Wave-0 protobuf pin)** was deferred per orchestrator instructions for this session. The plan's acceptance criterion `grep -c "^protobuf>=" requirements.txt == 1` is therefore not satisfied in this branch — but that is a deliberate session-level deferral, NOT a Task 1 omission. My append-only edit added pypdf + python-docx after the existing 11 pins exactly as the plan body specifies.
- No CLAUDE.md violations: no fine-tuning, no imports from `../Multimodal AAC Implementation/`, no hard-coded API keys, no `.env` commits.

## Threat surface scan

No new security-relevant surface introduced. The chunkers operate on user-bound folder content (trust boundary documented as `folder→pipeline` in the plan's threat model); STRIDE register threats T-02-05-01 (DoS via malformed parser input) and T-02-05-02 (Tampering via bucket-string injection) are mitigated as the plan specified — proven by the `test_*_handles_unparseable_file` tests and the `_BUCKETS_SET` validation in `_is_m2_doc`.

No threat flags raised.

## Self-Check: PASSED

**Created files exist:**
- FOUND: pipeline/chunkers/__init__.py (2028 bytes)
- FOUND: pipeline/chunkers/text_chunker.py (2544 bytes)
- FOUND: pipeline/chunkers/pdf_chunker.py (1572 bytes)
- FOUND: pipeline/chunkers/json_chunker.py (4618 bytes)
- FOUND: pipeline/chunkers/docx_chunker.py (1105 bytes)
- FOUND: tests/test_chunkers_text.py (3004 bytes)
- FOUND: tests/test_chunkers_pdf.py (2341 bytes)
- FOUND: tests/test_chunkers_json_m2_schema.py (2466 bytes)
- FOUND: tests/test_chunkers_json_generic.py (1411 bytes)
- FOUND: tests/test_chunkers_docx.py (1295 bytes)

**Commits exist (verified via `git log --oneline`):**
- FOUND: 5f5834e chore(02-05): add pypdf and python-docx pins for chunkers
- FOUND: ded65d1 test(02-05): add failing tests for chunkers package + text_chunker (RED)
- FOUND: 83d6376 feat(02-05): create pipeline/chunkers/ package + text_chunker (GREEN)
- FOUND: d595834 test(02-05): add failing tests for pdf/json/docx chunkers (RED)
- FOUND: e9062fb feat(02-05): implement pdf/json/docx chunkers (GREEN)

**Tests verified green:** 19 passed + 1 skipped (chunker tests), 6 passed (Phase 1 smoke offline).
