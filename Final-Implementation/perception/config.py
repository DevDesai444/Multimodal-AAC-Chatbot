"""Phase 2 perception configuration constants. Single source of truth.

Values pinned verbatim from .planning/phases/02-multimodal-streamlit-demo/
02-CONTEXT.md `<specifics>` "Concrete values" table. Downstream Phase 2
modules (gesture_classifier, affect_classifier, debounce, simulated_cue,
mediapipe_pipeline, app.py) MUST import from this module rather than
inlining literals.

NOTE: cue label vocabulary is owned by pipeline.config.CUE_LABELS
(Phase 1, sealed). Importers needing the closed set use:
    from pipeline.config import CUE_LABELS
Do not duplicate that list here.
"""
from __future__ import annotations

# --- Frame capture (CUE-01, CUE-02) ---
FRAME_HZ = 10                       # capture at 10 Hz (every 100 ms)
FRAME_INTERVAL_S = 1.0 / FRAME_HZ   # 0.1 s — used by mediapipe_pipeline sleep loop
WEBCAM_INDEX = 0                    # default fallback ONLY — Plan 02-09's camera selectbox
                                    # passes the chosen index through CueStream(camera_index=...)
                                    # at runtime. This constant is the seed value when the user
                                    # has never picked a camera (first-run / fresh folder_history).
WEBCAM_FRAME_W = 320                # post-resize width pushed to st.image
WEBCAM_FRAME_H = 240                # 4:3 aspect, matches UI-SPEC webcam tile

# --- Debounce (CUE-03) ---
DEBOUNCE_MS = 600                   # collapse runs / suppress within 600 ms

# --- Freshness window (CUE-06) ---
CUE_FRESHNESS_MS = 2000             # cues older than 2 s override to "neutral"

# --- Gesture classifier (CUE-01) ---
THUMBS_UP_CONSECUTIVE_FRAMES = 2    # require 2-frame stability before emitting

# --- Affect classifier (CUE-02) ---
SMILE_UPLIFT_PCT = 0.04             # ≥ 4% mouth-corner uplift vs first-second baseline
SMILE_BASELINE_WINDOW_S = 1.0       # first 1 s of frames forms the neutral baseline

HEAD_SHAKE_FLIPS = 2                # ≥ 2 yaw sign flips required
HEAD_SHAKE_WINDOW_MS = 1500         # within a 1.5 s rolling window
HEAD_SHAKE_YAW_DEG = 8.0            # each flip must exceed 8° magnitude

HEAD_NOD_FLIPS = 2                  # ≥ 2 pitch sign flips for negation nod
HEAD_NOD_WINDOW_MS = 1500           # within a 1.5 s rolling window
HEAD_NOD_PITCH_DEG = 6.0            # each flip must exceed 6° magnitude

# --- Producer / consumer queue ---
CUE_QUEUE_MAX = 64                  # back-pressure cap on producer→consumer queue

# --- Stream health (D-21) ---
STREAM_HEALTH_WINDOW_S = 2.0        # CueStream.is_healthy() returns False if no event has
                                    # fired within this window after start(). Drives Plan
                                    # 02-09's automatic yellow stall banner.

# --- Streamlit defaults ---
STREAMLIT_PORT = 8501               # default `streamlit run app.py` port
LATENCY_GREEN_MS = 6000             # total < 6000 → green badge (UI-SPEC)
LATENCY_YELLOW_MS = 8000            # 6000 ≤ total < 8000 → yellow; ≥ 8000 → red
