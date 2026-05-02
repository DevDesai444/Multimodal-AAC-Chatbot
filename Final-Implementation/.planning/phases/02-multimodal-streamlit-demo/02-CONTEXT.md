# Phase 2: Multimodal Perception + Streamlit Demo — Context

**Gathered:** 2026-05-01
**Status:** Ready for planning
**Source:** Synthesized from ROADMAP §Phase 2 + PROJECT.md decisions + Phase 1 outcomes

<domain>
## Phase Boundary

**Goal:** A working `streamlit run app.py` demo where:

1. The user picks a persona from a dropdown (Alex / Maria / Jamie).
2. A live webcam tile shows the current frame plus a coloured badge with the latest detected cue (e.g. `cue: thumbs_up @ 1.2 s ago`).
3. A toggle switches between **Live MediaPipe** and **Simulated cue log** modes without restarting the app.
4. The user types a partner utterance, hits submit, and within ≤ 6 s sees three candidate responses side-by-side.
5. An inspector panel on the right shows the top-3 retrieved evidence (bucket + score), the intent class with confidence, the applied cue constraint string, per-stage latency badges, and a small bucket-prior bar chart.
6. Clicking a candidate "accepts" it — bucket prior for that response's top-evidence bucket bumps `+0.1`.
7. A "Reset session" button clears conversation history, resets bucket priors to 1.0, and clears any gaze trajectory state.

**Phase 2 consumes Phase 1 verbatim.** `from pipeline import respond` is the only call into the agentic core. Phase 2 layers (a) the MediaPipe perception module under `perception/` and (b) the Streamlit single-file app `app.py` on top.

**End state**: An unscripted demo can be run on the presenter's laptop without restart for ≥ 5 partner-query turns; the live mode flips reliably between thumbs_up / head_shake / smile / neutral; the simulated mode replays a JSONL log for headless evaluation runs in Phase 4.

**Phase requirements (14):**
`CUE-01, CUE-02, CUE-03, CUE-04, CUE-05, CUE-06,
UI-01, UI-02, UI-03, UI-04, UI-05, UI-06, UI-07, UI-08`

</domain>

<decisions>
## Implementation Decisions

### Perception module (CUE)

- **Package**: a new top-level Python package `perception/` (peer of `pipeline/`).
- **Interface**: a single class `CueStream` (in `perception/__init__.py`) with two operating modes — `LIVE` and `SIMULATED` — and a uniform method `latest_cue() -> tuple[str, float]` returning `(cue_label, age_seconds)`. Background producer pushes events into a thread-safe `queue.Queue`; `latest_cue()` drains the queue and caches the most recent label.
- **Cue label vocabulary** (the Phase 1 stub set, unchanged): `thumbs_up`, `head_nod_neg`, `smile`, `head_shake`, `neutral`. This is the closed-set the Streamlit badge can render and that `pipeline.cue_resolver.resolve_cue(profile, cue_event)` already understands.
- **MediaPipe pipeline** (`perception/mediapipe_pipeline.py`):
  - Capture loop: `cv2.VideoCapture(0)` (webcam index 0). One capture thread; if `mediapipe-python` is not installed or `cv2` cannot open the camera, raise `RuntimeError("MediaPipe live mode unavailable")` and let `app.py` catch it and force the simulated mode.
  - Per-frame inference uses `mp.solutions.hands` (max 1 hand, complexity 0) AND `mp.solutions.face_mesh` (max 1 face, no iris yet — iris is Phase 3 BON-03).
  - Frame rate target: 10 Hz (every 100 ms — `cv2.VideoCapture` can usually deliver 30+, but 10 is enough for cue debouncing and keeps the GIL under control).
- **Gesture classification** (`perception/gesture_classifier.py`):
  - Pure-Python finger-state rules from MediaPipe hand landmarks (no model). Deterministic.
  - `thumbs_up`: thumb tip y < thumb IP y (thumb pointing up) AND index/middle/ring/pinky pip y < tip y (curled). Detected for ≥ 2 consecutive frames.
  - `thumbs_down`: thumb tip y > thumb IP y AND remaining fingers curled.
  - Other hand gestures (open palm, peace sign, etc.) → return `None`.
- **Affect classification** (`perception/affect_classifier.py`):
  - **Smile**: mouth corner uplift heuristic — distance from mouth-corner landmarks (61, 291) to the eye line (33–263 axis) shrinks vs. neutral baseline by > 4% ⇒ `smile`. Baseline computed from the first 1 s of frames.
  - **Head shake (negation)**: yaw delta sign flips ≥ 2 times within a 1.5 s window with magnitude > 8° ⇒ `head_shake`.
  - **Head nod (negative)**: pitch delta sign flips ≥ 2 times within a 1.5 s window with magnitude > 6° ⇒ `head_nod_neg`.
  - All thresholds live in `perception/config.py` for tunability during the demo dry-run.
- **Debounce** (`perception/debounce.py`):
  - Stateless function `debounce(events, window_ms=600) -> Iterator[CueEvent]`. Collapses runs of identical labels and suppresses any new event within `window_ms` of the previous one.
  - Default `window_ms = 600` (matches CONTEXT.md from Phase 1's roadmap stub).
- **Simulated cue source** (`perception/simulated_cue.py`):
  - Reads a JSONL log file (default path: `data/cue_log_<persona_id>.jsonl`, but path is configurable via the UI). Each line has `{"ts": <unix>, "cue": "<label>"}`.
  - Replays at real-time (sleep until `ts`) when `replay=True`, or returns the next event immediately when `replay=False` (used by Phase 4 eval).
  - If the log file doesn't exist for a persona, ship a default 8-event sequence inline (cycles through `[thumbs_up, smile, head_shake, neutral, thumbs_up, head_nod_neg, smile, neutral]` at 5 s intervals).
- **Cue alignment to query**: the orchestrator's `respond()` accepts a single cue label per call. Streamlit reads `latest_cue()` at submit time; if the returned `age_seconds > 2.0`, the UI passes `"neutral"` instead (CUE-06 — only cues within a 2-second window of the query count).

### Streamlit app (UI)

- **File**: `app.py` (single-file Streamlit app at the project root). No multi-page Streamlit nav.
- **Run command**: `streamlit run app.py`.
- **Layout**: two columns, left 40% / right 60%, with the inspector and candidate panel both on the right.

  ```
  ┌──────────────────────────┬───────────────────────────────────────┐
  │   PERSONA: [dropdown]    │  Partner says: [text input]  [Submit] │
  │                          │                                       │
  │   ┌────────────────┐     │  Candidate 1   Candidate 2  Cand 3    │
  │   │ webcam tile    │     │  [text]        [text]       [text]    │
  │   │ (st.empty()    │     │  [accept]      [accept]     [accept]  │
  │   │  poll loop)    │     │                                       │
  │   └────────────────┘     │  ── Inspector ──                      │
  │   cue: thumbs_up @ 1.2 s │  Intent: personal (0.91)              │
  │                          │  Cue constraint: "affirmative …"      │
  │   Mode: ( ) Live  (•) Sim│  Top-3 evidence:                      │
  │   [Reset session]        │   1 [family]    score 0.82            │
  │                          │   2 [routine]   score 0.61            │
  │                          │   3 [prefs]     score 0.40            │
  │                          │  Latency: route 50  retr 120  rerk    │
  │                          │           430  gen 2100  total 2700ms │
  │                          │  Bucket priors:  [bar chart]          │
  └──────────────────────────┴───────────────────────────────────────┘
  ```

- **Webcam tile** (UI-02):
  - Plan A (default): a thread-safe latest-frame slot updated by `perception.mediapipe_pipeline`. The Streamlit page polls it every 0.1 s via `st.empty().image(...)` inside a `while True` background loop guarded by `st.session_state["live_loop_run"]`.
  - Plan B (fallback if Plan A flakes after 30 minutes of work): `st.camera_input` snapshot mode — user clicks the camera widget when they want a fresh cue read. Live mode shipped as best-effort; simulated mode becomes the demo default.
  - **Decision tree**: try Plan A first; if `streamlit_runtime.scriptrunner` raises `RerunException` repeatedly OR the frame rate drops below 2 Hz observed from the page, downgrade to Plan B. Document which plan shipped in `02-SUMMARY.md`.
- **Persona selector** (UI-01): `st.selectbox("Persona", PERSONA_IDS, format_func=...)`. Switching the persona triggers a Streamlit rerun, which clears bucket priors (call `pipeline.bucket_priors.reset_priors()` ) and conversation history.
- **Mode toggle** (UI-03): `st.radio("Cue source", ["Live MediaPipe", "Simulated cue log"], horizontal=True, key="cue_mode")`. Switching between modes restarts the background `CueStream` producer thread; `app.py` is responsible for cleanly stopping the previous thread before starting the new one.
- **Partner input** (UI-04): `st.text_input("Partner says:", key="partner_q")` plus `st.button("Submit", type="primary")`. On submit:
  1. Read latest cue from `CueStream.latest_cue()`; if `age_s > 2.0`, override to `"neutral"`.
  2. Call `pipeline.respond(persona_id, query, cue, conversation_history)`.
  3. Render candidates and inspector.
- **Candidates panel** (UI-05): `st.columns(3)` with each candidate in its own card, plus `st.button(f"Accept {n}")` underneath. Clicking accept → calls `pipeline.bucket_priors.accept(persona_id, evidence_bucket)` for the top-1 evidence's bucket; appends the chosen response to conversation history; reruns.
- **Evidence inspector** (UI-06): a vertical block under the candidates with:
  - Intent class + confidence (formatted with the `intent_fallback_used` flag if true: `"personal (0.91, fallback)"`).
  - Applied cue constraint string (lifted from the `cue_constraint` field of `RespondResult`).
  - Top-3 evidence list, each item showing bucket label, score (3-decimal), and the first 80 characters of the doc text.
  - Per-stage latency badges (`router`, `retrieve`, `rerank`, `generate`, `total`) — coloured green if `total < 6000 ms`, yellow if `< 8000 ms`, red if higher.
  - Bucket prior bar chart via `st.bar_chart(snapshot_priors(persona_id))`.
- **Reset session** (UI-07): a destructive button at the bottom of the left column. Calls `pipeline.bucket_priors.reset_priors(persona_id)`, clears `st.session_state["history"]`, clears any cue-related session state, and reruns. Does NOT restart the `CueStream` thread.
- **Secrets** (UI-08): the app reads `GROQ_API_KEY` strictly from `os.environ` (which `pipeline.llm_client` already loads from `.env` at import time via `python-dotenv`). The UI never asks the user for the key. If the key is missing, the partner-input form shows a banner: *"GROQ_API_KEY not set in .env — generation will return placeholder text."*
- **Session state shape**:

  ```python
  st.session_state = {
      "persona_id": "aac_user_01",
      "history": [{"partner": "...", "aac": "..."}, ...],   # ≤ CONV_WINDOW=4 retained
      "cue_mode": "Live MediaPipe" | "Simulated cue log",
      "live_loop_run": True | False,
      "last_response": RespondResult | None,
      "last_cue_label": str | None,
      "last_cue_age_s": float | None,
  }
  ```

### Latency budget (Phase 2)

- Phase 1 measured warm-state P95 = 236 ms (offline, generation stubbed) and ~11–13 s cold-cache first call. Phase 2 adds:
  - MediaPipe per-frame inference: ~5–15 ms on CPU (well under the 100 ms frame budget).
  - Streamlit page rerun overhead: ~50 ms.
  - These are negligible vs the LLM generation step which dominates total latency.
- **Demo target**: end-to-end ≤ 6 s on warm cache. Phase 1 already shows ~2–3 s when the LLM is alive (Milestone 2 baseline).

### Hard rules carried over from Phase 1

- **Do not import or reference `../Multimodal AAC Implementation/`** (out of scope per CLAUDE.md).
- **Do not modify any `pipeline/` file or any of the data files**. They are sealed by Phase 1.
- **No fine-tuning.**
- **No Phase 3/4/5 features in Phase 2** — specifically:
  - No latency-fallback tier-2 model (BON-01 — Phase 3).
  - No candidate-selection feedback embedding (BON-02 — Phase 3); the simple `+0.1` bucket-prior bump on accept stays as Phase 1 behaviour.
  - No iris/gaze tracking (BON-03 — Phase 3).
  - No audio capture / Whisper-tiny (BON-04 — Phase 3).
  - No NLI faithfulness scorer in the inspector (Phase 4).
  - No ablation toggles (Phase 4).

</decisions>

<canonical_refs>
## Canonical References

**Downstream agents MUST read these before planning or implementing.**

### Project planning artifacts
- `.planning/PROJECT.md` — full project context, hard rules, Out-of-Scope list.
- `.planning/REQUIREMENTS.md` — REQ-IDs CUE-01..06 and UI-01..08 with acceptance criteria.
- `.planning/ROADMAP.md` — Phase 2 plan stub with 7-step build order and risks.
- `.planning/STATE.md` — current project state with Phase 1 outcomes.
- `CLAUDE.md` (project root) — hard rules.

### Phase 1 surfaces (sealed — consume verbatim)
- `pipeline/__init__.py` — `respond(persona_id, query, cue_event, conversation_history=None) -> RespondResult` is the public entry. The orchestrator returns a typed dict; do not depend on internal field names beyond what's in `pipeline/types.py`.
- `pipeline/types.py` — `RespondResult`, `EvidenceItem`, `LatencyBreakdown`, `TokenCounts`, `IntentClass`. Use these for type hints and rendering decisions.
- `pipeline/config.py` — constants (`PERSONA_IDS`, `CUE_LABELS`, `CONV_WINDOW`, `EVIDENCE_FLOOR`).
- `pipeline/data_loader.py` — `load_profile(persona_id)` returns the dict whose `cue_calibration` field drives the inspector's "applied cue constraint" line.
- `pipeline/cue_resolver.py` — already maps cue → constraint per persona; the inspector reads the result via `RespondResult.cue_constraint`.
- `pipeline/bucket_priors.py` — module-global priors with `accept(persona, bucket)`, `reject(persona, bucket)`, `reset_priors(persona)`, `snapshot_priors(persona)`.
- `.planning/phases/01-pipeline-core/01-SUMMARY.md` — phase-level rollup; smoke results, Rule-1 deviations, the 27/30 = 90% bucket hit rate baseline.

### External docs (consult during planning)
- Streamlit: https://docs.streamlit.io/develop/api-reference (especially `session_state`, `selectbox`, `columns`, `bar_chart`, `empty`, `camera_input`).
- MediaPipe Solutions API (Python): https://ai.google.dev/edge/mediapipe/solutions/vision/hand_landmarker, https://ai.google.dev/edge/mediapipe/solutions/vision/face_landmarker.
- OpenCV `VideoCapture`: https://docs.opencv.org/4.x/d8/dfe/classcv_1_1VideoCapture.html.

</canonical_refs>

<specifics>
## Specific Ideas

### File breakdown (target shape — planner may split tasks differently but should preserve this surface)

```
Final-Implementation/
├── perception/
│   ├── __init__.py             # exports CueStream, CueEvent dataclass
│   ├── config.py               # FRAME_HZ=10, DEBOUNCE_MS=600, smile/nod/shake thresholds
│   ├── mediapipe_pipeline.py   # cv2.VideoCapture loop; mp.solutions.hands + face_mesh
│   ├── gesture_classifier.py   # finger-state rules → {thumbs_up, thumbs_down, None}
│   ├── affect_classifier.py    # mouth-corner / pitch / yaw rules → {smile, head_shake, head_nod_neg, None}
│   ├── debounce.py             # debounce(events, window_ms) generator
│   └── simulated_cue.py        # JSONL replay; same CueStream interface
├── app.py                      # Streamlit single-file; the demo
├── data/cue_log_aac_user_01.jsonl  # OPTIONAL — only if user provides one;
│                                    # otherwise simulated_cue.py uses inline default
└── tests/
    ├── test_gesture_classifier.py
    ├── test_affect_classifier.py
    ├── test_debounce.py
    └── test_simulated_cue.py
```

### Build order (recommendation, not mandate)
1. Add Phase 2 deps to `requirements.txt` (mediapipe, opencv-python, streamlit).
2. Stand up `perception/` package skeleton + `config.py` + `CueEvent` dataclass.
3. Gesture classifier (CUE-01) — pure-Python finger-state rules; unit-testable on synthetic landmark dicts.
4. Affect classifier (CUE-02) — pure-Python mouth/pitch/yaw rules; unit-testable.
5. Debounce (CUE-03) — generator over `(label, ts)` tuples.
6. Simulated cue source (CUE-05) — JSONL reader; default inline sequence.
7. MediaPipe live pipeline (CUE-01..02 wiring) — cv2 + mp threads → debounce → queue. Skip-test if mediapipe / cv2 unavailable in CI.
8. CueStream interface + cue alignment (CUE-04, CUE-06) — uniform `latest_cue()`; cache profile; 2-s freshness window.
9. Streamlit shell (UI-01, UI-04, UI-08) — persona dropdown, partner input, secret-key banner.
10. Webcam tile + cue badge (UI-02) — Plan A polling loop.
11. Mode toggle (UI-03) — switch between Live / Simulated CueStream cleanly.
12. Candidates + inspector (UI-05, UI-06) — wire `respond()` call; render evidence + intent + cue constraint + latency.
13. Bucket-prior bar chart + accept buttons (UI-05 cont., UI-06 cont.) — `st.bar_chart` updates after each accept.
14. Reset session (UI-07) — wipe state cleanly.

Steps 3, 4, 5, 6 can be parallelised (independent files, all pure functions).

### Concrete values the planner should embed in tasks (not "consult M2")

| Concept                            | Concrete value                                                       |
|------------------------------------|----------------------------------------------------------------------|
| Frame capture rate                 | 10 Hz (every 100 ms)                                                 |
| Debounce window                    | 600 ms                                                               |
| Cue freshness window               | 2 000 ms — older cues override to `"neutral"`                        |
| Smile uplift threshold             | distance reduction ≥ 4% vs first-second baseline                     |
| Head-shake yaw threshold           | sign flips ≥ 2 within 1.5 s, magnitude ≥ 8°                          |
| Head-nod-neg pitch threshold       | sign flips ≥ 2 within 1.5 s, magnitude ≥ 6°                          |
| Default Streamlit port             | 8501                                                                 |
| Streamlit session state keys       | `persona_id, history, cue_mode, live_loop_run, last_response, last_cue_label, last_cue_age_s` |
| Latency badge thresholds           | green < 6000 ms, yellow < 8000 ms, red ≥ 8000 ms                     |
| Cue label vocabulary               | `thumbs_up, head_nod_neg, smile, head_shake, neutral` (closed set, must match `pipeline.config.CUE_LABELS`) |
| Bucket prior chart x-axis order    | `family, medical, daily_routine, preferences, social` (lexical alpha discouraged — keep semantic order) |

### Test strategy

- Each pure-Python perception module gets a unit test fed synthetic landmark dicts (no camera needed, no MediaPipe import in tests).
- The MediaPipe live pipeline is **not** unit-tested in Phase 2 — it's covered by manual smoke (the demo). A `tests/test_mediapipe_smoke.py` file is a stretch goal that imports `cv2` and skips if unavailable.
- The Streamlit app is also **not** unit-tested. Manual smoke = `streamlit run app.py` opens at :8501, persona switch works, submit returns 3 candidates within 6 s.
- Phase 2 verification doesn't require `respond()` to be called against real Groq — the existing Phase 1 smoke remains the contract.

### Streamlit threading caveat

- Streamlit reruns the entire script on each interaction. Background threads must be created OUTSIDE the script body using `@st.cache_resource` (which persists across reruns). The `CueStream` producer goes inside a `@st.cache_resource` factory keyed by `(persona_id, mode)`. Switching personas / modes invalidates the cache and starts a new thread; the old thread must check a stop flag and exit cleanly.

</specifics>

<deferred>
## Deferred Ideas (not in Phase 2)

- **BON-01 latency fallback** (Phase 3): tier-2 model on timeout. Phase 2 doesn't add the fallback path; the inspector latency badge can simply show red if total > 8 s.
- **BON-02 candidate-selection embedding feedback** (Phase 3): on-the-fly index update from accepted responses. Phase 2 keeps the simple `accept(persona, bucket)` prior bump from Phase 1.
- **BON-03 gaze trigger** (Phase 3): iris tracking + UI region hit detection. Phase 2's MediaPipe pipeline does NOT enable iris (`face_mesh(refine_landmarks=False)`).
- **BON-04 conflict resolution** (Phase 3): audio capture + Whisper-tiny + structured-conflict fallback. Phase 2 has no audio at all.
- **NLI faithfulness in inspector** (Phase 4 EVAL-01): no entailment scoring in the demo.
- **Eval-driven UI** (Phase 4): no ablation toggles, no run-eval-from-UI button.
- **Paper / video / slides** (Phase 5).

</deferred>

---

*Phase: 02-multimodal-streamlit-demo*
*Context gathered: 2026-05-01 via /gsd-plan-phase synthesis (no /gsd-discuss-phase run; design fully captured in PROJECT.md + ROADMAP §Phase 2 + Phase 1 outcomes).*
