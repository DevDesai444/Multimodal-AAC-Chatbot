# Phase 3: Bonus Features - Context

**Gathered:** 2026-05-03
**Status:** Ready for planning
**Mode:** Smart-discuss (autonomous)

<domain>
## Phase Boundary

Layer four BONUS features on top of the working folder-driven AAC chatbot
without breaking the demo-version anchor (commit c70d7c0 on `main`):

1. **BON-01** — Latency-optimised fallback to a smaller Groq model when
   primary call exceeds the latency budget. Surfaces a `fallback` badge in
   the inspector.
2. **BON-02** — Candidate-selection feedback. When the user accepts a
   response, embed it and bias the reranker on subsequent queries in the
   same session via `α·cos(query_embedding, session_preferred_query)`.
3. **BON-03** — Gaze-based retrieval activation. Use MediaPipe iris
   landmarks (468–477) to emit `gaze_hit:<bucket>` when the user holds
   gaze on a fixed UI region for ≥ 1.5s. The hit boosts the bucket prior.
4. **BON-04** — Voice/gesture conflict resolution. **Ship the
   structured-conflict UI fail-safe only** (no whisper-tiny). The
   "I said yes / I said no" button pair next to the cue badge drives the
   same conflict-detection logic that whisper would have driven, so
   BON-04 still satisfies the requirement and the success-criteria fall-
   back path while avoiding the 200MB dependency, mid-demo mic-permission
   prompts, and +2s latency that whisper-tiny would have added.

**Out of scope** (deferred): whisper-tiny audio path, third-party Streamlit
components for gaze region detection.

</domain>

<decisions>
## Implementation Decisions

### BON-04 Audio Conflict Resolution
- **Ship structured-conflict UI only** — no whisper-tiny dependency added.
  Reason: whisper-tiny adds ~200MB, raises a microphone-permission prompt
  on demo day, and adds ~2s latency to a path that already has a 6s
  budget. The ROADMAP §Phase 3 BON-04 spec explicitly defines the
  structured-conflict button pair as a fail-safe; we are shipping that
  fail-safe as the primary implementation.
- **Conflict UI placement** — inline above the 3-candidate row, ONLY when
  conflict is detected (`conflict_detected = True`). When no conflict,
  the row stays clean. The button pair "I said yes" / "I said no" lives
  next to the cue badge; pressing one + having the opposite gesture
  active flips `conflict_detected`. The flagged candidate appears with
  prefix "Did you mean…?".

### BON-03 Gaze-Based Retrieval
- **Predefined static normalized regions** — 5 fixed normalized bboxes
  (one per bucket: family, medical, daily_routine, preferences, social)
  in the sidebar inspector area. Deterministic, no JS bridge, preserves
  the project rule "zero third-party Streamlit components".
- **Gaze hold threshold: 1.5s** (matches ROADMAP exactly).
- **Prior bump on `gaze_hit:<bucket>`: pi[bucket] = 2.0**, decaying by
  0.1 per subsequent query until natural recovery (matches ROADMAP).
- **Force-bucket debug fail-safe** — sidebar dev panel, only visible
  when `?debug=1` is in the URL query string. Drops a hard-coded prior
  override for demo recovery if the gaze pipeline misbehaves on May 6.

### BON-01 Latency Fallback (Claude's Discretion)
- **Concurrency model**: `asyncio.wait_for` wrapping the existing
  blocking `llm_client.complete()` via `asyncio.to_thread`. Matches
  ROADMAP language; doesn't require restructuring the orchestrator
  call chain.
- **Timeout source**: reuse `pipeline.config.LATENCY_GREEN_MS` (already
  defined and exercised by the inspector latency chip). Don't introduce
  a new constant.
- **Fallback model**: `llama-3.2-3b-instant` (matches ROADMAP and
  carried-forward Milestone 2 model availability).
- **Inspector badge**: yellow chip rendered alongside the existing
  latency chip, visible only when `result['fallback']` is True.

### BON-02 Candidate-Selection Feedback (Claude's Discretion)
- **Storage scope**: per-session, in-memory only (not persisted across
  Streamlit restarts). Lives in `st.session_state['session_preferred']`.
  Avoids migration risk; resets on Reset Session.
- **Embedder**: reuse `pipeline.config.EMBEDDER` (currently MiniLM).
  No new dep, dimensions match the rerank score adjustment point.
- **Score weight**: `BON_FEEDBACK_ALPHA = 0.15` added to
  `pipeline/config.py`. Configurable; default matches ROADMAP.
- **Pruning**: keep last `N=10` accepted (query, response) pairs to
  bound memory.

### Cross-Cutting Decisions
- **Demo-version anchor preserved**: All BON code lands additively. No
  changes to existing `pipeline/orchestrator.respond()` signature, no
  changes to existing data_loader / retrieval / reranker public
  functions. Compositional layering only.
- **Lazy-import discipline preserved**: `import pipeline` and
  `import perception` MUST NOT pull cv2 / mediapipe / openai-whisper.
- **No third-party Streamlit components**: rule preserved.
- **Test strategy**: unit tests for each BON module in isolation +
  integration smoke that exercises the full `respond()` path with
  each bonus toggled on/off. Pre-gate hex-pin grep regression for
  the new constants.

### Claude's Discretion
All implementation specifics (file structure within pipeline/, exact
function names, internal data shapes for `session_preferred`, exact
sidebar layout for force-bucket switch) are Claude's call. Any
ambiguity not resolved above defers to existing project conventions
(see `<code_context>`).

</decisions>

<code_context>
## Existing Code Insights

### Reusable Assets
- `pipeline/llm_client.py` — Groq SDK wrapper. BON-01 wraps the
  blocking call here.
- `pipeline/reranker.py` — CrossEncoder rerank. BON-02 hooks the
  score adjustment here.
- `pipeline/bucket_priors.py` — `pi[bucket]` dict. BON-03 calls
  `bump_bucket(bucket, value=2.0)` here on gaze hit.
- `perception/mediapipe_pipeline.py` — already loads face_mesh and
  hands; iris landmarks (468–477) are accessible. BON-03 emits
  `gaze_hit:<bucket>` events via the same CueStream queue.
- `app.py` — inspector, candidate row, sidebar, cue badge. All
  BONUS UI hooks land here.
- `pipeline/config.py` — central constants. New `BON_FEEDBACK_ALPHA`
  lives here.

### Established Patterns
- **Lazy-import discipline**: cv2 and mediapipe imports stay deferred.
  `from perception.mediapipe_pipeline import CueStream` does NOT pull
  the CV stack.
- **`p_config.LATENCY_GREEN_MS=6000` / `LATENCY_YELLOW_MS=8000`** —
  hex-pinned constants exercised by inspector chips. BON-01 reuses
  GREEN_MS as the timeout threshold.
- **`pl_config.BUCKETS`** — locked order family → medical →
  daily_routine → preferences → social. Gaze regions follow this
  order.
- **`_pending_cue_mode` FOLD pattern** — Streamlit safety against
  no-widget-state-mutation-after-instantiation rule. New BON UI
  controls follow the same FOLD pattern when toggleable.
- **`@st.cache_resource` for heavy resources** — embedder, reranker,
  CueStream. BON-02 reuses the cached embedder.

### Integration Points
- `pipeline/orchestrator.respond()` — wraps LLM call → BON-01
  fallback decision lives here. Result dict gains `fallback: bool`
  and (optionally) `fallback_model: str`.
- `pipeline/reranker.rerank()` — accepts new optional kwarg
  `session_preferred: list[(query_emb, response_emb)] | None`. BON-02
  callsite in orchestrator passes the session list.
- `perception/mediapipe_pipeline.CueStream` — emits gaze events as
  a new event type `cue_event = {'type': 'gaze_hit', 'bucket': X}`.
- `app.py` — adds: yellow fallback chip in inspector latency row,
  inline conflict UI ("Did you mean…?" candidate prefix),
  "I said yes" / "I said no" button pair next to cue badge,
  5 gaze region placeholders in the inspector area, sidebar dev
  panel under `?debug=1`.

</code_context>

<specifics>
## Specific Ideas

- BON-04 fail-safe-only path is faster to ship and lower-risk than
  the whisper-tiny full path. The user explicitly chose this in
  smart-discuss to protect the May 3 video deadline and the May 6
  in-class demo (no mic-permission surprises).
- BON-03 static-region approach explicitly preserves the
  "zero third-party Streamlit components" project rule.
- All BON features must respect the demo-version anchor at
  c70d7c0 — additive code only; no breaking changes to existing
  pipeline / perception public surfaces.

</specifics>

<deferred>
## Deferred Ideas

- **Whisper-tiny audio path** for BON-04 — deferred indefinitely.
  Structured-conflict UI satisfies the requirement without the risk.
- **Streamlit-image-coordinates component** for BON-03 gaze regions —
  deferred. Static normalized regions are deterministic and project-
  rule-compliant.
- **Persisted session_preferred** across Streamlit restarts — deferred.
  Per-session memory only; if user wants persistence, capture as a
  later phase.

</deferred>
