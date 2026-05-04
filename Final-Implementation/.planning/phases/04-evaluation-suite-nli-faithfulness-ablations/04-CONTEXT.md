# Phase 4: Evaluation Suite + NLI Faithfulness + Ablations - Context

**Gathered:** 2026-05-03
**Status:** Ready for planning
**Mode:** Compressed smart-discuss (autonomous; YOLO; ROADMAP highly prescriptive)

<domain>
## Phase Boundary

A reproducible eval pipeline that produces every number and plot the
ACL paper cites, using the 3 carried-forward persona fixtures
(`data/aac_user_0{1,2,3}/`) as canonical eval folders. Output:

1. **`outputs/phase3_results.json`** — matches `Milestone2/outputs/baseline_results.json`
   shape plus new fields (`hallucination_rate`, `multimodal_alignment`,
   embedding/rerank toggles).
2. **`outputs/ablations.json`** — 4 rows: A1 TF-IDF vs dense MiniLM (P@3),
   A2 dense+no-rerank vs dense+rerank (P@3, faithfulness), A3 dense MiniLM
   vs dense bge-small-en-v1.5 (P@3), A4 entity-overlap (M2) vs NLI
   faithfulness on the same response set.
3. **`outputs/baseline_vs_phase3.png`** — grouped bar chart, per-metric.
4. **`outputs/latency_cdf.png`** — CDF of end-to-end latency, with P95 marker.
5. **`outputs/ablation_p3.png`** — bar chart of P@3 across ablation conditions.
6. **`outputs/intent_per_class.png`** — per-class accuracy stacked bar.

The Phase 3 BONUS code shipped on `main` (BON-01..04) is included in the
"Phase 3" condition. Baseline is the Milestone 2 anchor.

**Out of scope:** any change to the production app.py / pipeline / perception
modules. Phase 4 is read-only over the existing pipeline.

</domain>

<decisions>
## Implementation Decisions

### Eval Fixtures (locked by CLAUDE.md hard rules)
- **Use `data/aac_user_0{1,2,3}/`** — the 3 carried-forward persona fixture
  folders. Each has `profile.json`, `memories.json`, `eval_queries.json`
  (20 queries × 3 = 60 total). These are the canonical paper-eval
  fixtures per the post-pivot rules.
- **Mode:** simulated cue (deterministic, reproducible). No live MediaPipe
  during eval.
- **Concurrency:** sequential `respond()` calls. No async batching. Reason:
  Groq tier rate limits, and the existing orchestrator is sync.

### NLI Scorer (ROADMAP §Phase 4 build order #1)
- **Model:** `cross-encoder/nli-deberta-v3-small` (lazy-loaded; cached via
  sentence-transformers).
- **Splitting:** sentences via simple regex (`r'(?<=[.!?])\s+'`); skip empty
  sentences after strip.
- **Premise:** concatenated `evidence_text + " " + profile_summary` where
  profile_summary is `display_name + role + ", ".join(top_3_tags)` from
  the profile JSON.
- **Hypothesis:** each response sentence.
- **Score formula:**
  - `faithfulness = (entailment + neutral) / total_sentences`
  - `hallucination_rate = contradiction / total_sentences`
- **Edge cases:** if response has 0 sentences after split, faithfulness =
  1.0 and hallucination_rate = 0.0 (vacuous truth, NOT NaN).

### Eval Harness (ROADMAP §Phase 4 build order #2)
- **Path:** `eval/run_eval.py` — executable as `python -m eval.run_eval`.
- **Per-query record:** `{persona_id, query, gold_intent, gold_bucket,
  predicted_intent, predicted_top_bucket, top_3_evidence, response_text,
  per_stage_latency_ms, total_latency_ms, faithfulness, hallucination_rate,
  multimodal_alignment, fallback_triggered}`.
- **Multimodal alignment:** ROADMAP build order #2 sub-bullet — pre-defined
  20-cue subset (`eval/cue_alignment_subset.json`) where the gold style is
  known. Rule-based: thumbs_up → response must NOT start with negative
  sentiment word ({"no", "don't", "can't", "won't", "shouldn't"}); head_shake
  → response must NOT start with affirmative ({"yes", "sure", "absolutely"}).
- **Aggregates:** intent accuracy, P@3, bucket hit rate, mean/P95 latency,
  faithfulness mean, hallucination_rate mean, multimodal_alignment %.
- **Time budget:** Groq calls cost wall time. With 60 queries × Phase 3
  condition only ≈ 60 LLM calls × 1-3s ≈ 2-3 min. Ablations add 3-4× that
  (A1, A2, A3 add eval runs). Budget total: 15-20 min for full sweep.
  ROADMAP says "within 10 minutes" — tight but feasible if Groq is healthy.

### Ablations (ROADMAP §Phase 4 build order #3)
- **Path:** `eval/ablations.py` — executable as `python -m eval.ablations`.
- **A1** TF-IDF (M2 anchor router) vs dense MiniLM (Phase 3) on **P@3**.
  Reuses `pipeline/intent_router.py` TF-IDF fallback path; toggled via env
  flag or config override.
- **A2** dense + no-rerank vs dense + cross-encoder rerank on **P@3 +
  faithfulness**. Toggled via `pipeline/config.RERANK_TOP=0` shortcut path
  in reranker.
- **A3** dense MiniLM vs dense bge-small-en-v1.5 on **P@3**. Embedder
  toggled via `EMBEDDER` config flag — re-ingests ChromaDB into a separate
  collection slug to avoid clobbering the demo state.
- **A4** entity-overlap faithfulness (M2) vs NLI faithfulness on the same
  response set. No re-eval — re-scores the cached responses from the main
  run with both metrics.
- **Output row shape:** `{ablation_id, condition_a, condition_b,
  metric_name, value_a, value_b, delta, n_queries}`.

### Plots (ROADMAP §Phase 4 build order #4)
- **Library:** matplotlib only (already in requirements.txt). NO seaborn,
  plotly, or third-party styling libs.
- **Style:** seaborn-style defaults via `plt.style.use("seaborn-v0_8-whitegrid")`
  if available, else default. Font: matplotlib default. DPI: 150 for paper.
- **Output paths:** `outputs/baseline_vs_phase3.png`, `outputs/latency_cdf.png`,
  `outputs/ablation_p3.png`, `outputs/intent_per_class.png`. PNG, not PDF.
- **Reproducibility:** plot scripts read JSON outputs (`phase3_results.json`,
  `ablations.json`) — re-runnable without re-evaling.

### Results JSON Shape
- `outputs/phase3_results.json` keys: `aggregate` (intent_accuracy, P@3,
  bucket_hit_rate, faithfulness_mean, hallucination_rate_mean,
  multimodal_alignment_pct, mean_latency_ms, p95_latency_ms),
  `per_persona` (same keys per persona_id), `per_query` (full per-query
  records from the harness), `config_snapshot` (EMBEDDER, RERANK_TOP,
  LATENCY_GREEN_MS, BON_FEEDBACK_ALPHA, GAZE_PRIOR_BUMP, FALLBACK_LLM_MODEL),
  `commit_sha` (git rev-parse HEAD at run time), `wall_time_seconds`.

### Cross-Cutting
- **Demo-version anchor c70d7c0 stays stable.** Phase 4 is additive code in
  `eval/` only. No production pipeline edits.
- **Lazy-import discipline preserved** — `import eval` MUST NOT pull NLI
  model or matplotlib at import time.
- **Cached intermediates:** the eval harness writes a per-query JSONL log
  at `outputs/eval_run_<timestamp>.jsonl` so a crash mid-run doesn't waste
  the work. Plots and aggregates are computed from the latest complete
  JSONL.
- **Reproducibility:** all eval calls use simulated cue (deterministic),
  fixed seed for any random sampling, same temperature (T=0.4) as M2.
- **No fine-tuning** (CLAUDE.md hard rule preserved).

### Claude's Discretion
File-internal naming, exact docstrings, log format, plot color palette
(within matplotlib defaults), test count per module — Claude's call.
Any ambiguity defers to existing project conventions.

</decisions>

<code_context>
## Existing Code Insights

### Reusable Assets
- `pipeline/orchestrator.respond()` — primary eval entry point. Call with
  `persona_id`, query, `cue_event=None or simulated`, and read RespondResult.
- `pipeline/intent_router.py` — has both LLM router and TF-IDF fallback;
  A1 toggles between them.
- `pipeline/reranker.py` — `rerank()` accepts `session_preferred=None`
  default; A2 toggles by setting `RERANK_TOP=0` (shortcut returns top-K
  unranked).
- `pipeline/retrieval.py` — accepts EMBEDDER per call; A3 swaps embedder
  and writes to a separate collection slug.
- `pipeline/config.py` — central knobs (EMBEDDER, RERANK_TOP, BUCKETS,
  LATENCY_GREEN_MS, BON_FEEDBACK_ALPHA, FALLBACK_LLM_MODEL).
- `data/aac_user_0{1,2,3}/eval_queries.json` — 60 labelled queries (20 per
  persona) with `gold_intent` and `gold_bucket`.
- Milestone 2 baseline numbers (in STATE.md "Carried Forward") — anchor
  for delta computation.

### Established Patterns
- **Lazy-import discipline** — pipeline / perception / app.py never pull cv2
  / mediapipe / heavy NLI at import time. Phase 4 follows: NLI model loaded
  inside the `score_response()` function, matplotlib imported inside
  `make_plots()`.
- **Hex-pin grep** — new constants registered with grep regression test
  (e.g., `EVAL_NLI_MODEL`, `ABLATION_BGE_MODEL`).
- **`pl_config.BUCKETS`** — locked order family → medical → daily_routine
  → preferences → social. Per-bucket plots and ablations follow this order.

### Integration Points
- `eval/run_eval.py` — top-level harness; orchestrates respond() calls,
  writes JSONL log, writes phase3_results.json.
- `eval/ablations.py` — runs A1..A4; writes ablations.json.
- `eval/plots.py` — reads outputs JSON, writes 4 PNGs.
- `eval/faithfulness.py` — NLI scorer (matches ROADMAP §Phase 4 build
  order #1 path).
- `pipeline/faithfulness.py` (alternate) — ROADMAP says "pipeline/" but
  putting eval-only code in pipeline/ violates "additive code only" for
  Phase 4. Decision: eval/faithfulness.py (in eval/, not pipeline/).
- `tests/test_eval_faithfulness.py`, `tests/test_eval_run.py`,
  `tests/test_eval_ablations.py`, `tests/test_eval_plots.py` — unit
  coverage for each module.

</code_context>

<specifics>
## Specific Ideas

- The 3 persona fixtures live on as the eval-canonical folders even after
  the post-pivot folder-picker product surface. `register_folder` is called
  on each at eval startup so `respond()` resolves them via the same code
  path the demo uses.
- A1 (TF-IDF vs MiniLM) compares retrieval — TF-IDF here is the M2 anchor
  router for *intent*, not retrieval. Adjust naming: A1 is intent-router
  TF-IDF vs Phase 3 LLM; A2 is the retrieval no-rerank vs rerank. The
  ROADMAP slightly mis-labels A1; the planner should label correctly.
- A4 reuses the cached responses; no extra LLM cost.
- The eval harness must tolerate Groq transient errors with retry-once-
  then-skip-and-log. A skipped query counts as `predicted_intent="ERROR"`
  in aggregates; the aggregate report flags skip count.
- Paper writing in Phase 5 will reference `outputs/phase3_results.json`
  fields by name; the JSON shape is API-stable for downstream LaTeX
  generation.

</specifics>

<deferred>
## Deferred Ideas

- **Live demo eval against folder-picker product surface** — deferred.
  Eval uses canonical fixtures only.
- **PDF plot output** — deferred. PNG only for now (paper figure tooling
  in Phase 5 handles conversion if needed).
- **Statistical significance tests** — deferred. Paper claims deltas;
  formal p-values not in scope.

</deferred>
