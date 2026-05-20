# Requirements — Multimodal AAC Chatbot Phase 3

> Source: course brief (`ProjectTopics_2026_CSE_635__NLP_and_Text_Mining_Final.pdf`, P4)
> + Milestone 2 baseline report (`Milestone2/milestone2_devchira_v1.pdf`).
> Scope window: build May 1, video May 3, paper + in-class demo May 6.

REQ-IDs use `<CAT>-<NN>` format. CAT codes:

| Code | Meaning                          |
|------|----------------------------------|
| RAG  | Retrieval-Augmented core pipeline |
| INT  | Intent / routing                  |
| MEM  | Memory store                      |
| CUE  | Multimodal cue + perception       |
| GEN  | Response generation               |
| EVAL | Evaluation + metrics              |
| UI   | Streamlit demo app                |
| BON  | BONUS (course green-highlighted)  |
| DOC  | Paper / slides / video            |

---

## v1 Requirements (in scope for Phase 3)

### Intent routing (INT)

- [ ] **INT-01**: System classifies each partner utterance into exactly one of {personal, contextual, open-domain} via a zero-shot **LLM router with chain-of-thought reasoning** (Groq llama-3.1-8b-instant).
- [ ] **INT-02**: LLM router achieves ≥ 90% intent accuracy on the 60-query evaluation set (baseline 73.3% with TF-IDF; target reflects fixing the 27% open-domain misroute).
- [ ] **INT-03**: Router falls back to TF-IDF anchor classification (Milestone 2 method) when the LLM call fails, times out, or returns malformed JSON. Fallback path is logged.
- [ ] **INT-04**: Open-domain queries bypass retrieval entirely and route directly to LLM generation with a clearly labelled "no personal evidence" prompt scaffold.

### Memory store + retrieval (MEM, RAG)

- [ ] **MEM-01**: 5 personal-memory buckets (`family`, `medical`, `daily_routine`, `preferences`, `social`) materialise as 5 ChromaDB collections, one per persona.
- [ ] **MEM-02**: Documents embedded with `sentence-transformers/all-MiniLM-L6-v2`. Embeddings persisted under `./chroma_db/<persona_id>/`. Ingestion is idempotent.
- [ ] **MEM-03**: An ablation row evaluates `bge-small-en-v1.5` against `all-MiniLM-L6-v2` on Retrieval P@3 across all 60 queries.
- [ ] **MEM-04**: Bucket hinting from Milestone 2 (keyword → bucket) is preserved as a pre-filter; absence of a hint triggers parallel search across all 5 buckets and merge-by-score.
- [ ] **MEM-05**: Top-K=5 candidates per query feed downstream rerank; K is configurable via `config.py` constants.
- [ ] **RAG-01**: A **cross-encoder reranker** (`cross-encoder/ms-marco-MiniLM-L-6-v2`) jointly scores (query, doc) pairs from MEM-05, returning Top-3 to the prompt composer.
- [ ] **RAG-02**: Reranker latency ≤ 500 ms on a CPU laptop for K=5 candidates. P95 measured during eval.
- [ ] **RAG-03**: Pipeline produces an explicit "no relevant evidence" signal when reranked top-1 score falls below threshold τ; downstream prompt acknowledges absence rather than inventing context.
- [ ] **MEM-06**: Trajectory-aware bucket priors `πb ∈ [0.5, 2.0]` are preserved (carried from baseline). On accept: `πb ← min(2.0, πb + 0.1)`. On reject: `πb ← max(0.5, πb − 0.05)`.

### Multimodal cue + perception (CUE)

- [x] **CUE-01**: **MediaPipe hand-landmark detection** classifies frames into one of {`thumbs_up`, `thumbs_down`, `like` (open hand), `none`} via deterministic finger-state rules. *(Plan 02-02 — `perception.gesture_classifier.classify_hand`)*
- [x] **CUE-02**: **MediaPipe face-mesh detection** classifies smile / head-nod / head-shake / neutral via mouth-corner uplift heuristic and head-pitch / yaw deltas across consecutive frames. *(Plan 02-02 — `perception.affect_classifier.AffectClassifier`)*
- [x] **CUE-03**: A debounce window (default 600 ms) collapses raw frame events into discrete cue events to avoid jitter. *(Plan 02-02 — `perception.debounce.debounce`)*
- [x] **CUE-04**: The cue resolver maps each cue event to a stylistic constraint string by reading the active persona's `cue_calibration` profile. Cues with no calibration map to `"no constraint"`. *(Plan 02-03 — producer-side `'neutral'` fallback in `perception.mediapipe_pipeline.CueStream.latest_cue()` when no fresh cue has fired. Consumer half — wiring `latest_cue()` into `respond()` — closes in Plan 02-05.)*
- [x] **CUE-05**: A simulated-cue fallback mode (reading from a JSONL log, as in Milestone 2) is selectable via the UI toggle, and is the only mode used during headless evaluation. *(Plan 02-02 — `perception.simulated_cue.SimulatedCueSource`)*
- [x] **CUE-06**: Cue events are timestamped and aligned to the most recent partner utterance within a 2 s window for the prompt composer. *(Plan 02-03 — `perception.mediapipe_pipeline.CueStream.latest_cue()` overrides any cached event older than `CUE_FRESHNESS_MS = 2000` ms to `'neutral'` while preserving the actual age in the second tuple slot.)*

### Response generation (GEN)

- [ ] **GEN-01**: Augmented prompt is composed of: system instruction (profile + cue constraint), retrieved evidence (top-3 docs), conversation history (last 4 turns), and the partner query — in that exact order, structured per Milestone 2 layout.
- [ ] **GEN-02**: Primary generation calls Groq `llama-3.1-8b-instant` with `temperature=0.4`, `max_tokens=120`.
- [ ] **GEN-03**: System produces 3 candidate responses per partner turn (sampled at higher temperature, T=0.7) for the user to pick from. Top-1 is the default-accepted response.
- [ ] **GEN-04**: All generation calls record latency, prompt-token count, and output-token count. Logs persist to `outputs/run.log`.

### Faithfulness + safety (EVAL)

- [x] **EVAL-01**: An **NLI cross-encoder entailment model** (`cross-encoder/nli-deberta-v3-small` or equivalent) scores whether each response sentence is entailed, neutral, or contradicted by the union of retrieved evidence + persona profile. *(Plan 04-01 — `eval/faithfulness.py::score_response()` ships the cross-encoder/nli-deberta-v3-small scorer with lazy load via `_get_nli_model()`, regex sentence split, vacuous-truth contracts on empty response/premise, and 9 offline tests covering the full entailment matrix.)*
- [x] **EVAL-02**: Faithfulness metric = fraction of response sentences with entailment label `entailment` ∨ `neutral`. Hallucination rate = fraction with `contradiction`. *(Plan 04-01 + 04-02 — `score_response` returns `{faithfulness, hallucination_rate, n_sentences}`; `eval/run_eval.py::_aggregate` rolls them up into `aggregate.faithfulness_mean` + `aggregate.hallucination_rate_mean` over the 60-query sweep.)*
- [x] **EVAL-03**: Eval suite reports per-persona and aggregate: intent accuracy, P@3, bucket hit rate, NLI faithfulness, hallucination rate, mean + P95 latency, multimodal alignment (cue → tone correctness on a 20-cue subset). *(Plan 04-02 — `eval/run_eval.py` writes `outputs/phase3_results.json` with `aggregate` + `per_persona` + 60-row `per_query` blocks; `eval/cue_alignment_subset.json` drives the rule-based 20-cue alignment metric. JSONL crash-resume at `outputs/eval_run_<ts>.jsonl`.)*
- [x] **EVAL-04**: Ablation table includes: (a) TF-IDF baseline vs dense retrieval, (b) no-rerank vs cross-encoder rerank, (c) MiniLM vs bge-small embeddings, (d) entity-overlap vs NLI faithfulness scorer. *(Plan 04-03 — `eval/ablations.py` produces `outputs/ablations.json` with 5 rows: A1 intent-router TF-IDF vs LLM, A2-P3 + A2-FAITH no-rerank vs rerank, A3 MiniLM vs bge-small (separate ChromaDB slug — main collections byte-stable), A4 entity-overlap vs NLI on cached responses (zero new Groq calls). Save-restore try/finally guarantees no `pipeline.config` state leaks.)*
- [x] **EVAL-05**: Plots produced and saved to `outputs/plots/`: improvement deltas vs baseline (bar chart), latency CDF, ablation comparison. *(Plan 04-04 — `eval/plots.py` ships 4 PNG helpers (`baseline_vs_phase3.png`, `latency_cdf.png` w/ P95 axvline + 6 s budget marker, `ablation_p3.png`, `intent_per_class.png`) behind a lazy matplotlib import + Agg headless backend; `eval/__main__.py` ships the single-command orchestrator chaining run_eval → ablations → plots. `M2_BASELINE` constant pinned to STATE.md "Carried Forward" baseline numbers; numeric guard test fails on drift. Outputs land at `outputs/*.png` per CONTEXT.md decisions (the original `outputs/plots/` subdir was decided away during 04-CONTEXT planning).)*

### Streamlit demo app (UI)

- [x] **UI-01**: User selects active persona from a dropdown (3 options). *(Plan 02-04 — `app.py` `st.selectbox("Persona", PERSONA_IDS, format_func=_persona_label, ...)` with three labels: "Alex (ALS)", "Maria (CP)", "Jamie (ASD)". Persona-switch detected via `_active_persona_id` shadow key triggers `reset_priors` + `_reset_session`.)*
- [x] **UI-02**: Live webcam tile displays current frame plus a green/red badge showing latest detected cue (e.g. `thumbs_up @ 2.1s`). *(Plan 02-04 — `app.py` webcam tile via `@st.cache_resource(_cue_stream)` factory keyed by `(persona_id, mode)`; cue badge has three states (`cue: — (waiting)` / `cue: neutral (stale)` / `cue: {label} @ {age:.1f}s ago`) gated on `cs.has_fired()`.)*
- [x] **UI-03**: A toggle switches between "Live MediaPipe" and "Simulated cue log" modes. *(Plan 02-04 — `app.py` `st.radio("Cue source", ["Live MediaPipe", "Simulated cue log"], horizontal=True, key="cue_mode", disabled=live_disabled)`. Whole-widget disable + yellow warning banner when LIVE-mode RuntimeError fires; `_pending_cue_mode` FOLD downgrades safely.)*
- [x] **UI-04**: Partner-input text box submits an utterance to the pipeline; response appears within 6 s. *(Plan 02-05 — `app.py` `st.form("partner_form", clear_on_submit=False)` wraps `st.text_input("Partner says:", key="partner_q", placeholder='e.g. "Want to watch a movie tonight?"')` and a primary `st.form_submit_button("Submit", type="primary")`; Enter inside the text input triggers the same submit handler as the click. `_on_submit(query)` wraps `pipeline.respond(...)` in `with st.spinner("Generating candidates…")` per UI-SPEC verbatim copy. Try/except renders `st.error(...)` with UI-SPEC error-banner copy without clearing `last_response` so previous candidates remain visible. Response-within-6s **expected** by inspection (Phase 1 warm-state P95 latency 236 ms offline; cumulative end-to-end including Groq round-trip is observed ~2-3 s in Phase 1 smoke); visual confirmation of the 6-s budget is part of the deferred May 5 manual demo dry-run.)*
- [x] **UI-05**: Three candidate responses display side-by-side; user clicks the preferred candidate to accept (drives bucket prior update). *(Plan 02-05 — `app.py` `_render_candidates(last)` paints `st.columns(3, gap="medium")` with each column wrapping its candidate in a bordered `st.container(border=True)` and a primary `st.button("Accept", type="primary", key=f"accept_{n}")`. `_on_accept(n, response_text, top_bucket)` calls `accept_feedback(persona_id, top_bucket)` guarded by `if top_bucket:` so the open-domain `evidence=[]` branch does NOT bump any bucket; appends `{"partner": _last_query, "aac": response_text}` to history, truncates to `pl_config.CONV_WINDOW=4`, fires `st.toast("Candidate {n} accepted.", icon="✓")`, and reruns. Visual confirmation of the side-by-side layout + the live bar-chart bump is part of the deferred May 5 manual demo dry-run.)*
- [x] **UI-06**: A right-side inspector panel shows: retrieved top-3 evidence with scores, intent class with confidence, applied cue constraint, and per-stage latency badges. *(Plan 02-05 — `app.py` `_render_inspector(last)` renders five sections in fixed UI-SPEC order: (1) intent chip via `_intent_chip_html` with base color preserved + amber 2px left border on `intent_fallback_used`; (2) cue constraint with em-dash placeholder when empty; (3) Top-3 evidence with three branches (open-domain UI-SPEC line 201 verbatim copy, no-evidence UI-SPEC line 202 warning-amber copy with `τ = pl_config.EVIDENCE_FLOOR=0.15`, normal evidence loop with bucket-colored 4px left borders); (4) 5 latency chips for `("router", "retrieve", "rerank", "generate", "total")` all sharing the same `_latency_token(total_ms)` (green / yellow / red) computed from `p_config.LATENCY_GREEN_MS=6000` / `p_config.LATENCY_YELLOW_MS=8000`; (5) bucket-prior bar chart via `_render_bucket_prior_chart(persona_id)` with x-axis order locked to `pl_config.BUCKETS` (family → medical → daily_routine → preferences → social — NOT alphabetised). All UI-SPEC hex codes pinned to their semantic roles in dictionary literals (`_INTENT_HEX`, `_LATENCY_HEX`, `_BUCKET_HEX`, `_INTENT_FALLBACK_BORDER`); 13 context-aware grep checks all return 1. Inspector NOT collapsed into `st.expander` (UI-SPEC explicitly forbids; `grep -c 'st.expander' app.py` → 0). Visual confirmation of the latency-chip color transitions and bucket-prior bar updates is part of the deferred May 5 manual demo dry-run.)*
- [x] **UI-07**: A "reset session" button clears conversation history, bucket priors, and gaze trajectory state. *(Plan 02-05 amendment + Plan 02-04 button wiring — Plan 02-04 wired the Reset button in `_render_left` to call `_reset_session(st.session_state)` + `reset_priors(persona_id)` + `st.toast("Session reset.", icon="✓")` + `st.rerun()`. Plan 02-05 amends `_reset_session` in place by adding `state.pop("_last_query", None)` after the `last_cue_age_s` clear (issue #6 closure) so a Reset cannot leave a stale partner query stamp attached to the next history append. The helper now clears `history`, `last_response`, `last_cue_label`, `last_cue_age_s`, and `_last_query`; bucket priors are cleared by the parallel `reset_priors(persona_id)` call. Gaze trajectory state is a Phase 3 BON-03 surface and will plug into the same helper when implemented. Visual confirmation of the Reset-then-resubmit regression check (issue #6 — second-query history entry's partner field reflects the SECOND query, not the first) is part of the deferred May 5 manual demo dry-run.)*
- [x] **UI-08**: App launches via `streamlit run app.py` and reads API keys from `.env` (Groq); never hard-codes secrets. *(Plan 02-04 — `app.py` reads `os.environ.get("GROQ_API_KEY")` at render time; missing key surfaces destructive `st.error(...)` banner with UI-SPEC verbatim copy. No hard-coded keys; `.env.example` from Phase 1 documents the variable. Headless boot smoke green at `python3 -m streamlit run app.py --server.headless true --server.port 8501`.)*

### BONUS (BON) — selected by user

- [ ] **BON-01 (B1: Latency fallback)**: When the primary Groq call exceeds a `LATENCY_THRESHOLD_MS` (default 5000), the orchestrator cancels and re-issues to a faster fallback model (`llama-3.2-3b-instant` on Groq, or `llama-3.1-8b-instant-128k`). Fallback events are surfaced as a UI badge.
- [ ] **BON-02 (B2: Candidate-selection feedback)**: Clicking a candidate response (a) applies the bucket-prior accept update, *and* (b) appends a "session-preferred response" embedding into a per-session in-memory store that boosts re-rank for similar future queries within the same conversation.
- [ ] **BON-03 (B3: Gaze-based retrieval activation)**: MediaPipe iris tracking detects sustained gaze (≥ 1.5 s) on a UI-tagged region (e.g. a "Family photos" widget). A gaze hit forces `πb ← 2.0` for the corresponding bucket for the next query, then decays.
- [ ] **BON-04 (B4: Voice/gesture conflict resolution)**: Optional microphone capture (off by default; activated via UI toggle) records a 2 s clip after the partner utterance. If a Whisper-tiny transcript of the user's vocalisation contradicts the simultaneous gesture (e.g. headshake + "yeah"), the system surfaces a "Did you mean…?" clarification candidate before committing the response.

### Paper, slides, video (DOC)

- [x] **DOC-01**: ACL-format LaTeX paper, ≤ 5 pages, with sections: Problem, Data, Architecture, Experiments + Ablations, Error Analysis, Conclusion + Limitations. Reuses Milestone 2 prose where unchanged.
- [x] **DOC-02**: Paper includes figures: system diagram (updated for Phase 3), baseline-vs-Phase 3 metric bar chart, ablation table, latency CDF, sample transcript table.
- [ ] **DOC-03**: Demo video (≈ 3–5 min) recorded and submitted by 2026-05-03. Shows: persona switch, live cue detection (thumbs-up + headshake), partner query → 3 candidates → selection → re-rank update, evidence inspector, latency-fallback trigger.
- [ ] **DOC-04**: Slide deck (.pptx, ~10 slides) for in-class May 6 demo: problem, architecture, key results, live demo segment, lessons learned.
- [ ] **DOC-05**: Submission zip: `ProjectPhase3_<UBid>.zip` containing `app.py`, `pipeline/`, `perception/`, `eval/`, `data/`, `requirements.txt`, `README.md`, paper PDF, slides .pptx.

---

## v2 Requirements (deferred — not in Phase 3)

- Persistent multi-session memory beyond bucket priors (e.g. long-term user preference learning).
- Real (non-synthetic) AAC user data with IRB approval.
- Mobile / native AAC tablet client.
- TTS / STT pipeline integrated end-to-end (only stub used in B4 if needed).
- Cloud deployment (Streamlit Cloud / HF Spaces) — currently optional polish if time remains May 5.
- Beating SOTA on benchmark datasets — story is architectural, not a metric race.
- Fine-tuning any model.

## Out of Scope (will not build)

- ❌ The flawed `Multimodal AAC Implementation/` folder is not imported, ported, or benchmarked. Reason: user flagged as flawed implementation.
- ❌ Auth, multi-user, rate limiting. Reason: single-user demo.
- ❌ Persistent storage of user data outside `./chroma_db/`. Reason: privacy + scope.
- ❌ Real AAC user studies. Reason: no IRB, course explicitly authorises synthetic data.
- ❌ Browser-side MediaPipe.js. Reason: user chose Python backend.

---

## Quality Bar for Each Requirement

A requirement is "done" when:

1. Code path exists and is exercised by either a smoke test or an eval run.
2. Behaviour is observable from the Streamlit UI (for UI/CUE/GEN/BON requirements) **or** appears in `outputs/phase3_results.json` (for EVAL/INT/MEM/RAG requirements).
3. The Phase 3 paper section that describes the requirement has at least one supporting figure or table row.
4. No secret hard-coding; no fallback that silently swallows errors without logging.

---

## Traceability

| REQ-ID    | Phase | Status |
|-----------|-------|--------|
| INT-01    | P1    | open   |
| INT-02    | P1    | open   |
| INT-03    | P1    | open   |
| INT-04    | P1    | open   |
| MEM-01    | P1    | open   |
| MEM-02    | P1    | open   |
| MEM-03    | P1    | open   |
| MEM-04    | P1    | open   |
| MEM-05    | P1    | open   |
| MEM-06    | P1    | open   |
| RAG-01    | P1    | open   |
| RAG-02    | P1    | open   |
| RAG-03    | P1    | open   |
| GEN-01    | P1    | open   |
| GEN-02    | P1    | open   |
| GEN-03    | P1    | open   |
| GEN-04    | P1    | open   |
| CUE-01    | P2    | done (02-02) |
| CUE-02    | P2    | done (02-02) |
| CUE-03    | P2    | done (02-02) |
| CUE-04    | P2    | done (02-03) |
| CUE-05    | P2    | done (02-02) |
| CUE-06    | P2    | done (02-03) |
| UI-01     | P2    | done (02-04) |
| UI-02     | P2    | done (02-04) |
| UI-03     | P2    | done (02-04) |
| UI-04     | P2    | done (02-05) — visual demo confirmation deferred to May 5 dry-run |
| UI-05     | P2    | done (02-05) — visual demo confirmation deferred to May 5 dry-run |
| UI-06     | P2    | done (02-05) — visual demo confirmation deferred to May 5 dry-run |
| UI-07     | P2    | done (02-05 amendment + 02-04 button wiring) — visual demo confirmation deferred to May 5 dry-run |
| UI-08     | P2    | done (02-04) |
| BON-01    | P3    | open   |
| BON-02    | P3    | open   |
| BON-03    | P3    | open   |
| BON-04    | P3    | open   |
| EVAL-01   | P4    | done (04-01) |
| EVAL-02   | P4    | done (04-01 + 04-02) |
| EVAL-03   | P4    | done (04-02) |
| EVAL-04   | P4    | done (04-03) |
| EVAL-05   | P4    | done (04-04) |
| DOC-01    | P5    | done (05-03) |
| DOC-02    | P5    | done (05-03) |
| DOC-03    | P5    | open   |
| DOC-04    | P5    | open   |
| DOC-05    | P5    | open   |
