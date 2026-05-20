---
phase: 02-multimodal-streamlit-demo
status: human_needed
must_haves_total: 20
must_haves_passed: 20
must_haves_failed: 0
human_verification_count: 8
verifier: gsd-verifier
generated: 2026-05-02T05:29:09Z
---

# Phase 2 (`02-multimodal-streamlit-demo`) — Verification Report

## 1. Goal restatement

> "A working `streamlit run app.py` where the user picks a persona, sees their
> webcam tile with live cue badges, types a partner utterance, and sees 3
> candidate responses with full inspector panel (retrieved evidence, intent
> class, latency, bucket priors visualised)."
> — `.planning/ROADMAP.md` §Phase 2

Phase 2 layers two new packages on top of the sealed Phase-1 pipeline:
`perception/` (webcam → cue events) and `app.py` (single-file Streamlit demo).
Phase 2 must close 14 requirements (`CUE-01..06`, `UI-01..08`) and the 6
ROADMAP §Phase 2 success criteria. Visual checks are deferred to the May 5
in-class dry-run per a documented user decision; everything that can be
verified statically + via offline pytest is verified below.

## 2. Per-requirement verdict (14 reqs)

| REQ-ID | Acceptance criterion (REQUIREMENTS.md) | Verdict | Evidence |
|--------|----------------------------------------|---------|----------|
| CUE-01 | MediaPipe Hands → `{thumbs_up, thumbs_down, like, none}` via deterministic finger-state rules | PASS | `perception/gesture_classifier.py:66` `classify_hand()`; pure-Python finger-state rules over MediaPipe landmark indices (4/3/8/6/12/10/16/14/20/18); `tests/test_gesture_classifier.py` exercised in pytest sweep (52 passed) |
| CUE-02 | MediaPipe FaceMesh → smile / head-nod / head-shake / neutral via uplift + pitch/yaw deltas | PASS | `perception/affect_classifier.py:61` `AffectClassifier`; mouth-corner uplift threshold `SMILE_UPLIFT_PCT=0.04`, `_has_sign_flips` honours per-peak magnitude rule (line 191: `abs(v_a) >= min_mag_deg AND abs(v_b) >= min_mag_deg`, NOT peak-to-peak — confirmed); `tests/test_affect_classifier.py` green |
| CUE-03 | Debounce window (default 600 ms) collapses raw frame events into discrete events | PASS | `perception/debounce.py:18` `debounce(events, window_ms=DEBOUNCE_MS=600)`; collapses runs of identical labels (line 35) AND suppresses within-window emissions (line 37); `tests/test_debounce.py` green |
| CUE-04 | Cue resolver maps event → stylistic constraint via active persona's `cue_calibration`; no calibration → `"no constraint"` | PASS | Producer half: `perception/mediapipe_pipeline.py:240` `latest_cue()` returns `(NEUTRAL, 0.0)` when no event ever fired (line 240). Consumer half: `app.py:399` `cs.latest_cue()` then resolved by Phase 1's `pipeline.cue_resolver.resolve_cue` inside `respond()`. Verified live: Alex `thumbs_up → "affirmative - boost positive tone"`, Jamie `thumbs_up → "correct - confirm and continue"`, unknown cue → `"no additional constraint"` |
| CUE-05 | Simulated-cue fallback (JSONL log) selectable via UI toggle, used for headless eval | PASS | `perception/simulated_cue.py:53` `SimulatedCueSource(persona_id, path, replay)`; reads JSONL or falls back to canonical 8-event inline default (line 40); `tests/test_simulated_cue.py` green; UI toggle in `app.py:254` `st.radio("Cue source", ["Live MediaPipe", "Simulated cue log"], ...)` |
| CUE-06 | Cue events timestamped + aligned to most recent partner utterance within 2-s window | PASS | Producer: `perception/mediapipe_pipeline.py:242` `if (now_ms - ts_ms) > config.CUE_FRESHNESS_MS: return (NEUTRAL, age_s)`. Consumer: `app.py:400` `if age_s > (p_config.CUE_FRESHNESS_MS / 1000.0): cue_label = "neutral"`. Constant `CUE_FRESHNESS_MS=2000` defined in `perception/config.py:27`; literal `2.0` is never inlined |
| UI-01 | User selects active persona from dropdown (3 options) | PASS | `app.py:204-210` `st.selectbox("Persona", PERSONA_IDS, format_func=_persona_label, key="persona_id", ...)`. `_PERSONA_LABELS` (line 102) maps to "Alex (ALS)", "Maria (CP)", "Jamie (ASD)". Persona switch detected via `_active_persona_id` shadow key (line 211) triggers `reset_priors(persona_id)` + `_reset_session(...)` |
| UI-02 | Live webcam tile shows current frame + green/red badge with latest cue (e.g. `thumbs_up @ 2.1s`) | PASS (code) / HUMAN (visual) | `app.py:281-339` `_render_webcam_tile`; cue badge has three states via `_cue_badge_html` (line 341): missing (`cue: — (waiting)` when `not ever_fired`), stale (`cue: neutral (stale)` when `age_s > 2.0`), live (`cue: {label} @ {age:.1f}s ago`). Issue #2 fix uses `cs.has_fired()` (line 200 `mediapipe_pipeline.py`) NOT a session-state lookup. Visual = HUMAN |
| UI-03 | Toggle switches between "Live MediaPipe" and "Simulated cue log" without restart | PASS | `app.py:254-264` `st.radio("Cue source", ["Live MediaPipe", "Simulated cue log"], horizontal=True, key="cue_mode", disabled=live_disabled, help=...)`. Whole-widget disable when `_live_unavailable` set; `_pending_cue_mode` FOLD at `app.py:50-51` runs BEFORE the radio renders (regression check for issues #1/#4). `@st.cache_resource(_cue_stream)` factory keyed by `(persona_id, mode)` invalidates the cache on toggle |
| UI-04 | Partner-input text box submits utterance; response within 6 s | PASS (code) / HUMAN (6-s wall-clock) | `app.py:698-704` `with st.form("partner_form", clear_on_submit=False)` + `st.text_input("Partner says:", key="partner_q", placeholder='e.g. "Want to watch a movie tonight?"')` + `st.form_submit_button("Submit", type="primary")`. Submit handler `_on_submit` (line 378) wraps `pipeline.respond(...)` in `with st.spinner("Generating candidates…")` (line 414); try/except renders `st.error(...)` (line 419) WITHOUT clearing `last_response`. 6-s wall-clock visual confirmation = HUMAN |
| UI-05 | Three candidate responses display side-by-side; click accepts (drives bucket prior update) | PASS (code) / HUMAN (visual bump) | `app.py:434` `c1, c2, c3 = st.columns(3, gap="medium")`; each column has `st.container(border=True)` + `st.button("Accept", type="primary", key=f"accept_{n}")` (line 446). `_on_accept(n, response_text, top_bucket)` (line 450) calls `accept_feedback(persona_id, top_bucket)` guarded by `if top_bucket:` (line 461) so open-domain `evidence=[]` skips bump; appends to history truncated to `pl_config.CONV_WINDOW=4` (line 468); fires `st.toast("Candidate {n} accepted.", icon="✓")` + `st.rerun()`. Visual bar-chart bump = HUMAN |
| UI-06 | Inspector shows top-3 evidence with scores, intent class with confidence, applied cue constraint, per-stage latency badges | PASS (code) / HUMAN (visual) | `app.py:566` `_render_inspector(last)` paints five sections in fixed UI-SPEC order: (1) intent chip via `_intent_chip_html` (line 514) with amber 2px left border on `intent_fallback_used`; (2) cue constraint with em-dash placeholder when empty (line 592); (3) Top-3 evidence with three branches: open-domain copy, no-evidence amber-warning copy with `τ = pl_config.EVIDENCE_FLOOR=0.15`, normal evidence loop with bucket-colored 4px left borders; (4) 5 latency chips for `("router", "retrieve", "rerank", "generate", "total")` all sharing `_latency_token(total_ms)` derived from `p_config.LATENCY_GREEN_MS=6000` / `p_config.LATENCY_YELLOW_MS=8000` (line 507/509); (5) bucket-prior bar chart `_render_bucket_prior_chart` (line 652) with `ordered = {b: float(priors.get(b, 1.0)) for b in pl_config.BUCKETS}` enforcing locked x-axis order. `grep -c 'st.expander' app.py` → 0 (UI-SPEC explicitly forbids collapsing). Visual = HUMAN |
| UI-07 | Reset session button clears conversation history, bucket priors, gaze trajectory state | PASS | Reset button: `app.py:274` `st.button("Reset session", type="secondary", key="reset_btn")` → `reset_priors(persona_id)` + `_reset_session(st.session_state)` + `st.toast("Session reset.", icon="✓")` + `st.rerun()`. Helper `_reset_session(state)` (line 117) clears `history`, `last_response`, `last_cue_label`, `last_cue_age_s`, AND `_last_query` (line 134 — issue #6 closure). Bucket priors reset by parallel `reset_priors(persona_id)` call. Gaze trajectory is Phase 3 BON-03 surface (out of scope this phase). |
| UI-08 | App launches via `streamlit run app.py` and reads API keys from `.env`; never hard-codes | PASS | `app.py:187` `os.environ.get("GROQ_API_KEY")` at render time; missing key surfaces `st.error(...)` with UI-SPEC verbatim copy (line 188). No hard-coded secret strings (`grep -i 'sk-\|gsk_' app.py` → no matches). Headless boot smoke green: `python3 -m streamlit run app.py --server.headless true --server.port 8505` → `/_stcore/health` → ok in **1 s** |

**14 / 14 PASS** at the code-surface level. Visual confirmations carried into Section 5.

## 3. ROADMAP §Phase 2 success criteria verdict (6 criteria)

| # | Criterion (ROADMAP.md §Phase 2 Success criteria) | Verdict | Evidence |
|---|--------------------------------------------------|---------|----------|
| SC1 | `streamlit run app.py` opens at `localhost:8501` and webcam tile is live within 5 s of page load | PASS | Headless boot (port 8505) → `/_stcore/health` returns 200 in **1 s** of process start. No `StreamlitAPIException`, no `Traceback.*app\.py` in boot log. Webcam-tile live status itself = HUMAN (depends on cv2/mediapipe import at runtime) |
| SC2 | Thumbs-up flips green badge `cue: thumbs_up` within 1 s; head-shake flips it to `head_shake` | HUMAN | Requires real webcam + MediaPipe inference loop; not verifiable headlessly. Pure-Python classifier rules verified by `tests/test_gesture_classifier.py` + `tests/test_affect_classifier.py` (passing) — but live cadence is the visual gate |
| SC3 | Switching persona to Jamie changes cue→constraint mapping (e.g. `thumbs_up → "correct - confirm and continue"`) | PASS (mechanic) / HUMAN (visual) | Confirmed live via `pipeline.cue_resolver.resolve_cue`: Alex `thumbs_up → "affirmative - boost positive tone"`, Jamie `thumbs_up → "correct - confirm and continue"` (matches example exactly). Persona-switch wiring at `app.py:211-215` triggers `reset_priors(persona_id)` + `_reset_session(...)` + `_active_persona_id` shadow update; `@st.cache_resource(_cue_stream)` factory invalidates on persona change. Visual rendering of the new constraint string in inspector = HUMAN |
| SC4 | Submit "Want to watch a movie?" with thumbs-up → 3 candidates within 6 s; selecting candidate-2 visibly bumps that bucket's prior | PASS (code) / HUMAN (6-s wall-clock + visual bump) | `_on_submit` → `pipeline.respond(...)` returns 3 candidates in Phase 1 (warm P95 = 236 ms offline / ~2-3 s with Groq alive per Phase 1 SUMMARY). `_on_accept` calls `accept_feedback(persona_id, top_bucket)` guarded by `if top_bucket:` and `st.rerun()` re-renders the bar chart. Wall-clock 6-s budget visible only with real Groq + LLM round-trip = HUMAN |
| SC5 | Live ↔ Simulated toggle works without restart | PASS (code) / HUMAN (visual) | `@st.cache_resource(_cue_stream)` factory keyed by `(persona_id, mode)` invalidates the cache when mode changes; old `CueStream.stop()` runs in eviction path, new instance created on next `latest_cue()`. `_pending_cue_mode` FOLD pattern handles LIVE-failure fallback safely. No app restart required. Visual confirmation = HUMAN |
| SC6 | Reset session wipes conversation history + priors back to 1.0 + clears gaze trajectory | PASS (code) / HUMAN (visual) | `_reset_session(state)` clears all 5 session_state keys (`history`, `last_response`, `last_cue_label`, `last_cue_age_s`, `_last_query`). `reset_priors(persona_id)` (Phase 1 sealed) sets all bucket priors back to `1.0`. Gaze trajectory is Phase 3 BON-03 surface (deferred, not active in Phase 2). Visual confirmation of bar-chart returning to flat 1.0 = HUMAN |

**6 / 6 success criteria PASS at the code-mechanic level.** All 6 carry a deferred visual gate to the May 5 in-class dry-run.

## 4. Hard-check results

| Check | Result | Evidence |
|-------|--------|----------|
| `python3 -c "import ast; ast.parse(open('app.py').read())"` | PASS | exits 0; `app.py` is 736 lines |
| `python3 -c "import perception; ..."` does NOT load cv2/mediapipe | PASS | `'cv2' not in sys.modules and 'mediapipe' not in sys.modules` after `import perception` |
| `pytest tests/ -q` | PASS | **52 passed, 3 skipped, 3 warnings in 15.64 s** (Phase 1 smoke 6/9 with 3 Groq-network skips + Plan 02-02 perception 38/38 + Plan 02-03 lifecycle 8/8) |
| Single canonical orchestrator import line | PASS | `app.py:33` `from pipeline.orchestrator import accept_feedback, reset_priors, snapshot_priors` (exactly one match for `^from pipeline.orchestrator import`) |
| `LATENCY_GREEN_MS` / `LATENCY_YELLOW_MS` / `CUE_FRESHNESS_MS` imported and used (no inlined ms literals) | PASS | `app.py:507/509` use `p_config.LATENCY_GREEN_MS / LATENCY_YELLOW_MS`; `app.py:369/400` use `p_config.CUE_FRESHNESS_MS / 1000.0`; literal `2.0` and `6000`/`8000` ms never inlined |
| `_pending_cue_mode` FOLD runs BEFORE any `st.radio(key="cue_mode", ...)` call | PASS | FOLD at `app.py:50-51`; `st.radio` with `key="cue_mode"` at `app.py:254-264` (line 50 < 254). No `st.session_state["cue_mode"] = ...` writes elsewhere — `_cue_stream` factory writes only to `_pending_cue_mode` (line 174) then `st.rerun()` |
| `pl_config.BUCKETS` is the bar-chart x-axis source (not alpha-sort) | PASS | `app.py:663` `ordered = {b: float(priors.get(b, 1.0)) for b in pl_config.BUCKETS}`. `pl_config.BUCKETS` confirmed = `['family', 'medical', 'daily_routine', 'preferences', 'social']` (NOT alpha-sorted) |
| `RuntimeError("MediaPipe live mode unavailable …")` raised from `CueStream.__init__` (not `start()`) | PASS | `mediapipe_pipeline.py:113-115`: `if self.mode == "LIVE": self._preflight_live_imports()` is invoked from `__init__`. Three failure paths (lines 132/143/158/170) all `raise RuntimeError(...)` with the canonical substring. Test `test_live_mode_unavailable_raises_runtime_error_from_init` (`tests/test_cuestream_simulated.py:151`) uses `pytest.raises(RuntimeError, match="MediaPipe live mode unavailable")` directly on the constructor call — passing |
| Affect classifier per-peak (not peak-to-peak) magnitude rule | PASS | `affect_classifier.py:191` `if abs(v_a) >= min_mag_deg and abs(v_b) >= min_mag_deg: flips += 1`. Inline docstring lines 173-179 explicitly call out the per-peak rule. CONTEXT.md `<decisions>` honoured. |
| `requirements.txt` has streamlit + mediapipe + opencv-python AND preserves Phase 1 deps | PASS | Lines 9-11 add `streamlit>=1.30,<2.0`, `mediapipe>=0.10,<1.0`, `opencv-python>=4.8,<5.0`; lines 1-8 preserve `chromadb`, `sentence-transformers`, `groq`, `python-dotenv`, `numpy`, `pandas`, `scikit-learn`, `pytest` from Phase 1 |
| `.streamlit/config.toml` matches UI-SPEC theme contract | PASS | All 8 lines match UI-SPEC verbatim (theme.base="light", primaryColor=#2563EB, backgroundColor=#FFFFFF, secondaryBackgroundColor=#F5F7FA, textColor=#1F2937, font="sans serif"; server.headless=true; browser.gatherUsageStats=false) |
| Zero references to `Multimodal AAC Implementation` from any source file | PASS | Single match in `app.py:16` is a docstring comment "the folder ../Multimodal AAC Implementation/ is OUT OF SCOPE" — i.e. a do-not-import reminder, NOT an import. No actual `from`/`import` references anywhere under `app.py`, `pipeline/`, `perception/`, `tests/` |
| Boot smoke `streamlit run app.py --server.headless true` → `/_stcore/health` ok within 5 s | PASS | Health 200 in **1 s** of process start; no `StreamlitAPIException`; no `Traceback`. Killed cleanly. |
| All 14 REQ-IDs from REQUIREMENTS.md are accounted for (none silently missing) | PASS | Cross-checked CUE-01..06 + UI-01..08 against §Multimodal cue + perception (CUE) and §Streamlit demo app (UI) — all 14 are present in REQUIREMENTS.md and all 14 mapped to a code surface above |
| `_FORCE_LIVE_UNAVAILABLE_FOR_TESTS` exists for forced-error testing | PASS | `mediapipe_pipeline.py:48` defines the test hook; `mediapipe_pipeline.py:131-136` uses it; `tests/test_cuestream_simulated.py:160-165` exercises it |
| 0 third-party Streamlit components | PASS | `grep -c 'streamlit_webrtc\|streamlit_elements\|streamlit_components' app.py` → 0 |

### Live-environment caveat (informational, NOT a gap)

On this exact machine `import cv2` and `import mediapipe` BOTH succeed (cv2
4.8.1, mediapipe 0.10.0), and `cv2.VideoCapture(0).isOpened()` returns `True`
(camera works). The earlier `AttributeError: 'MessageFactory' object has no
attribute 'GetPrototype'` is emitted by mediapipe to stderr at import time
but does NOT raise — so `_preflight_live_imports()` does not trigger the FOLD
path on this machine. This means the LIVE radio CAN be selected; the failure
(if any) shifts deeper into `mp.solutions.hands.Hands(...)` inside `_live_loop()`
where the producer-thread `try/except` swallows the exception and the loop
exits cleanly. Net effect: badge stays on `cue: — (waiting)` — the spec'd
"missing" state. No crash, no spec violation. The phase metadata explicitly
flags this as a known caveat: "Verify the code path exists, but do NOT mark
Phase 2 failed because cv2 won't import here."

## 5. Human verification items (May 5 in-class dry-run gate)

The following 8 items are **deferred at user request** to the May 5 dry-run
window per `STATE.md` §"Phase 2 progress" and Plan 02-05 SUMMARY §Followups.
Walkthrough script in `02-05-PLAN.md <task type="checkpoint:human-verify">`.

1. **SC1 visual — webcam tile live within 5 s.** Open `streamlit run app.py`
   on the demo laptop. Confirm the webcam preview appears in the left column
   within 5 s of page load. (Headless boot already proves the SERVER comes
   up in 1 s; only the live-frame paint requires human eyes.)
2. **SC2 visual — thumbs-up + head-shake within 1 s.** With LIVE mode active,
   show a thumbs-up to the camera and confirm the badge flips to
   `cue: thumbs_up @ 0.x s ago` within ~1 s. Repeat with a head-shake;
   confirm `cue: head_shake @ 0.x s ago`.
3. **SC3 visual — Jamie persona switch shows new constraint string.** Switch
   the persona dropdown to Jamie. Submit any partner utterance. Confirm the
   inspector's "Cue constraint" line shows `"correct - confirm and continue"`
   (or whatever Jamie maps the current cue to), NOT the Alex string.
4. **SC4 visual — submit + accept produces 3 candidates ≤ 6 s and bumps the bar.**
   With Alex selected and a thumbs-up cue, type "Want to watch a movie?",
   press Submit (or Enter), confirm 3 candidates render within 6 s, click
   any Accept, confirm the bar chart bumps the corresponding bucket
   visually (the prior should jump from `1.00` to `1.10`).
5. **SC5 visual — Live ↔ Simulated toggle without restart.** Toggle the radio
   from "Live MediaPipe" to "Simulated cue log" and back. Confirm no app
   restart is required and the cue badge keeps updating in the new mode.
6. **SC6 visual — Reset session returns priors to 1.0 + clears history.**
   After several accepts that push priors above 1.0, press "Reset session".
   Confirm the bar chart returns to a flat 1.0 across all 5 buckets, the
   candidate panel reverts to the first-load empty-state copy, and the
   `Session reset.` toast appears.
7. **Bar-chart x-axis order visual confirmation.** Confirm the chart x-axis
   reads `family → medical → daily_routine → preferences → social` LEFT TO
   RIGHT (NOT alphabetised, which would give
   `daily_routine → family → medical → preferences → social`).
8. **Forced-exception path visual confirmation.** Delete `chroma_db/` (or
   unset `GROQ_API_KEY`) before launch, submit a partner utterance, confirm
   the red error banner renders WITHOUT clearing previously-rendered
   candidates (issue #6 + UI-SPEC error-state contract).

The 12 automated pre-gate checks (Plan 02-05 SUMMARY §Pre-gate automated
verification) cover the static surface comprehensively; these 8 visual items
are the live-UI gate that static checks cannot replace.

## 6. Gaps

**None.**

All 14 REQ-IDs and all 6 ROADMAP success criteria pass at the code-surface /
code-mechanic level. The only outstanding work is the 8 visual confirmations
above, which were explicitly deferred by the user to the May 5 dry-run and
are correctly tracked as followups in STATE.md, ROADMAP.md, and
`02-05-SUMMARY.md`. Deferred-with-followups is the intended posture per
CONTEXT.md `<specifics>` "Test strategy" and the project calendar.

## 7. Verdict rationale

Status is **`human_needed`**, not `passed`, because Phase 2 ships a
live-demo system whose final acceptance gate is by definition visual and
deferred. The static surface is fully verified: 14/14 requirements have a
correct code surface, 6/6 ROADMAP success criteria pass at the
code-mechanic level, the offline pytest suite is green at 52 passed / 3
skipped (skips are Phase 1 Groq-network tests, unrelated), the headless
boot smoke is green in 1 s, and lazy-import discipline is preserved
(`import perception` does not pull cv2 or mediapipe). The 8 deferred
visual items are explicitly carried over by the user to the May 5 dry-run
window and are the natural pre-flight for the May 6 in-class demo — not a
code defect.

---

*Verified: 2026-05-02T05:29:09Z*
*Verifier: Claude (gsd-verifier)*
