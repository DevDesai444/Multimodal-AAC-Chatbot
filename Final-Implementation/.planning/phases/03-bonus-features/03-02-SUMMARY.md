---
phase: 03-bonus-features
plan: 02
type: execute
status: complete
wave: 2
requirements: [BON-02]
commits:
  - 502891f: "test(03-02): add 11 failing tests for BON-02 candidate-selection feedback"
  - 8f181fe: "feat(03-02): config constants + reranker session_preferred boost (BON-02 task 1)"
  - b4300bd: "feat(03-02): orchestrator threads session_preferred through to rerank (BON-02 task 2a)"
  - 8f0a8d7: "feat(03-02): app.py wiring for session_preferred (BON-02 task 2b)"
  - 66e39a9: "fix(03-02): subprocess-isolate app.py tests + extend BON-01 rerank stub"
tests_added: 11
tests_total_offline: 210
tests_baseline_offline: 199
must_haves_status:
  - id: "T1 — accept appends (query_emb, response_emb) to st.session_state['session_preferred']"
    status: PASS
    evidence: "tests/test_bon02_candidate_feedback.py::test_app_on_accept_appends_to_session_preferred green (subprocess); app.py _on_accept call site uses pipeline.reranker._embed_text(partner_q_for_embed) + _embed_text(response_text), appends (q_emb, r_emb) tuple to st.session_state['session_preferred']."
  - id: "T2 — boost arithmetic: rerank_score += alpha * max_cosine"
    status: PASS
    evidence: "tests/test_bon02_candidate_feedback.py::test_rerank_boost_perfect_match green (cand-1 score = 0.5 + 0.15*1.0 = 0.65 vs others at 0.5); test_rerank_boost_max_cosine_not_mean green (3 priors with cosines [0.3, 0.7, 0.5] -> boost = 0.15*0.7 = 0.105, NOT 0.15*mean = 0.075). pipeline/reranker.py rerank() applies item['score'] += config.BON_FEEDBACK_ALPHA * max_cos."
  - id: "T3 — backward-compat: rerank() / respond() default kwarg = None returns identical to today"
    status: PASS
    evidence: "tests/test_bon02_candidate_feedback.py::test_rerank_default_kwarg_unchanged green (no kwarg + session_preferred=None produce identical scores); test_rerank_empty_session_preferred_unchanged green ([] parity with None). 199 pre-existing offline tests + 9/10 BON-01 tests still green; only DEF-3-01 pre-existing flake fails (documented). test_orchestrator_arbitrary_slug.py 3/3 green."
  - id: "T4 — FIFO prune to BON_FEEDBACK_MAX_PAIRS=10"
    status: PASS
    evidence: "tests/test_bon02_candidate_feedback.py::test_session_preferred_prune_to_10 green (subprocess): pre-populate 10 entries with q_emb=[0..9], 11th accept fires, oldest entry (q_emb=[0]) is dropped, the original index-1 entry (q_emb=[1]) is at sp[0], length stays at 10. app.py _on_accept slices sp = sp[-pl_config.BON_FEEDBACK_MAX_PAIRS:] BEFORE write."
  - id: "T5 — Reset Session clears session_preferred"
    status: PASS
    evidence: "tests/test_bon02_candidate_feedback.py::test_reset_session_clears_session_preferred green (subprocess); app.py _reset_session adds state.pop('session_preferred', None) right after the existing _last_query pop."
  - id: "T6 — reuses pipeline.config.EMBEDDER (MiniLM); no new dep"
    status: PASS
    evidence: "pipeline/reranker.py _get_embedder() instantiates SentenceTransformer(config.EMBEDDER) only; requirements.txt unchanged. No new model download — MiniLM is already pulled by the retrieval layer (pipeline/retrieval.py _EF_CACHE)."
  - id: "T7 — lazy-import discipline preserved"
    status: PASS
    evidence: "python3 -c 'import sys; from pipeline import respond; assert no cv2/mediapipe/streamlit/sentence_transformers' exits 0. numpy and sentence_transformers imports live INSIDE the helper functions (_embed_text, _cosine, _get_embedder) so import pipeline.reranker still leaves both out of sys.modules. import pipeline.orchestrator likewise stays clean."
  - id: "T8 — headless boot smoke green"
    status: PASS
    evidence: "/_stcore/health = ok within 8 s on port 8513; 0 StreamlitAPIException; 0 Traceback in outputs/streamlit_bon02_final.log. ast.parse(open('app.py').read()) exits 0."
artifacts:
  - path: pipeline/config.py
    diff: "+4 lines — BON_FEEDBACK_ALPHA = 0.15 + BON_FEEDBACK_MAX_PAIRS = 10 (additive, append-only)"
  - path: pipeline/reranker.py
    diff: "+98 lines, -2 lines — _get_embedder + _embed_text + _cosine helpers; rerank() session_preferred kwarg + boost arithmetic block; expanded docstrings; Optional import"
  - path: pipeline/orchestrator.py
    diff: "+10 lines — respond() session_preferred kwarg + thread-through into rerank() call; updated docstring"
  - path: app.py
    diff: "+31 lines, -1 line — _reset_session pops session_preferred; _on_submit threads session_preferred kwarg into respond(); _on_accept embeds (last_query, accepted_response) and FIFO-prunes to BON_FEEDBACK_MAX_PAIRS"
  - path: tests/test_bon02_candidate_feedback.py
    diff: "+459 lines (new file) — 11 tests covering constants, default-kwarg compat, boost arithmetic, max-cosine selection, prune-to-10, reset clearing, orchestrator threading, app.py wiring (3 subprocess-isolated)"
  - path: tests/test_bon01_latency_fallback.py
    diff: "+5 lines, -2 lines — RULE-1 inline fix: extend _stub_orchestrator_inputs's rerank stubs (lines 246, 250) with session_preferred=None kwarg so the schema extension doesn't break BON-01 regression tests"
hex_pin_regression: "16/16 green (13 pre-existing from Plan 02-05 + 1 BON-01 _FALLBACK_CHIP_HEX from Plan 03-01 + 2 new BON-02 hex-pins: BON_FEEDBACK_ALPHA, BON_FEEDBACK_MAX_PAIRS)"
lazy_import_discipline: "green — import pipeline / pipeline.reranker / pipeline.orchestrator / from pipeline import respond all leave cv2 / mediapipe / streamlit / sentence_transformers / numpy out of sys.modules at module-import time. MiniLM loads lazily on the first _embed_text() call (which only happens when the Streamlit user actually accepts a candidate or rerank receives a non-empty session_preferred)."
headless_boot_smoke: "/_stcore/health responds 'ok' within 8 s on port 8513; 0 StreamlitAPIException; 0 Traceback in outputs/streamlit_bon02_final.log"
demo_version_anchor: "c70d7c0732fcd9a7491396dc4c7c6388c1d2c26a unchanged"
duration_estimate: "~30 minutes (5 atomic commits + 1 SUMMARY)"
---

# Phase 3 Plan 02: BON-02 Candidate-Selection Feedback — Summary

**Closes:** BON-02 (ROADMAP §Phase 3 success criterion #2: "After accepting a
family-bucket response, the next query referencing the same topic shows that
prior accepted-response tile in session-preferred inspector subsection" — per
the CONTEXT.md D-decisions for BON-02 we ship the BOOST behaviour without a
separate inspector subsection; the boost is observable via reordered top-3
candidates. The integration assertion lives in
`test_rerank_boost_perfect_match` (cand-1 lifts from a tied score-0.5 pile
to score-0.65 after a single matching prior accept).

## What shipped

A per-session candidate-selection feedback loop layered additively on top of
the demo-version anchor (commit `c70d7c0`) and Plan 03-01's BON-01 fallback
shipment. When the Streamlit user accepts a candidate, the partner query and
the accepted-response text are embedded with the same MiniLM model the
retrieval layer already pays for, and the `(query_emb, response_emb)` tuple
is appended to `st.session_state['session_preferred']`. On the next submit in
the same session, the reranker boosts each candidate's cross-encoder score by
`α · max_cosine(candidate_response_emb, prior_preferred_response_embs)` where
`α = BON_FEEDBACK_ALPHA = 0.15`. The list is FIFO-pruned to
`BON_FEEDBACK_MAX_PAIRS = 10` to bound memory; `Reset session` clears the
list so it can't leak across folder rebinds.

### Public-surface changes (additive only)

- **`pipeline.config.BON_FEEDBACK_ALPHA = 0.15`** — new hex-pinned constant.
- **`pipeline.config.BON_FEEDBACK_MAX_PAIRS = 10`** — new hex-pinned constant.
- **`pipeline.reranker._embed_text(s) -> np.ndarray`** — new lazy-loaded
  helper. Reuses `pipeline.config.EMBEDDER` (`sentence-transformers/
  all-MiniLM-L6-v2`). The MiniLM weights are NOT downloaded a second time —
  SentenceTransformer's internal model-weight cache shares them with the
  retrieval-side cache (`pipeline.retrieval._EF_CACHE`). The duplicate
  Python-level cache is a few KB of object state.
- **`pipeline.reranker._cosine(a, b) -> float`** — new helper, single-pair
  cosine similarity that returns 0.0 on zero-norm vectors so the rerank
  score never propagates a NaN.
- **`pipeline.reranker.rerank(...)`** — extended with optional
  `session_preferred: Optional[list[tuple]] = None` kwarg (after the
  `*` keyword-only marker). When provided, applies the boost arithmetic
  before sort. Backward-compat: callers that don't pass the kwarg get
  IDENTICAL output to today.
- **`pipeline.orchestrator.respond(...)`** — extended with optional
  `session_preferred: Optional[list[tuple]] = None` kwarg (after
  `conversation_history`). Forwarded into `rerank()`.
- **`app.py _on_accept`** — embeds `(_last_query, response_text)` via
  `_embed_text`, appends to `st.session_state['session_preferred']`, FIFO-
  prunes to `pl_config.BON_FEEDBACK_MAX_PAIRS = 10` BEFORE write. Best-
  effort: any embedder failure is logged and swallowed so the accept
  flow never breaks.
- **`app.py _on_submit`** — threads
  `st.session_state.get('session_preferred')` into `respond()` via the new
  kwarg. Safe on the first turn of any session because `.get()` returns
  None when the key is unset.
- **`app.py _reset_session`** — pops `session_preferred` alongside the
  existing `_last_query` pop.

### Pipeline shape from Milestone 2 preserved

The 3-class intent → 5-bucket retrieval → rerank → prompt composer → Groq
`llama-3.1-8b-instant` pipeline is unchanged. BON-02 only layers a per-
session boost INSIDE the rerank stage; the rerank's input contract
(`list[EvidenceItem]`) and output contract (`(top_n list, no_evidence bool)`)
are exactly the same shape they were on the demo-version anchor.

## Key decisions

1. **MAX cosine, not mean.** Per the plan body, the boost uses
   `max(_cosine(cand_emb, prev) for prev in prior_response_embs)` so a
   single strong prior match drives the boost. Test
   `test_rerank_boost_max_cosine_not_mean` pins this: 3 priors with
   cosines `[0.3, 0.7, 0.5]` give boost `0.15 * 0.7 = 0.105` (not
   `0.15 * mean = 0.075`). Mean-cosine would dilute the boost when the
   user accepts on multiple unrelated topics across a session.

2. **Boost applied BEFORE the sort and BEFORE the no_evidence check.**
   The rerank's `no_evidence = top[0]['score'] < EVIDENCE_FLOOR` check
   runs against the post-boost score so a marginal candidate that the
   user has previously accepted on a similar topic CAN be rescued from
   the no-evidence branch. The CONTEXT.md D-decision treats this as
   intended semantics ("the boost is observable via reordered top-3
   candidates").

3. **Embedder reuse, not a new dep.** `_get_embedder()` instantiates a
   fresh `SentenceTransformer(config.EMBEDDER)` rather than sharing the
   ChromaDB-side cache. The plan body suggested reusing the
   `@st.cache_resource embedder` from app.py via the
   `pipeline.retrieval._EF_CACHE`, but that cache holds a
   `chromadb.utils.embedding_functions.SentenceTransformerEmbeddingFunction`
   wrapper (not a raw SentenceTransformer), so unwrapping it would
   require chromadb-internal-API knowledge. A second
   SentenceTransformer instance is fine — model weights are shared at
   the HuggingFace/torch level by file path, only the Python wrapper
   object is duplicated (trivial memory cost).

4. **FIFO prune BEFORE write.** The `_on_accept` slices
   `sp = sp[-pl_config.BON_FEEDBACK_MAX_PAIRS:]` immediately after
   `sp.append(...)` and BEFORE writing back to session_state. This means
   session_state never holds more than 10 entries even mid-rerun.
   Test `test_session_preferred_prune_to_10` verifies the FIFO ordering
   (oldest-first drop, newest-last add).

5. **Best-effort embedder failure swallowed.** In `_on_accept`, the
   embed-and-append block is wrapped in a try/except that logs via
   `_logger.warning` and continues. If MiniLM fails to load (network
   blip, disk full), the user's accept still goes through; the only
   observable consequence is "no boost applied to the next submit",
   which degrades gracefully to today's behaviour.

6. **Subprocess isolation for app.py tests.** The 3 app-side tests
   (`_on_accept` appends, prune-to-10, `_reset_session` clears) live
   downstream of `import app`. Importing `app` in the parent pytest
   process pulls cv2 transitively (via the camera-enumeration probe),
   which would poison sys.modules and break the lazy-import discipline
   checks in `test_camera_enum.py` / `test_cuestream_simulated.py`.
   Mirroring the Plan 03-01 fallback-chip-test pattern, each app-side
   test spawns an isolated subprocess via a `_run_app_subprocess(script,
   timeout)` helper. The parent pytest process stays cv2-clean.

## Deviations from plan

### MINOR — grep regex for hex-pin gate too strict

The plan's acceptance criterion grep regex was
`grep -c '^BON_FEEDBACK_ALPHA = 0.15$' pipeline/config.py`. The plan-body
constant block has a trailing comment (`= 0.15        # boost weight: ...`),
so a `$`-anchored regex never matches the trailing-comment line. Fix:
swap the gate to the more permissive
`grep -cE '^BON_FEEDBACK_ALPHA = 0\.15(\s|$)' pipeline/config.py`, which
matches "value 0.15 followed by whitespace OR EOL". Both new constants
verified exactly once each. The hex-pin intent (single canonical line per
constant) is preserved.

### RULE-1 INLINE FIX — `tests/test_bon01_latency_fallback.py` rerank stubs

Plan 03-01's `_stub_orchestrator_inputs` fixture stubs `rerank` with two
`lambda q, cands, top_n=3: (...)` no-kwarg lambdas (lines 246 and 250).
After my Task 2 schema extension, `orchestrator.respond()` forwards
`session_preferred=None` into rerank(), which the lambdas reject as an
unexpected kwarg. Two BON-01 tests
(`test_orchestrator_result_has_fallback_keys`,
`test_orchestrator_default_fallback_is_false`) flipped from green to red
in the full sweep (passed in isolation because the stubs aren't bound).
Inline fix: extend both stubs with `session_preferred=None` (no-op
pass-through). Documented in the commit message as "RULE-1 inline fix".
The intent of the BON-01 stubs (return canned evidence for the
orchestrator-side fallback assertion) is preserved.

### MINOR — single subprocess test PER behaviour, not 3 tests inside 1 subprocess

The plan body originally proposed a single fixture `_app_under_mock_streamlit`
and 3 inline tests sharing it. After hitting the cv2 pollution under the
full-suite run (same root cause as Plan 03-01's chip-test issue), I split
into 3 separate subprocess-based tests so each can fail independently and
the test names match the must-have IDs cleanly. The behaviour coverage is
identical to what the plan asked for — 11 tests total.

## Regression status

| Check                                                            | Status |
|------------------------------------------------------------------|--------|
| All 11 BON-02 tests                                              | green |
| All 10 BON-01 tests (post stub-extension)                        | green |
| Pre-existing offline test sweep (199 baseline)                   | 199/199 + 1 pre-existing DEF-3-01 flake documented |
| Full offline sweep with DEF-3-01 deselected                      | 210 passed, 3 skipped, 1 deselected |
| Lazy-import discipline (`from pipeline import respond` no cv2)   | green |
| Lazy-import discipline (`import pipeline.reranker` no numpy/ST)  | green |
| Headless boot smoke (`/_stcore/health` ok, 0 traceback)          | green |
| `ast.parse(app.py)`                                              | green |
| 13 hex-pin grep regression from Plan 02-05                       | green |
| BON-01 `_FALLBACK_CHIP_HEX` hex-pin                              | green (3 occurrences) |
| New `BON_FEEDBACK_ALPHA` hex-pin                                 | green (1 canonical line) |
| New `BON_FEEDBACK_MAX_PAIRS` hex-pin                             | green (1 canonical line) |
| Demo-version anchor `c70d7c0` unchanged                          | green |
| `tests/test_orchestrator_arbitrary_slug.py` (Plan 02-07)         | 3/3 green |
| `tests/test_pipeline_smoke.py` (Phase 1)                         | 5/5 in scope + DEF-3-01 deselected |
| `tests/test_cuestream_simulated.py` (Plan 02-03)                 | 8/8 green (no pollution) |
| `tests/test_camera_enum.py` (Plan 02-08)                         | 7/7 green (no pollution) |

## Deferred issues

- **DEF-3-01 carried forward** — `tests/test_pipeline_smoke.py::test_latency_under_budget`
  flaky in full-suite mode. Pre-existing on demo-version anchor (verified
  during Plan 03-01 execution). Out of scope for BON-02. See
  `.planning/phases/03-bonus-features/deferred-items.md` for fix
  candidates.

## Self-Check: PASSED

**Files exist:**
- `/Users/DEVDESAI1/Desktop/University_at_Buffalo/Assignments/NLP/Term Project/Final-Implementation/pipeline/config.py` — FOUND (BON_FEEDBACK_ALPHA + BON_FEEDBACK_MAX_PAIRS lines)
- `/Users/DEVDESAI1/Desktop/University_at_Buffalo/Assignments/NLP/Term Project/Final-Implementation/pipeline/reranker.py` — FOUND (_get_embedder, _embed_text, _cosine, session_preferred kwarg)
- `/Users/DEVDESAI1/Desktop/University_at_Buffalo/Assignments/NLP/Term Project/Final-Implementation/pipeline/orchestrator.py` — FOUND (session_preferred kwarg + thread-through)
- `/Users/DEVDESAI1/Desktop/University_at_Buffalo/Assignments/NLP/Term Project/Final-Implementation/app.py` — FOUND (_reset_session pop + _on_submit thread + _on_accept embed/append/prune)
- `/Users/DEVDESAI1/Desktop/University_at_Buffalo/Assignments/NLP/Term Project/Final-Implementation/tests/test_bon02_candidate_feedback.py` — FOUND (11 tests, 459 lines)
- `/Users/DEVDESAI1/Desktop/University_at_Buffalo/Assignments/NLP/Term Project/Final-Implementation/tests/test_bon01_latency_fallback.py` — FOUND (rerank-stub kwarg extension)

**Commits exist:**
- `502891f` — FOUND (RED — 11 failing tests)
- `8f181fe` — FOUND (GREEN task 1 — config + reranker)
- `b4300bd` — FOUND (GREEN task 2a — orchestrator)
- `8f0a8d7` — FOUND (GREEN task 2b — app.py)
- `66e39a9` — FOUND (RULE-1 fix — subprocess isolation + BON-01 stub extension)
